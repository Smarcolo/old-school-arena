"""Database locale delle carte (SQLite). Si popola con carte_base.json o con l'import da Scryfall."""
import json
import re
import sqlite3
import unicodedata
from pathlib import Path

from app.config import DB_CARTE
from app.engine.stato import Carta

SCHEMA = """
CREATE TABLE IF NOT EXISTS carte (
    nome TEXT PRIMARY KEY,
    tipo TEXT NOT NULL,
    costo TEXT DEFAULT '',
    forza INTEGER,
    costituzione INTEGER,
    testo TEXT DEFAULT '',
    set_codici TEXT DEFAULT '',     -- set 93/94 in cui è stata stampata, separati da virgola
    immagine_url TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS mazzi (
    nome TEXT PRIMARY KEY,
    mazzo TEXT NOT NULL,            -- JSON {nome carta: copie}
    sideboard TEXT NOT NULL DEFAULT '{}',
    aggiornato TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS mazzi_eliminati (  -- eliminati dall'utente: i mazzi di prova non si ricreano all'avvio
    nome TEXT PRIMARY KEY
);
"""

CARTE_BASE = Path(__file__).with_name("carte_base.json")


def connetti(percorso: Path | str = DB_CARTE) -> sqlite3.Connection:
    Path(percorso).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(percorso, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    colonne = {r[1] for r in conn.execute("PRAGMA table_info(mazzi)")}
    if "origine" not in colonne:  # database creati prima dei mazzi da TCDecks
        conn.execute("ALTER TABLE mazzi ADD COLUMN origine TEXT NOT NULL DEFAULT ''")
        conn.execute("ALTER TABLE mazzi ADD COLUMN info TEXT NOT NULL DEFAULT '{}'")
    return conn


def salva(conn: sqlite3.Connection, righe: list[dict], sopra_scryfall: bool = True) -> int:
    """Inserisce o aggiorna le carte. Con `sopra_scryfall=False` (carte di prova) una carta già importata da Scryfall
    (set_codici non vuoto) non si tocca: fino al 2026-10-28 le carte di prova la sovrascrivevano a ogni avvio, e
    Field of Dreams risultava {W} invece di {U}."""
    condizione = "" if sopra_scryfall else " WHERE carte.set_codici = ''"
    conn.executemany(
        """INSERT INTO carte (nome, tipo, costo, forza, costituzione, testo, set_codici, immagine_url)
           VALUES (:nome, :tipo, :costo, :forza, :costituzione, :testo, :set_codici, :immagine_url)
           ON CONFLICT(nome) DO UPDATE SET tipo=excluded.tipo, costo=excluded.costo,
             forza=excluded.forza, costituzione=excluded.costituzione, testo=excluded.testo,
             set_codici=excluded.set_codici,
             immagine_url=CASE WHEN excluded.immagine_url != '' THEN excluded.immagine_url ELSE carte.immagine_url END"""
        + condizione,
        [
            {"costo": "", "forza": None, "costituzione": None, "testo": "", "set_codici": "", "immagine_url": "", **r}
            for r in righe
        ],
    )
    conn.commit()
    return len(righe)


def carica_carte_base(conn: sqlite3.Connection) -> int:
    return salva(conn, json.loads(CARTE_BASE.read_text(encoding="utf-8")), sopra_scryfall=False)


def _senza_accenti(testo: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", testo) if not unicodedata.combining(c)).casefold()


def _ripara_codifica(testo: str) -> str:
    """«JuzÃ¡m Djinn» (UTF-8 letto come Windows-1252, anche più volte) → «Juzám Djinn»; altrimenti invariato."""
    for _ in range(3):
        try:
            riparato = testo.encode("cp1252").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return testo
        if riparato == testo:
            return testo
        testo = riparato
    return testo


def cerca(conn: sqlite3.Connection, nome: str) -> Carta | None:
    """Per nome, senza badare a maiuscole; poi riparando le lettere accentate rovinate da un copia-incolla
    («JuzÃ¡m») e infine senza accenti («Juzam Djinn», «Ifh-Biff Efreet»)."""
    nome = nome.strip()
    r = conn.execute("SELECT * FROM carte WHERE nome = ? COLLATE NOCASE", (nome,)).fetchone()
    if not r and (riparato := _ripara_codifica(nome)) != nome:
        r = conn.execute("SELECT * FROM carte WHERE nome = ? COLLATE NOCASE", (riparato,)).fetchone()
    if not r:
        chiave = _senza_accenti(_ripara_codifica(nome))
        candidati = [row for row in conn.execute("SELECT * FROM carte WHERE nome GLOB '*[^ -~]*'")
                     if _senza_accenti(row["nome"]) == chiave]  # solo i nomi con lettere non ASCII
        r = candidati[0] if len(candidati) == 1 else None
    if not r:
        return None
    return Carta(nome=r["nome"], tipo=r["tipo"], costo=r["costo"], forza=r["forza"],
                 costituzione=r["costituzione"], testo=testo_classico(r["nome"], r["testo"]))


# Il testo Oracle attuale di Scryfall è scritto in modo diverso da quello che il motore riconosce (quello delle carte
# di prova): stesse regole, parole diverse. testo_classico torna alla forma riconosciuta, senza cambiare il significato.
_SE_STESSA = re.compile(r"\b[Tt]his (?:artifact|land|creature|enchantment)\b")  # «Sacrifice this artifact»
_PROMEMORIA = re.compile(r"\s*\([^()]*\)")  # «Flying (This creature can't be blocked...)»: testo di promemoria
_ENTRA = re.compile(r"\benters\b(?! the battlefield)")  # «enters with three +1/+1 counters», «As X enters»
_IN_MANO = re.compile(r"\bcards in hand\b")  # Library of Alexandria: «seven cards in hand»


def testo_classico(nome: str, testo: str) -> str:
    righe = []
    for riga in (testo or "").splitlines():
        riga = _SE_STESSA.sub(nome, riga)
        riga = _ENTRA.sub("enters the battlefield", riga)
        riga = _IN_MANO.sub("cards in your hand", riga)
        ridotta = _PROMEMORIA.sub("", riga).strip()
        if ridotta:  # una riga fatta solo di promemoria (es. «({T}: Add {W} or {U}.)» delle doppie) resta com'è
            riga = ridotta
        righe.append(riga)
    return "\n".join(righe)


def mazzo_da_lista(conn: sqlite3.Connection, lista: dict[str, int]) -> list[Carta]:
    """Trasforma {nome: copie} in una lista di istanze Carta. Solleva KeyError per carte sconosciute."""
    mazzo = []
    for nome, copie in lista.items():
        if cerca(conn, nome) is None:
            raise KeyError(f"carta sconosciuta: {nome}")
        mazzo.extend(cerca(conn, nome) for _ in range(copie))
    return mazzo


class CostruttoreMazzi:
    """Da {nome: copie} a carte nuove, leggendo il database delle carte. A differenza di una lambda si può salvare
    con pickle insieme all'incontro (vedi app/salvataggio.py); la connessione si riapre al bisogno."""

    _connessioni: dict[str, sqlite3.Connection] = {}

    def __init__(self, percorso: Path | str | None = None) -> None:
        self.percorso = str(percorso) if percorso else None  # None = il database predefinito (DB_CARTE)

    def __call__(self, lista: dict[str, int]) -> list[Carta]:
        percorso = self.percorso or str(DB_CARTE)
        if percorso not in self._connessioni:
            self._connessioni[percorso] = connetti(percorso)
        return mazzo_da_lista(self._connessioni[percorso], lista)


def cerca_per_testo(conn: sqlite3.Connection, testo: str, limite: int = 30, colore: str = "", tipo: str = "") -> list[dict]:
    """Carte per nome (o pezzo di nome), con filtri facoltativi: colore W/U/B/R/G (nel costo) o C (incolore,
    terre comprese) e tipo (es. «Creature», «Instant», «Land»)."""
    condizioni, parametri = ["nome LIKE ?"], [f"%{testo.strip()}%"]
    if colore in ("W", "U", "B", "R", "G"):
        condizioni.append("costo LIKE ?")
        parametri.append(f"%{{{colore}}}%")
    elif colore == "C":
        condizioni.append(" AND ".join(f"costo NOT LIKE '%{{{c}}}%'" for c in "WUBRG"))
    if tipo:
        condizioni.append("tipo LIKE ?")
        parametri.append(f"%{tipo}%")
    righe = conn.execute(
        f"SELECT nome, tipo, costo, forza, costituzione, testo FROM carte WHERE {' AND '.join(condizioni)} "
        "ORDER BY nome LIKE ? DESC, nome LIMIT ?",
        (*parametri, f"{testo.strip()}%", limite),
    ).fetchall()
    return [dict(r) for r in righe]
