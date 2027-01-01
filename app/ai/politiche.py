"""Quando e su cosa l'avversaria lancia le magie (e usa le abilità) diverse da creature, terre e Lightning Bolt.
Ogni politica riceve (partita, nome, carta) e ritorna (bersagli, x) se vuole lanciarla adesso, altrimenti None."""
from app.engine import mana
from app.engine.abilita import analizza_abilita
from app.engine.carte_implementate import CARTE_MIGLIORI, valore_carta
from app.engine.effetti import bersaglio_legale
from app.engine.stato import Carta, Fase, Partita
from app.engine.validazione import FASI_PRINCIPALI, fonti_di_mana, puo_attivare, puo_lanciare
from app.engine.zone import Zona

TERRE_BASE = {"Plains", "Island", "Swamp", "Mountain", "Forest"}


# Chaos Orb (avversaria.orb_da_lanciare): permanenti che valgono il lancio anche senza essere creature grosse. I motori
# di vantaggio carte (Sylvan Library, Library of Alexandria) e i blocchi del gioco (Moat, The Abyss) vanno tolti presto.
VALORE_PER_ORB = {
    "Moat": 8, "The Abyss": 8, "Sylvan Library": 7, "Library of Alexandria": 7, "Hypnotic Specter": 7,
    "Royal Assassin": 7, "Old Man of the Sea": 7, "Black Vise": 6, "Mirror Universe": 6, "Millstone": 6, "Disrupting Scepter": 6,
    "Jayemdae Tome": 6, "Icy Manipulator": 6, "Nevinyrral's Disk": 6, "Underworld Dreams": 7, "Chaos Orb": 5,
    # dai report dei tornei (2026-11-23): con questi l'avversario vince, pesca o blocca il gioco
    "Winter Orb": 6, "Time Vault": 7, "Ivory Tower": 5, "Land Tax": 4,
}
SOGLIA_ORB = 6  # da qui in su vale un Chaos Orb di sua iniziativa (una creatura con forza 3 o più)


def valore_per_orb(c: Carta) -> int:
    """Quanto vale distruggere questo permanente con Chaos Orb (stessa scala per i suoi e per quelli avversari)."""
    if c.nome in VALORE_PER_ORB:
        return VALORE_PER_ORB[c.nome]
    if c.is_terra and (anima := next((a for a in analizza_abilita(c) if a.tipo == "anima"), None)):
        # Mishra's Factory (anche animata): una creatura 2/2 che sfugge alle stregonerie (Wrath, Balance) e dà mana
        return 2 * max(anima.forza, c.forza_attuale if c.animata else 0) + 2
    if c.is_creatura:
        return 2 * (c.forza_attuale or 0) + (2 if c.ha("flying") else 0)
    if c.is_terra:
        return 1
    return mana.valore(c.costo) + (3 if mana.mana_prodotto(c) else 0)  # Mox 3, Sol Ring 4


def _mia_principale(p: Partita, nome: str) -> bool:
    return p.giocatore_attivo.nome == nome and p.fase in FASI_PRINCIPALI and not p.pila


def _fine_turno_avversario(p: Partita, nome: str) -> bool:
    return p.giocatore_attivo.nome != nome and p.fase == Fase.FINALE and not p.pila


def _x_massimo(p: Partita, nome: str, carta: Carta, bersagli: list[str]) -> int:
    for x in range(20, -1, -1):
        if puo_lanciare(p, nome, carta, bersagli, x) is None:
            return x
    return -1


def _forza_totale(p: Partita, chi: str) -> int:
    return sum(c.forza_attuale for c in p.giocatore(chi)[Zona.CAMPO] if c.is_creatura)


def valore_bersaglio(p: Partita, c: Carta) -> tuple:
    """Quale creatura avversaria togliere per prima: quelle che rubano carte (Hypnotic Specter) e quelle con
    un'aura addosso (due carte in una, «2-for-1»: mtg.wiki) prima delle grosse ma «stupide»."""
    aure = sum(1 for g in p.giocatori for a in g[Zona.CAMPO] if a.attaccata_a == c.id)
    return (valore_per_orb(c) + 4 * aure, c.forza_attuale, c.costituzione_attuale)


def _migliore_creatura_avversaria(p: Partita, nome: str, fonte: Carta, tipo: str) -> Carta | None:
    avv = p.avversario_di(nome)
    candidate = [c for c in avv[Zona.CAMPO] if c.is_creatura and bersaglio_legale(p, tipo, f"carta:{c.id}", fonte)]
    return max(candidate, key=lambda c: valore_bersaglio(p, c)) if candidate else None


def contromagia(p: Partita, nome: str, carta: Carta):
    if not p.pila:
        return None
    cima = p.pila[-1]
    if cima.controllore == nome or cima.abilita or cima.innesco:
        return None
    rif = f"pila:{cima.id}"
    tipo = {"Counterspell": "magia", "Mana Drain": "magia", "Red Elemental Blast": "blu",
            "Blue Elemental Blast": "rosso"}[carta.nome]
    if not bersaglio_legale(p, tipo, rif, carta):
        return None
    colpisce_i_miei = any(rif_b.startswith("carta:") and (t := p.trova_in_campo(rif_b[6:])) and t[0].nome == nome
                          for rif_b in cima.bersagli)
    # un Bolt in faccia a 20 vita non vale la contromagia (lo studio del mazzo Dreams spendeva Mana Drain così
    # e poi non aveva niente contro Ball Lightning): solo se il danno pesa davvero
    if f"giocatore:{nome}" in cima.bersagli and cima.carta.nome in {*DANNI_FISSI, "Fireball", "Disintegrate"}:
        danno, vita = danno_in_arrivo_su_di_me(p, nome), p.giocatore(nome).vita
        return ([rif], 0) if danno * 2 >= vita or vita <= 8 else None
    mi_colpisce = colpisce_i_miei or f"giocatore:{nome}" in cima.bersagli
    if mi_colpisce or cima.carta.nome in CARTE_MIGLIORI or vale_una_contromagia(p, nome, cima.carta):
        return [rif], 0
    return None


def vale_una_contromagia(p: Partita, nome: str, carta: Carta) -> bool:
    """La contromagia va tenuta per le carte decisive (n00bcon 13: «Counterspell su Greed, poi è passato Underworld
    Dreams»): permanenti pericolosi, creature che fanno male, magie potenti. Con due o più contromagie in mano,
    o con l'avversario quasi senza carte, basta che la magia costi almeno 2."""
    contromagie = sum(1 for c in p.giocatore(nome)[Zona.MANO] if c.nome in ("Counterspell", "Mana Drain"))
    if contromagie >= 2 or len(p.avversario_di(nome)[Zona.MANO]) <= 1:
        return mana.valore(carta.costo) >= 2
    if carta.is_creatura:
        return (carta.forza or 0) >= 3 or carta.ha("flying") or "discards" in carta.testo
    if carta.is_permanente:
        return valore_per_orb(carta) >= 5 or mana.valore(carta.costo) >= 4
    return mana.valore(carta.costo) >= 3 or "{X}" in carta.costo or carta.nome in RISPOSTE_ALLE_CREATURE


DANNI_FISSI = {"Lightning Bolt": 3, "Psionic Blast": 4, "Chain Lightning": 3}


def danno_in_arrivo_su_di_me(p: Partita, nome: str) -> int:
    """I danni che la magia avversaria in cima alla pila sta per fare a lei (Bolt, Psionic Blast, Fireball...)."""
    if not p.pila:
        return 0
    cima = p.pila[-1]
    if cima.controllore == nome or cima.abilita or f"giocatore:{nome}" not in cima.bersagli:
        return 0
    if cima.carta.nome in DANNI_FISSI:
        return DANNI_FISSI[cima.carta.nome]
    if cima.carta.nome in ("Fireball", "Disintegrate"):
        return (cima.x or 0) // max(1, len(cima.bersagli))
    return 0


def swords_per_salvarsi(p: Partita, nome: str, carta: Carta) -> Carta | None:
    """n00bfest 2023: contro un danno letale in pila, Swords to Plowshares sulla PROPRIA creatura fa guadagnare
    vita pari alla sua forza. Sceglie la creatura più piccola che basta."""
    if carta.nome != "Swords to Plowshares":
        return None
    danno, vita = danno_in_arrivo_su_di_me(p, nome), p.giocatore(nome).vita
    if danno < vita:
        return None
    mie = [c for c in p.giocatore(nome)[Zona.CAMPO] if c.is_creatura and vita + c.forza_attuale > danno
           and bersaglio_legale(p, "creatura", f"carta:{c.id}", carta)]
    return min(mie, key=lambda c: (c.forza_attuale, valore_carta(c))) if mie else None


def rimozione(p: Partita, nome: str, carta: Carta):
    from app.ai.avversaria import risposta_a_balance
    if mia := swords_per_salvarsi(p, nome, carta):
        return [f"carta:{mia.id}"], 0
    if risposta_a_balance(p, nome):
        return None
    tipo = "creatura_non_nera_non_artefatto" if carta.nome == "Terror" else "creatura"
    comb = p.combattimento
    if comb and comb.attaccanti and p.giocatore_attivo.nome != nome and not p.pila:
        in_campo = [p.trova_in_campo(i) for i in comb.attaccanti]
        attaccanti = [t[1] for t in in_campo if t and bersaglio_legale(p, tipo, f"carta:{t[1].id}", carta)]
        if attaccanti:
            return [f"carta:{max(attaccanti, key=lambda c: c.forza_attuale).id}"], 0
    if _mia_principale(p, nome) and (c := _migliore_creatura_avversaria(p, nome, carta, tipo)) and c.forza_attuale >= 2:
        return [f"carta:{c.id}"], 0
    return None


# Terre che un giocatore esperto toglie per prime, a parte i colori (vedi punteggio_terra)
TERRE_DI_VALORE = {"Library of Alexandria": 8, "Mishra's Factory": 7, "Strip Mine": 5, "City of Brass": 3}


def _colori_che_usa(p: Partita, chi: str) -> dict[str, int]:
    """Quanto un giocatore usa ogni colore: simboli colorati delle sue carte viste (campo e cimitero)."""
    peso: dict[str, int] = {}
    g = p.giocatore(chi)
    for c in [*g[Zona.CAMPO], *g[Zona.CIMITERO]]:
        if not c.is_terra:
            for colore, n in mana.analizza_costo(c.costo).items():
                if colore in "WUBRG":
                    peso[colore] = peso.get(colore, 0) + n
    return peso


def _fonti_per_colore(p: Partita, chi: str) -> dict[str, list[Carta]]:
    fonti: dict[str, list[Carta]] = {}
    for c in p.giocatore(chi)[Zona.CAMPO]:
        if (f := mana.mana_prodotto(c)) and f.colori != "C":
            for colore in f.colori:
                fonti.setdefault(colore, []).append(c)
    return fonti


def punteggio_terra(p: Partita, nome: str, terra: Carta) -> float:
    """Quanto conviene distruggere questa terra avversaria (Dojo, 2026-11-13). Come un giocatore esperto:
    - Maze of Ith prima di tutto, se ho creature con cui attaccare; Library of Alexandria se l'avversario ha 6-7
      carte in mano (con 7 pesca gratis);
    - le fonti di un colore che l'avversario usa ed è rimasto con poche fonti: togliere l'ultima isola o l'ultima
      pianura vuol dire niente Counterspell o Swords to Plowshares sulla mia creatura (con creature in campo,
      bianco e blu pesano di più);
    - poi le terre utili (Library of Alexandria, Mishra's Factory, Strip Mine) e le doppie."""
    avv = p.avversario_di(nome).nome
    mie_creature = any(c.is_creatura for c in p.giocatore(nome)[Zona.CAMPO])
    if terra.nome == "Maze of Ith":
        if not mie_creature:
            return 4.0
        forza, ruba = minaccia_in_attacco(p, nome)
        if ruba:
            return 45.0  # Hypnotic Specter: ogni attacco che passa gli fa scartare una carta
        if forza >= 2:
            return 40.0
        return 4.0 + 3 * forza  # un 1/1 senza trucchi: meglio colpire il suo mana (Marco, 2026-12-05)
    if terra.nome == "Library of Alexandria" and len(p.giocatore(avv)[Zona.MANO]) >= 6:
        return 35.0  # con 6-7 carte in mano sta per pescare gratis a ogni turno: va tolta subito
    punti = float(TERRE_DI_VALORE.get(terra.nome, 0))
    fonte = mana.mana_prodotto(terra)
    if not fonte or fonte.colori == "C":
        return punti
    usati = _colori_che_usa(p, avv)
    fonti = _fonti_per_colore(p, avv)
    mai_visti = 0.0  # i colori che non gli ho mai visto usare contano una volta sola (City of Brass ne ha cinque)
    for colore in fonte.colori:
        quante = max(len(fonti.get(colore, [])), 1)
        peso = 6 if quante == 1 else 3 / quante  # l'ultima fonte di un colore vale moltissimo
        importanza = float(usati.get(colore, 0))
        if not importanza:
            mai_visti = max(mai_visti, peso)
            continue
        if mie_creature and colore in "WU":  # Swords, Wrath, Counterspell: le risposte alle mie creature
            importanza += 2
        punti += importanza * peso
    punti += mai_visti
    if sum(1 for c in p.giocatore(avv)[Zona.CAMPO] if mana.mana_prodotto(c)) <= 3:
        punti *= 1.5  # ha poco mana: togliergli una terra lo blocca davvero (Marco, 2026-12-05)
    return punti + 0.5 * (len(fonte.colori) - 1)


# Carte che rendono pericoloso anche un attaccante piccolo: con una di queste in mano il Maze va tolto
POTENZIAMENTI = {"Giant Growth": 3, "Blood Lust": 4, "Unholy Strength": 2, "Holy Strength": 1,
                 "Howl from Beyond": 2, "Firebreathing": 2}


def minaccia_in_attacco(p: Partita, nome: str) -> tuple[int, bool]:
    """Quanto fanno male gli attacchi di `nome` se il Maze of Ith non c'è più (Marco, 2026-12-05: «se ha un 1/1 e in
    mano Giant Growth e Berserk mi deve togliere il Maze; se ha un 1/1 che non fa niente e io ho poco mana, deve
    attaccare la mia mana base»; e Hypnotic Specter: senza Maze ogni attacco gli toglie anche una carta).
    Ritorna (forza del suo attaccante migliore con i potenziamenti che ha in mano, se una creatura ruba carte)."""
    from app.engine.inneschi import analizza_inneschi
    creature = [c for c in p.giocatore(nome)[Zona.CAMPO] if c.is_creatura]
    if not creature:
        return 0, False
    ruba = any(i.momento in ("danno_avversario", "danno_giocatore")
               for c in creature for i in analizza_inneschi(c))
    forza = max(c.forza_attuale for c in creature)
    mano = [c.nome for c in p.giocatore(nome)[Zona.MANO]]
    forza += sum(POTENZIAMENTI.get(n, 0) for n in mano)
    if "Berserk" in mano:
        forza *= 2
    return forza, ruba


def terra_da_distruggere(p: Partita, nome: str, fonte: Carta, minimo: float = 0) -> Carta | None:
    """La terra avversaria che conviene togliere con questa fonte (Stone Rain, Strip Mine...), se vale `minimo`."""
    avv = p.avversario_di(nome)
    candidate = [t for t in avv[Zona.CAMPO] if t.is_terra and bersaglio_legale(p, "terra", f"carta:{t.id}", fonte)]
    if not candidate:
        return None
    migliore = max(candidate, key=lambda t: (punteggio_terra(p, nome, t), valore_carta(t)))
    return migliore if punteggio_terra(p, nome, migliore) >= minimo else None


def _fabbriche(p: Partita, chi: str) -> list[Carta]:
    """Le terre di `chi` che diventano creature artefatto (Mishra's Factory): animate o no."""
    return [c for c in p.giocatore(chi)[Zona.CAMPO]
            if c.is_terra and any(a.tipo == "anima" for a in analizza_abilita(c))]


def creatura_artefatto_da_togliere(p: Partita, nome: str, fonte: Carta, tipo: str) -> Carta | None:
    """La creatura artefatto avversaria che una rimozione d'artefatti istantanea deve colpire SUBITO: una Mishra's
    Factory (o Jade Statue) animata che attacca o blocca, o una Factory animata fuori dal combattimento. È un
    bersaglio solo finché è animata: il momento non torna (Marco, 2026-11-22: «se ho una Mishra con cui lo sto
    uccidendo è il primo bersaglio che deve dare con un Divine Offering»)."""
    if "Instant" not in fonte.tipo:
        return None
    avv = p.avversario_di(nome)
    comb = p.combattimento
    in_combattimento = set(comb.attaccanti) | comb.bloccanti() if comb else set()
    candidate = [c for c in avv[Zona.CAMPO] if c.is_creatura and "Artifact" in c.tipo_attuale
                 and (c.id in in_combattimento or (c.is_terra and c.animata))
                 and bersaglio_legale(p, tipo, f"carta:{c.id}", fonte)]
    if not candidate:
        return None
    return max(candidate, key=lambda c: (c.id in in_combattimento, c.forza_attuale, valore_per_orb(c)))


def distruggi_permanente(p: Partita, nome: str, carta: Carta):
    tipo = {"Disenchant": "artefatto_o_incantesimo", "Shatter": "artefatto", "Divine Offering": "artefatto",
            "Crumble": "artefatto", "Desert Twister": "permanente", "Stone Rain": "terra",
            "Sinkhole": "terra", "Ice Storm": "terra"}[carta.nome]
    if tipo != "terra" and not p.pila and (c := creatura_artefatto_da_togliere(p, nome, carta, tipo)):
        return [f"carta:{c.id}"], 0
    if not _mia_principale(p, nome):
        return None
    if tipo == "terra":
        terra = terra_da_distruggere(p, nome, carta)
        return ([f"carta:{terra.id}"], 0) if terra else None
    avv = p.avversario_di(nome)
    candidate = [c for c in avv[Zona.CAMPO] if bersaglio_legale(p, tipo, f"carta:{c.id}", carta)]
    if not candidate:
        return None
    migliore = max(candidate, key=lambda c: (valore_per_orb(c), valore_carta(c)))
    # Da esperta: una rimozione istantanea non si spreca su un Mox se lui ha una Mishra's Factory. Si tiene per
    # quando la Factory si anima (attacca o blocca), che vale di più. Le cose davvero pericolose si tolgono subito.
    fabbriche = _fabbriche(p, avv.nome) if "Instant" in carta.tipo and tipo != "permanente" else []
    if fabbriche and valore_per_orb(migliore) < max(valore_per_orb(f) for f in fabbriche):
        return None
    return [f"carta:{migliore.id}"], 0


def terre_avvelenate(p: Partita, nome: str) -> list[tuple[Carta, int]]:
    """Le terre stappate dell'avversario con Psychic Venom (di chiunque sia l'aura), con i danni che fa tapparle,
    dalla più dolorosa."""
    from app.engine import speciali
    aure = [a for g in p.giocatori for a in g[Zona.CAMPO] if a.attaccata_a]
    terre = [(t, sum(speciali.danni_veleno(a) for a in aure if a.attaccata_a == t.id))
             for t in p.avversario_di(nome)[Zona.CAMPO] if t.is_terra and not t.tappata]
    return sorted(((t, n) for t, n in terre if n), key=lambda x: -x[1])


def artefatto_da_tappare(p: Partita, nome: str, fonte: Carta) -> Carta | None:
    """Relic Barrier nel mantenimento avversario: l'artefatto stappato che da tappato non serve più in quel turno
    (abilità con {T}, poi mana). Gli altri (Black Vise, Juggernaut già visto tra le creature) non cambiano."""
    def peso(t: Carta) -> float:
        if any(a.tappa for a in analizza_abilita(t)):
            return 10 + valore_per_orb(t)
        prodotto = mana.mana_prodotto(t)
        return 0 if prodotto is None or prodotto.sacrifica else 1 + prodotto.quantita
    possibili = [t for t in p.avversario_di(nome)[Zona.CAMPO] if not t.tappata and peso(t) > 0
                 and bersaglio_legale(p, "artefatto", f"carta:{t.id}", fonte)]
    return max(possibili, key=peso, default=None)


def tappa_il_veleno(p: Partita, nome: str, fonte: Carta, tipo_bersaglio: str) -> list[str] | None:
    """Icy Manipulator, Twiddle: tappare la terra avvelenata avversaria (Psychic Venom fa i danni). Subito se i danni
    la finiscono, altrimenti alla fine del turno avversario (Icy si stappa nel suo turno: è gratis)."""
    terre = [(t, n) for t, n in terre_avvelenate(p, nome) if bersaglio_legale(p, tipo_bersaglio, f"carta:{t.id}", fonte)]
    if not terre or p.pila:
        return None
    terra, danni = terre[0]
    if danni >= p.avversario_di(nome).vita or _fine_turno_avversario(p, nome):
        return [f"carta:{terra.id}"]
    return None


def twiddle(p: Partita, nome: str, carta: Carta):
    """Stappa il suo Time Vault (poi lo riattiva: un altro turno). Altrimenti Twiddle per chiudere: prima del
    combattimento tappa l'unico bloccante che impedisce un attacco letale (n00bcon 2024: «tapped my Flying Men on
    defense with a Twiddle and got the final damage through»)."""
    vault = next((c for c in p.giocatore(nome)[Zona.CAMPO] if c.tappata
                  and any(ab.tipo == "turno_extra" for ab in analizza_abilita(c))), None)
    if vault:
        return [f"carta:{vault.id}"], 0
    if veleno := tappa_il_veleno(p, nome, carta, "artefatto_creatura_o_terra"):  # Psychic Venom
        return veleno, 0
    if not (_mia_principale(p, nome) and p.fase == Fase.PRINCIPALE_1):
        return None
    from app.engine import combattimento
    avv = p.avversario_di(nome)
    attaccanti = combattimento.possibili_attaccanti(p, nome)
    if not attaccanti:
        return None
    forza = sum(c.forza_attuale for c in attaccanti)
    bloccanti = [b for b in avv[Zona.CAMPO] if b.is_creatura and not b.tappata]
    if forza < avv.vita or len(bloccanti) != 1:
        return None
    if forza - max(c.forza_attuale for c in attaccanti) >= avv.vita:
        return None  # è già letale anche se blocca
    return [f"carta:{bloccanti[0].id}"], 0


def _artefatti_di(p: Partita, proprietario: str) -> list[Carta]:
    return [c for g in p.giocatori for c in g[Zona.CAMPO]
            if "Artifact" in c.tipo_attuale and (c.proprietario or g.nome) == proprietario]


def hurkyl(p: Partita, nome: str, carta: Carta):
    """Rimanda in mano gli artefatti avversari quando valgono almeno 4 di mana (o sono 3): alla fine del suo turno o
    nel proprio turno, così lei deve rigiocarli."""
    avv = p.avversario_di(nome).nome
    suoi = _artefatti_di(p, avv)
    if (sum(mana.valore(c.costo) for c in suoi) >= 4 or len(suoi) >= 3) and (
            _fine_turno_avversario(p, nome) or _mia_principale(p, nome)):
        return [f"giocatore:{avv}"], 0
    return None


def mana_short(p: Partita, nome: str, carta: Carta):
    """Nel mantenimento avversario, se ha almeno 3 terre stappate: le tappa tutte per il suo turno."""
    avv = p.avversario_di(nome)
    if (p.giocatore_attivo.nome == avv.nome and p.fase == Fase.MANTENIMENTO and not p.pila
            and sum(1 for c in avv[Zona.CAMPO] if c.is_terra and not c.tappata) >= 3):
        return [f"giocatore:{avv.nome}"], 0
    return None


def transmute(p: Partita, nome: str, carta: Carta):
    """Sacrifica l'artefatto meno prezioso per il migliore del grimorio, se quello vale di più e ha il mana per
    l'eventuale differenza (dopo aver pagato Transmute)."""
    if not _mia_principale(p, nome):
        return None
    io = p.giocatore(nome)
    miei = [c for c in io[Zona.CAMPO] if "Artifact" in c.tipo_attuale]
    nel_grimorio = [c for c in io[Zona.GRIMORIO] if "Artifact" in c.tipo]
    if not miei or not nel_grimorio:
        return None
    via, cerca = min(miei, key=valore_carta), max(nel_grimorio, key=valore_carta)
    differenza = max(0, mana.valore(cerca.costo) - mana.valore(via.costo))
    mana_disponibile = sum(f.quantita for f in fonti_di_mana(p, nome) if f.carta is not via) + sum(io.riserva.values())
    if valore_carta(cerca) > valore_carta(via) and mana_disponibile >= mana.valore(carta.costo) + differenza:
        return [], 0
    return None


def purga(p: Partita, nome: str, carta: Carta):
    """Psychic Purge: 1 danno a una creatura avversaria che muore (forza più alta), nella propria principale."""
    if not _mia_principale(p, nome):
        return None
    deboli = [c for c in p.avversario_di(nome)[Zona.CAMPO] if c.is_creatura and c.costituzione_attuale - c.danni <= 1
              and bersaglio_legale(p, "qualsiasi", f"carta:{c.id}", carta)]
    return ([f"carta:{max(deboli, key=lambda c: c.forza_attuale).id}"], 0) if deboli else None


def _spazzata(condizione, soglia: float):
    """Tsunami, Tranquility, Shatterstorm: solo se all'avversario costa almeno `soglia` più che a lei."""
    def politica(p: Partita, nome: str, carta: Carta):
        if not _mia_principale(p, nome):
            return None
        def peso(g):
            return sum(1 + mana.valore(c.costo) for c in g[Zona.CAMPO] if condizione(c))
        return ([], 0) if peso(p.avversario_di(nome)) - peso(p.giocatore(nome)) >= soglia else None
    return politica


def power_sink(p: Partita, nome: str, carta: Carta):
    """Come una contromagia, con X = il mana che l'avversario può ancora usare + 1 (così non riesce a pagare)."""
    if contromagia_generica(p, nome, carta) is None:
        return None
    avv = p.pila[-1].controllore
    x = sum(f.quantita for f in fonti_di_mana(p, avv)) + sum(p.giocatore(avv).riserva.values()) + 1
    if puo_lanciare(p, nome, carta, [f"pila:{p.pila[-1].id}"], x) is None:
        return [f"pila:{p.pila[-1].id}"], x
    return None


def contromagia_generica(p: Partita, nome: str, carta: Carta):
    """La stessa scelta di Counterspell, per le contromagie con un altro nome (Power Sink)."""
    if not p.pila:
        return None
    cima = p.pila[-1]
    if cima.controllore == nome or cima.abilita or cima.innesco:
        return None
    mi_colpisce = any(r.startswith("giocatore:" + nome) or
                      (r.startswith("carta:") and (t := p.trova_in_campo(r[6:])) and t[0].nome == nome)
                      for r in cima.bersagli)
    if mana.valore(cima.carta.costo) >= 2 or mi_colpisce or cima.carta.nome in CARTE_MIGLIORI:
        return [f"pila:{cima.id}"], 0
    return None


def _sogni_miei(p: Partita, nome: str) -> int:
    """Quanti Underworld Dreams controlla lei: ogni carta che l'avversario pesca gli fa 1 danno."""
    return sum(1 for c in p.giocatore(nome)[Zona.CAMPO] if c.nome == "Underworld Dreams")


def pescate(p: Partita, nome: str, carta: Carta):
    mano = len(p.giocatore(nome)[Zona.MANO]) - 1
    avv = p.avversario_di(nome)
    if sogni := _sogni_miei(p, nome):
        # con Underworld Dreams le pescate forzate diventano danni (DreamyDiamondWalls: «shoots him with it»)
        if carta.nome == "Ancestral Recall" and avv.vita <= 3 * sogni:
            return [f"giocatore:{avv.nome}"], 0
        if carta.nome == "Wheel of Fortune" and _mia_principale(p, nome) and avv.vita <= 7 * sogni:
            return [], 0
    grimorio, suo_grimorio = len(p.giocatore(nome)[Zona.GRIMORIO]), len(avv[Zona.GRIMORIO])
    if carta.nome == "Ancestral Recall" and suo_grimorio < 3:  # pesca da un grimorio vuoto: perde
        return [f"giocatore:{avv.nome}"], 0
    if carta.nome == "Ancestral Recall" and grimorio >= 3 and (
            _fine_turno_avversario(p, nome) or (_mia_principale(p, nome) and mano <= 2)):
        return [f"giocatore:{nome}"], 0
    if carta.nome == "Braingeyser" and (_fine_turno_avversario(p, nome) or _mia_principale(p, nome)):
        x = _x_massimo(p, nome, carta, [f"giocatore:{nome}"])
        if x > suo_grimorio:  # gli svuota il grimorio: perde (prima Twiddle Vault si lanciava X=14 su di sé)
            return [f"giocatore:{avv.nome}"], x
        x = min(x, grimorio - 2)  # su di sé, mai fino a restare senza carte
        return ([f"giocatore:{nome}"], x) if x >= 3 else None
    if carta.nome in ("Timetwister", "Wheel of Fortune") and _mia_principale(p, nome) and mano <= 1:
        return [], 0
    return None


def tutor_e_turni(p: Partita, nome: str, carta: Carta):
    if not _mia_principale(p, nome):
        return None
    if carta.nome == "Time Walk" and p.fase == Fase.PRINCIPALE_1:
        return [], 0
    if carta.nome == "Demonic Tutor":
        return [], 0
    if carta.nome == "Regrowth":
        cimitero = [c for c in p.giocatore(nome)[Zona.CIMITERO] if not c.is_terra]
        if cimitero:
            return [f"cimitero:{max(cimitero, key=valore_carta).id}"], 0
    return None


def mind_twist(p: Partita, nome: str, carta: Carta):
    """Grosso, e quando l'avversario non può rispondere: se ha poche carte e {U}{U} stappati con una contromagia
    possibile, si aspetta che si tappi (n00bcon 2024: «When he finally tapped out ... I played my Mind Twist»);
    con la mano piena (dopo Timetwister o Wheel of Fortune) si lancia subito."""
    avv = p.avversario_di(nome).nome
    from app.ai.avversaria import _fonti_stappate
    carte = len(p.giocatore(avv)[Zona.MANO])
    if carte <= 3 and _fonti_stappate(p, avv, "U") >= 2:
        return None
    if _mia_principale(p, nome) and carte >= 2:
        x = min(_x_massimo(p, nome, carta, [f"giocatore:{avv}"]), len(p.giocatore(avv)[Zona.MANO]))
        if x >= 2:
            return [f"giocatore:{avv}"], x
    return None


def amnesia(p: Partita, nome: str, carta: Carta):
    """Con almeno tre carte nella mano avversaria (in media una su tre è una terra e resta)."""
    avv = p.avversario_di(nome)
    return ([f"giocatore:{avv.nome}"], 0) if _mia_principale(p, nome) and len(avv[Zona.MANO]) >= 3 else None


def danni_x(p: Partita, nome: str, carta: Carta):
    """Fireball / Disintegrate / Psionic Blast: alla faccia se è letale, altrimenti sulla creatura migliore che muore."""
    avv = p.avversario_di(nome)
    faccia = f"giocatore:{avv.nome}"
    if carta.nome == "Psionic Blast":
        if p.giocatore(nome).vita <= 6:
            return None
        if avv.vita <= 4:
            return [faccia], 0
        if (c := _creatura_che_muore(p, nome, carta, 4)) and _mia_principale(p, nome):
            return [f"carta:{c.id}"], 0
        return None
    x = _x_massimo(p, nome, carta, [faccia])
    if x >= avv.vita:
        return [faccia], x
    if carta.nome == "Fireball" and _mia_principale(p, nome) and (due := _due_creature_che_muoiono(p, nome, carta)):
        return due
    if _mia_principale(p, nome) and (c := _creatura_che_muore(p, nome, carta, x)):
        return [f"carta:{c.id}"], c.costituzione_attuale - c.danni
    return None


def _due_creature_che_muoiono(p: Partita, nome: str, carta: Carta):
    """Fireball divisa: le due creature avversarie migliori che muoiono entrambe con X // 2 danni a testa."""
    candidate = sorted((c for c in p.avversario_di(nome)[Zona.CAMPO] if c.is_creatura and c.forza_attuale >= 2
                        and bersaglio_legale(p, "qualsiasi", f"carta:{c.id}", carta)),
                       key=lambda c: (c.forza_attuale, c.costituzione_attuale), reverse=True)[:2]
    if len(candidate) < 2:
        return None
    bersagli = [f"carta:{c.id}" for c in candidate]
    x = 2 * max(c.costituzione_attuale - c.danni for c in candidate)
    if x <= 0 or puo_lanciare(p, nome, carta, bersagli, x) is not None:
        return None
    return bersagli, x


def _creatura_che_muore(p: Partita, nome: str, fonte: Carta, danni: int) -> Carta | None:
    candidate = [c for c in p.avversario_di(nome)[Zona.CAMPO] if c.is_creatura
                 and bersaglio_legale(p, "qualsiasi", f"carta:{c.id}", fonte)
                 and 0 < c.costituzione_attuale - c.danni <= danni and c.forza_attuale >= 2]
    return max(candidate, key=lambda c: (c.forza_attuale, c.costituzione_attuale)) if candidate else None


def inversione(p: Partita, nome: str, carta: Carta):
    """Reverse Damage: quando sta per prendere almeno 3 danni da una fonte sola (una magia contro di lei, un
    attaccante non bloccato dopo i blocchi), o comunque danni letali."""
    from app.ai.avversaria import danni_in_arrivo_da, danni_minacciati
    fonti = {o.carta.id: o.carta for o in p.pila} | {c.id: c for c in p.avversario_di(nome)[Zona.CAMPO]}
    comb = p.combattimento
    if not p.pila and not (comb and comb.bloccanti_dichiarati and not comb.danni_inflitti):
        return None
    migliore = max((danni_in_arrivo_da(p, nome, c) for c in fonti.values()), default=0)
    vita = p.giocatore(nome).vita
    if migliore >= 3 or (migliore >= 1 and danni_minacciati(p, nome) >= vita):
        return [], 0
    return None


def recall(p: Partita, nome: str, carta: Carta):
    """Recall per X=1 se nel cimitero c'è una carta tra le migliori (Ancestral, Time Walk...)."""
    g = p.giocatore(nome)
    if _mia_principale(p, nome) and len(g[Zona.MANO]) >= 2 and any(c.nome in CARTE_MIGLIORI for c in g[Zona.CIMITERO]):
        return [], 1
    return None


def _fonti(p: Partita, chi: str) -> int:
    """Terre e altre fonti di mana in campo."""
    return sum(1 for c in p.giocatore(chi)[Zona.CAMPO] if c.is_terra or mana.mana_prodotto(c))


def _acceleratori(p: Partita, chi: str) -> int:
    """Fonti di mana in campo che non sono terre (Moxen, Sol Ring, Birds): restano dopo Armageddon."""
    return sum(1 for c in p.giocatore(chi)[Zona.CAMPO] if not c.is_terra and mana.mana_prodotto(c))


def spazza(p: Partita, nome: str, carta: Carta):
    if not _mia_principale(p, nome):
        return None
    avv = p.avversario_di(nome).nome
    mie, sue = _forza_totale(p, nome), _forza_totale(p, avv)
    if carta.nome == "Wrath of God":
        loro = len([c for c in p.giocatore(avv)[Zona.CAMPO] if c.is_creatura])
        if sue >= mie + 4 and loro >= 2:
            return [], 0
        # in pericolo non si aspetta il momento ideale (mtg.wiki, Card advantage): vita bassa o colpo letale in arrivo,
        # e l'avversario ha più forza in campo, anche con una creatura sola (al banco del repository pubblico The Deck
        # perdeva 78 partite su 300 con Wrath of God in mano)
        vita = p.giocatore(nome).vita
        if loro and sue > mie and (vita <= 8 or sue >= vita):
            return [], 0
    if carta.nome == "Armageddon":
        # da esperta: quando è avanti sul tavolo e dopo le terre resta con almeno lo stesso mana dell'avversario
        terre_sue = sum(1 for c in p.giocatore(avv)[Zona.CAMPO] if c.is_terra)
        if mie >= 4 and mie >= sue + 3 and _acceleratori(p, nome) >= _acceleratori(p, avv) and terre_sue >= 2:
            return [], 0
    return None


def _valore_creatura(c: Carta) -> float:
    return 1 + c.forza_attuale + c.costituzione_attuale / 2


def esito_balance(p: Partita, nome: str, mie_terre: int | None = None) -> float:
    """Quanto perde l'avversario meno quanto perde lei con Balance adesso (terre, carte in mano, creature;
    ciascuno si tiene le carte migliori). mie_terre: quante terre avrebbe lei (per provare la Strip Mine sulla
    propria terra prima di Balance)."""
    avv = p.avversario_di(nome).nome
    terre = {chi: sum(1 for c in p.giocatore(chi)[Zona.CAMPO] if c.is_terra) for chi in (nome, avv)}
    if mie_terre is not None:
        terre[nome] = mie_terre
    mani = {nome: len(p.giocatore(nome)[Zona.MANO]) - 1, avv: len(p.giocatore(avv)[Zona.MANO])}  # -1: Balance stessa
    creature = {chi: sorted((_valore_creatura(c) for c in p.giocatore(chi)[Zona.CAMPO] if c.is_creatura))
                for chi in (nome, avv)}
    minimo_creature = min(len(v) for v in creature.values())

    def perdita(chi):
        return (2.5 * (terre[chi] - min(terre.values())) + 1.2 * (mani[chi] - min(mani.values()))
                + sum(creature[chi][:len(creature[chi]) - minimo_creature]))
    guadagno = perdita(avv) - perdita(nome)
    minaccia = sum(c.forza_attuale for c in p.giocatore(avv)[Zona.CAMPO] if c.is_creatura)
    if minaccia >= p.giocatore(nome).vita and len(creature[avv]) > minimo_creature:
        guadagno += 10  # le sue creature la ucciderebbero: Balance la salva
    return guadagno


def _mana_senza_terre(p: Partita, chi: str) -> int:
    """Mana dai permanenti che non sono terre (Mox, Sol Ring, Mana Vault...), Black Lotus escluso (si consuma)."""
    return sum(f.quantita for c in p.giocatore(chi)[Zona.CAMPO]
               if not c.is_terra and (f := mana.mana_prodotto(c)) and not f.sacrifica)


def strip_per_balance(p: Partita, nome: str):
    """La giocata di Marco contro The Deck (Dojo, kata 17): Strip Mine sulla PROPRIA terra, poi Balance. Restando
    senza terre (o quasi), Balance costringe l'avversario a scendere allo stesso numero, e intanto gli svuota mano e
    campo. Solo se Balance si paga ancora senza la Strip Mine e la terra distrutta (Mox, Sol Ring...), se
    l'avversario perde almeno 3 terre, se lei ha più mana da artefatti di lui e se così Balance rende chiaramente
    di più. Ritorna (Strip Mine, abilità, [bersaglio]) oppure None."""
    if not _mia_principale(p, nome):
        return None
    g = p.giocatore(nome)
    bilancia = next((c for c in g[Zona.MANO] if c.nome == "Balance"), None)
    if bilancia is None:
        return None
    avv = p.avversario_di(nome).nome
    costo = mana.analizza_costo(bilancia.costo)
    sue_terre = sum(1 for c in p.giocatore(avv)[Zona.CAMPO] if c.is_terra)
    mie_terre = sum(1 for c in g[Zona.CAMPO] if c.is_terra)
    for mina in g[Zona.CAMPO]:
        for ab in analizza_abilita(mina):
            if (ab.tipo != "distruggi" or ab.bersaglio != "terra" or not ab.sacrifica_se
                    or puo_attivare(p, nome, mina, ab) is not None):
                continue
            dopo = mie_terre - 2  # la Strip Mine si sacrifica e porta via una terra sua
            if (sue_terre - dopo < 3 or esito_balance(p, nome, dopo) < max(8.0, esito_balance(p, nome) + 3)
                    or _mana_senza_terre(p, nome) <= _mana_senza_terre(p, avv)):
                return None
            # prima le terre che non servono a pagare Balance (non bianche), poi le altre
            candidate = sorted((t for t in g[Zona.CAMPO] if t.is_terra and t is not mina),
                               key=lambda t: "W" in ((f := mana.mana_prodotto(t)) and f.colori or ""))
            for terra in candidate:
                fonti = [f for f in fonti_di_mana(p, nome) if f.carta is not mina and f.carta is not terra]
                if (mana.piano_pagamento(g.riserva, fonti, costo) is not None
                        and bersaglio_legale(p, "terra", f"carta:{terra.id}", mina)):
                    return mina, ab, [f"carta:{terra.id}"]
    return None


def balance(p: Partita, nome: str, carta: Carta):
    """Quando conviene; ma se prima conviene la Strip Mine sulla propria terra (strip_per_balance), aspetta:
    Balance arriva subito dopo."""
    if _mia_principale(p, nome) and not strip_per_balance(p, nome) and esito_balance(p, nome) >= 4:
        return [], 0
    return None


def terremoto(p: Partita, nome: str, carta: Carta):
    """Earthquake (creature senza volare) / Hurricane (con volare): X per vincere se lei sopravvive; altrimenti il
    più piccolo X che uccide molte più creature avversarie che sue, restando sopra i 5 punti vita."""
    if not _mia_principale(p, nome):
        return None
    avv, me = p.avversario_di(nome), p.giocatore(nome)
    x_max = _x_massimo(p, nome, carta, [])
    vola = carta.nome == "Hurricane"

    def uccise(chi, x):
        return sum(_valore_creatura(c) for c in p.giocatore(chi)[Zona.CAMPO] if c.is_creatura and c.ha("flying") == vola
                   and not c.protetta_da(carta) and 0 < c.costituzione_attuale - c.danni <= x)
    migliore, x_migliore = 0.0, 0
    for x in range(1, x_max + 1):
        if me.vita <= x:
            break
        if avv.vita <= x:
            return [], x
        guadagno = uccise(avv.nome, x) - uccise(nome, x)
        if me.vita - x > 5 and guadagno > migliore:
            migliore, x_migliore = guadagno, x
    return ([], x_migliore) if migliore >= 4 else None


def rimbalzo(p: Partita, nome: str, carta: Carta):
    """Unsummon / Boomerang: sull'attaccante avversario più grosso, prima dei blocchi."""
    comb = p.combattimento
    if not (comb and comb.attaccanti_dichiarati and not comb.bloccanti_dichiarati and not p.pila
            and p.giocatore_attivo.nome != nome):
        return None
    tipo = "creatura" if carta.nome == "Unsummon" else "permanente"
    attaccanti = [t[1] for i in comb.attaccanti if (t := p.trova_in_campo(i))
                  and bersaglio_legale(p, tipo, f"carta:{t[1].id}", carta)]
    grosso = max(attaccanti, key=lambda c: c.forza_attuale, default=None)
    return ([f"carta:{grosso.id}"], 0) if grosso and grosso.forza_attuale >= 3 else None


# Permanenti non creatura che un giocatore esperto toglie di mezzo appena può (Maestro Miyagi, app/ai/maestro.py)
PERMANENTI_PERICOLOSI = {"Sylvan Library": 9, "Moat": 9, "The Abyss": 9, "Mirror Universe": 8, "Millstone": 8,
                         "Black Vise": 7, "Jayemdae Tome": 7, "Library of Alexandria": 8, "Icy Manipulator": 7,
                         "Disrupting Scepter": 7, "Howling Mine": 5, "Bad Moon": 6, "Crusade": 6, "Sol Ring": 6,
                         "Chaos Orb": 6, "Ivory Tower": 6, "Underworld Dreams": 9, "Winter Orb": 7,
                         "Time Vault": 8, "Land Tax": 5, "Copy Artifact": 5, "Nevinyrral's Disk": 7}


def pericolo(t: Carta) -> int:
    """Quanto è importante distruggere un permanente avversario (0 = non vale la pena). Lo usa il Maestro Miyagi;
    l'avversaria usa valore_per_orb."""
    if t.is_terra:
        return 0
    if t.nome in PERMANENTI_PERICOLOSI:
        return PERMANENTI_PERICOLOSI[t.nome]
    if t.is_creatura:
        punti = 2 * (t.forza_attuale or 0) + (2 if t.ha("flying") else 0)
        if "discards" in t.testo or "draw" in t.testo.lower():  # Hypnotic Specter e simili: rubano carte
            punti += 3
        return punti
    return 4 if t.nome in CARTE_MIGLIORI or t.nome.startswith("Mox") else 0


POLITICHE = {
    "Unsummon": rimbalzo, "Boomerang": rimbalzo,
    "Counterspell": contromagia, "Mana Drain": contromagia, "Red Elemental Blast": contromagia,
    "Blue Elemental Blast": contromagia,
    "Swords to Plowshares": rimozione, "Terror": rimozione,
    "Disenchant": distruggi_permanente, "Shatter": distruggi_permanente, "Divine Offering": distruggi_permanente,
    "Crumble": distruggi_permanente, "Twiddle": twiddle, "Desert Twister": distruggi_permanente,
    "Hurkyl's Recall": hurkyl, "Mana Short": mana_short, "Transmute Artifact": transmute,
    "Psychic Purge": purga, "Power Sink": power_sink,
    "Tsunami": _spazzata(lambda c: c.is_terra and "Island" in c.tipo_attuale, 3),
    "Acid Rain": _spazzata(lambda c: c.is_terra and "Forest" in c.tipo_attuale, 3),
    "Tranquility": _spazzata(lambda c: "Enchantment" in c.tipo, 3),
    "Shatterstorm": _spazzata(lambda c: "Artifact" in c.tipo_attuale, 3),
    "Stone Rain": distruggi_permanente,
    "Sinkhole": distruggi_permanente, "Ice Storm": distruggi_permanente,
    "Ancestral Recall": pescate, "Braingeyser": pescate, "Timetwister": pescate, "Wheel of Fortune": pescate,
    "Time Walk": tutor_e_turni, "Demonic Tutor": tutor_e_turni, "Regrowth": tutor_e_turni,
    "Reverse Damage": inversione,
    "Recall": recall, "Mind Twist": mind_twist, "Amnesia": amnesia, "Fireball": danni_x, "Disintegrate": danni_x, "Drain Life": danni_x, "Psionic Blast": danni_x,
    "Wrath of God": spazza, "Armageddon": spazza, "Balance": balance, "Earthquake": terremoto, "Hurricane": terremoto,
}


def vigilia(p: Partita, nome: str, carta: Carta):
    """All Hallow's Eve: fra due turni tutte le creature dei cimiteri tornano in campo (di ciascuno le sue). Conviene
    se nel suo cimitero ci sono creature che valgono molto più di quelle nel cimitero avversario."""
    from app.ai.avversaria import valore_rianimazione
    mie = sum(valore_rianimazione(c) for c in p.giocatore(nome)[Zona.CIMITERO] if "Creature" in c.tipo)
    sue = sum(valore_rianimazione(c) for c in p.avversario_di(nome)[Zona.CIMITERO] if "Creature" in c.tipo)
    return ([], 0) if mie >= sue + 8 else None


def hack(p: Partita, nome: str, carta: Carta):
    """Magical Hack: nella sua fase principale, su una terra avversaria, se le manca un'Isola dall'altra parte (Dandân,
    islandwalk). Gli altri usi (Acid Rain, protezione da un tipo di terra) li lascia all'umano."""
    from app.ai.avversaria import terra_che_gli_serve, valore_terra
    if not _mia_principale(p, nome) or not terra_che_gli_serve(p, nome):
        return None
    if not any(c.is_creatura for c in p.giocatore(nome)[Zona.CAMPO]):
        return None  # senza creature in campo non serve ancora
    terre = [c for c in p.avversario_di(nome)[Zona.CAMPO] if c.is_terra and not c.palude
             and bersaglio_legale(p, "testo_con_terra", f"carta:{c.id}", carta)]
    return ([f"carta:{max(terre, key=valore_terra).id}"], 0) if terre else None


POLITICHE["All Hallow's Eve"] = vigilia
POLITICHE["Magical Hack"] = hack


# --- Mazzo Occhio per occhio (2026-12-31): Fork, Eye for an Eye, Righteousness, Mana Clash ---------------------------

DA_COPIARE = {"Ancestral Recall", "Time Walk", "Demonic Tutor", "Lightning Bolt", "Chain Lightning", "Fireball",
              "Disintegrate", "Drain Life", "Psionic Blast", "Braingeyser", "Mind Twist", "Swords to Plowshares"}


def protetta_da_ali(p: Partita, nome: str) -> bool:
    from app.engine.speciali import ali_protegge
    return ali_protegge(p, nome)


def fork(p: Partita, nome: str, carta: Carta):
    """Fork sulle magie che valgono una carta anche copiate, sue o avversarie; su una contromagia avversaria contro una sua
    magia, per neutralizzarla."""
    cima = p.pila[-1] if p.pila else None
    if cima is None or cima.abilita or cima.innesco or cima.copia or cima.carta.is_permanente:
        return None
    rif = f"pila:{cima.id}"
    if cima.carta.nome in ("Counterspell", "Mana Drain") and cima.controllore != nome:
        return [rif], 0
    if cima.carta.nome not in DA_COPIARE or ("X" in cima.carta.costo and cima.x < 3):
        return None
    if cima.carta.nome == "Mind Twist" and not p.avversario_di(nome)[Zona.MANO]:
        return None
    if cima.carta.nome == "Swords to Plowshares" and not any(
            c.is_creatura and f"carta:{c.id}" not in cima.bersagli for c in p.avversario_di(nome)[Zona.CAMPO]):
        return None
    return [rif], 0


def occhio(p: Partita, nome: str, carta: Carta):
    """Eye for an Eye: su almeno 3 danni da una fonte avversaria se lei sopravvive, o se così l'avversario muore (almeno
    pari); con Ali from Cairo sopravvive sempre."""
    from app.ai.avversaria import danni_in_arrivo_da, danni_minacciati
    comb = p.combattimento
    if not p.pila and not (comb and comb.bloccanti_dichiarati and not comb.danni_inflitti):
        return None
    g = p.giocatore(nome)
    coperte = {i for i, _ in getattr(g, "occhi", [])}
    fonti = [o.carta for o in p.pila if o.controllore != nome] + list(p.avversario_di(nome)[Zona.CAMPO])
    colpo = max((danni_in_arrivo_da(p, nome, c) for c in fonti if c.id not in coperte), default=0)
    sopravvive = g.vita > danni_minacciati(p, nome) or protetta_da_ali(p, nome)
    if (colpo >= 3 and sopravvive) or colpo >= p.avversario_di(nome).vita:
        return [], 0
    return None


def rettitudine(p: Partita, nome: str, carta: Carta):
    """Righteousness su un suo bloccante che da solo non ucciderebbe l'attaccante (o morirebbe) e con +7/+7 sì."""
    comb = p.combattimento
    if p.pila or not comb or not comb.bloccanti_dichiarati or comb.danni_inflitti or p.giocatore_attivo.nome == nome:
        return None
    scelte = []
    for id_attaccante, bloccanti in comb.blocchi.items():
        attaccante = p.trova_in_campo(id_attaccante)
        miei = [t[1] for i in bloccanti if (t := p.trova_in_campo(i)) and t[0].nome == nome]
        if not attaccante or not miei or attaccante[1].ha("first strike"):
            continue
        a = attaccante[1]
        vita = a.costituzione_attuale - a.danni
        forza = sum(b.forza_attuale for b in miei)
        for b in miei:
            muore = b.costituzione_attuale - b.danni <= a.forza_attuale
            if (forza < vita or muore) and forza + 7 >= vita and bersaglio_legale(p, "creatura_bloccante", f"carta:{b.id}", carta):
                scelte.append((valore_per_orb(a) + (valore_per_orb(b) if muore else 0), b.id))
    valore, id_ = max(scelte, default=(0, ""))
    return ([f"carta:{id_}"], 0) if valore >= 3 else None


def scontro_di_mana(p: Partita, nome: str, carta: Carta):
    """Mana Clash: in media fa gli stessi danni ai due. Con Ali from Cairo sempre, altrimenti per chiudere se è avanti."""
    avv = p.avversario_di(nome)
    if not _mia_principale(p, nome):
        return None
    vita = p.giocatore(nome).vita
    if (protetta_da_ali(p, nome) and not protetta_da_ali(p, avv.nome)) or (avv.vita <= 4 and vita >= avv.vita + 5):
        return [f"giocatore:{avv.nome}"], 0
    return None


POLITICHE.update({"Fork": fork, "Eye for an Eye": occhio, "Righteousness": rettitudine, "Mana Clash": scontro_di_mana})


def scegli_magia(p: Partita, nome: str):
    """La prima magia della mano che una politica vuole lanciare adesso: (carta, bersagli, x) o None."""
    for carta in list(p.giocatore(nome)[Zona.MANO]):
        politica = POLITICHE.get(carta.nome)
        if politica is None or puo_lanciare(p, nome, carta) is not None:
            continue
        scelta = politica(p, nome, carta)
        if scelta and puo_lanciare(p, nome, carta, scelta[0], scelta[1]) is None:
            return carta, scelta[0], scelta[1]
    return None


def sindbad_conviene(p: Partita, nome: str) -> bool:
    """Sindbad (pesca: se non è una terra la scarta) alla fine del turno avversario, quando non serve più per
    bloccare. Con Field of Dreams la cima è scoperta: lo si usa se è una terra (carta in più) o una carta che non
    serve (la si toglie di mezzo), mai su una magia buona."""
    g = p.giocatore(nome)
    if len(g[Zona.GRIMORIO]) <= 5:
        return False  # niente pescate a grimorio quasi vuoto (Millstone avversario)
    if _cima_rivelata(p):
        cima = g[Zona.GRIMORIO][-1]
        return cima.is_terra or not _carta_utile(p, nome, cima)
    return True


def _cima_rivelata(p: Partita) -> bool:
    """Field of Dreams in campo: la prima carta dei grimori è scoperta e la si può guardare."""
    return any(c.nome == "Field of Dreams" for g in p.giocatori for c in g[Zona.CAMPO])


def _carta_utile(p: Partita, chi: str, carta: Carta) -> bool:
    """Una terra serve a chi ne ha poche; una magia serve sempre. Ma a chi è rimasto senza mana (niente terre,
    Mox rotti: la partita di Marco con Field of Dreams, Strip Mine e Disenchant) servono solo le fonti di mana:
    una magia che costa qualcosa non la può lanciare, quindi la si lascia in cima e si macinano le terre."""
    if _fonti(p, chi) == 0:
        return carta.is_terra or bool(mana.mana_prodotto(carta)) or mana.valore(carta.costo) == 0
    if not carta.is_terra:
        return True
    return sum(1 for c in p.giocatore(chi)[Zona.CAMPO] if c.is_terra) < 5


RISPOSTE_ALLE_CREATURE = {"Swords to Plowshares", "Terror", "Lightning Bolt", "Chain Lightning", "Fireball",
                          "Disintegrate", "Psionic Blast", "Wrath of God", "Balance", "Unsummon", "Chaos Orb",
                          "Earthquake"}


def mossa_disperata(p: Partita, nome: str) -> bool:
    """La «mossa disperata» insegnata da Marco (Dojo): c'è una creatura avversaria pericolosa, in mano non ho niente
    per toglierla e in cima al grimorio ho rimesso con Sylvan Library carte che non lo fanno: con Millstone macino
    le mie due carte inutili, così al prossimo turno pesco una carta nuova (magari Swords to Plowshares)."""
    io, avv = p.giocatore(nome), p.avversario_di(nome)
    minaccia = any(c.is_creatura and valore_per_orb(c) >= SOGLIA_ORB for c in avv[Zona.CAMPO])
    risposta_in_mano = any(c.nome in RISPOSTE_ALLE_CREATURE for c in io[Zona.MANO])
    cima = io[Zona.GRIMORIO][-2:]
    note_inutili = bool(cima) and all(c.nota_in_cima and c.nome not in RISPOSTE_ALLE_CREATURE for c in cima)
    return minaccia and not risposta_in_mano and note_inutili and len(io[Zona.GRIMORIO]) > 10


def bersaglio_millstone(p: Partita, nome: str) -> str | None:
    """Millstone alla fine del turno avversario. Prima la mossa disperata (vedi mossa_disperata); poi come
    «Conceding Dreams» (Wak Wak): con Field of Dreams in campo si guarda la cima dei grimori; si macina
    l'avversario solo se la sua prossima carta gli serve, altrimenti la si lascia lì e, se la propria cima non
    serve, si macina sé stessi. Senza Field of Dreams si macina sempre l'avversario."""
    avv, io = p.avversario_di(nome), p.giocatore(nome)
    if mossa_disperata(p, nome):
        return nome  # macina le carte inutili rimesse in cima con Sylvan Library per pescare una risposta
    if not _cima_rivelata(p):
        return avv.nome
    if avv[Zona.GRIMORIO] and _carta_utile(p, avv.nome, avv[Zona.GRIMORIO][-1]):
        return avv.nome
    if io[Zona.GRIMORIO] and len(io[Zona.GRIMORIO]) > 10 and not _carta_utile(p, nome, io[Zona.GRIMORIO][-1]):
        return nome
    return None


# --- Creature che si sacrificano per distruggere un artefatto (Scavenger Folk, Dojo kata 18) -------------------

def abilita_sacrificio_artefatto(c: Carta):
    """«{G}, {T}, Sacrifice Scavenger Folk: Destroy target artifact.» e simili, su una creatura; altrimenti None."""
    if not c.is_creatura:
        return None
    return next((ab for ab in analizza_abilita(c) if ab.tipo == "distruggi" and ab.sacrifica_se
                 and ab.bersaglio in ("artefatto", "artefatto_o_incantesimo")), None)


def artefatto_da_colpire(p: Partita, nome: str, fonte: Carta, tipo: str) -> Carta | None:
    """L'artefatto (o incantesimo) avversario più importante che quell'abilità può distruggere."""
    candidati = [c for c in p.avversario_di(nome)[Zona.CAMPO] if bersaglio_legale(p, tipo, f"carta:{c.id}", fonte)]
    return max(candidati, key=lambda c: (valore_per_orb(c), valore_carta(c))) if candidati else None


def pronta_a_sacrificarsi(p: Partita, nome: str, c: Carta) -> Carta | None:
    """Mentre si dichiarano i bloccanti (senza priorità): la creatura potrà poi sacrificarsi, cioè è stappata,
    non ha debolezza da evocazione se l'abilità la tappa, il mana c'è con le altre fonti e c'è un bersaglio?
    Ritorna il bersaglio."""
    ab = abilita_sacrificio_artefatto(c)
    if ab is None or c.tappata or (ab.tappa and p.ha_debolezza_da_evocazione(c)):
        return None
    g = p.giocatore(nome)
    terre_avv = p.avversario_di(nome)[Zona.CAMPO]
    fonti = [f for x in g[Zona.CAMPO] if x is not c and not x.tappata
             and not (x.is_creatura and p.ha_debolezza_da_evocazione(x))
             and (f := mana.fonte_in_partita(x, terre_avv))]
    if mana.piano_pagamento(g.riserva, fonti, mana.analizza_costo(ab.costo_mana)) is None:
        return None
    return artefatto_da_colpire(p, nome, c, ab.bersaglio)


def _sacrificio_artefatto(p: Partita, nome: str):
    """La giocata dei maestri con Scavenger Folk: blocca, poi prima dei danni si sacrifica e distrugge un
    artefatto. L'attaccante resta bloccato (non colpisce il giocatore) e l'artefatto se ne va: due carte per una.
    Lo stesso se attacca ed è stata bloccata. Fuori dal combattimento, nella sua fase principale o alla fine del
    turno avversario: subito se l'avversario non ha creature (non servirà a bloccare), altrimenti solo contro un
    artefatto pericoloso (valore_per_orb ≥ SOGLIA_ORB)."""
    comb = p.combattimento
    in_combattimento = set()
    if comb and comb.bloccanti_dichiarati and not comb.danni_inflitti:
        in_combattimento = set(comb.bloccanti()) | {a for a in comb.blocchi if comb.blocchi[a]}
    creature_avv = any(c.is_creatura for c in p.avversario_di(nome)[Zona.CAMPO])
    for c in list(p.giocatore(nome)[Zona.CAMPO]):
        ab = abilita_sacrificio_artefatto(c)
        if ab is None or puo_attivare(p, nome, c, ab) is not None:
            continue
        bersaglio = artefatto_da_colpire(p, nome, c, ab.bersaglio)
        if bersaglio is None:
            continue
        if c.id in in_combattimento and not p.pila:
            return c, ab, [f"carta:{bersaglio.id}"]
        if not (_mia_principale(p, nome) or _fine_turno_avversario(p, nome)):
            continue
        if not creature_avv:  # nessuno da bloccare: sul suo artefatto che vale di più
            migliore = max((t for t in p.avversario_di(nome)[Zona.CAMPO]
                            if bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)), key=valore_carta)
            return c, ab, [f"carta:{migliore.id}"]
        if valore_per_orb(bersaglio) >= SOGLIA_ORB:
            return c, ab, [f"carta:{bersaglio.id}"]
    return None


VITA_PER_GREED = 8  # sotto non paga vita per pescare


def _conviene_pagare_vita(p: Partita, nome: str, ab) -> bool:
    """Greed: una carta in più se resta lontana dalla morte, non deve scartarla e non svuota il grimorio."""
    g = p.giocatore(nome)
    colpo = sum(c.forza_attuale for c in p.avversario_di(nome)[Zona.CAMPO] if c.is_creatura)
    return (g.vita - ab.costo_vita >= max(VITA_PER_GREED, 2 * colpo) and len(g[Zona.MANO]) < 6
            and len(g[Zona.GRIMORIO]) > 5)


def _da_rimandare_in_mano(p: Partita, nome: str, fonte: Carta, ab) -> Carta | None:
    """Witch Hunter: dopo i blocchi l'attaccante libero più forte; nella sua principale, prima di attaccare, la creatura
    avversaria più cara (almeno 3 di mana) o una pedina, che così sparisce."""
    from app.ai.avversaria import attaccanti_liberi
    from app.engine.mana import valore
    avv, comb = p.avversario_di(nome), p.combattimento
    if p.pila:
        return None
    if comb and comb.bloccanti_dichiarati:
        prede = [c for c in attaccanti_liberi(p, nome) if c.forza_attuale >= 3]
    elif p.giocatore_attivo.nome == nome and p.fase == Fase.PRINCIPALE_1:
        prede = [c for c in avv[Zona.CAMPO] if c.is_creatura and (c.pedina or valore(c.costo) >= 3)]
    else:
        return None
    prede = [c for c in prede if bersaglio_legale(p, ab.bersaglio, f"carta:{c.id}", fonte, nome)]
    return max(prede, key=lambda c: (c.pedina, c.forza_attuale, c.id)) if prede else None


def scegli_abilita(p: Partita, nome: str):
    """Abilità di utilità (Chaos Orb è in avversaria.orb_da_lanciare): Strip Mine sulla propria terra prima di
    Balance (strip_per_balance), Scavenger Folk che blocca e si sacrifica (_sacrificio_artefatto), Royal Assassin
    sulla creatura tappata avversaria più forte, Strip Mine sulla terra che conviene togliere (terra_da_distruggere),
    Library of Alexandria e Jayemdae Tome a fine turno avversario, Millstone (bersaglio_millstone), Icy Manipulator
    sulla creatura migliore avversaria nel suo mantenimento."""
    avv = p.avversario_di(nome)
    if combinazione := strip_per_balance(p, nome):
        return combinazione
    if sacrificio := _sacrificio_artefatto(p, nome):
        return sacrificio
    for c in list(p.giocatore(nome)[Zona.CAMPO]):
        for ab in analizza_abilita(c):
            if puo_attivare(p, nome, c, ab) is not None:
                continue
            if ab.tipo == "circolo":  # Circle of Protection: una volta per ogni fonte del colore che sta per colpirla
                from app.ai.avversaria import fonti_minacciose
                from app.engine.azioni import fonte_del_colore
                g = p.giocatore(nome)
                coperte = set(getattr(g, "inversioni", [])) | set(getattr(g, "circoli", []))
                scoperte = [f for f in fonti_minacciose(p, nome)
                            if fonte_del_colore(f, ab.tipo_animato) and f.id not in coperte]
                in_attesa = sum(1 for o in p.pila if o.controllore == nome and o.abilita and o.abilita.tipo == "circolo")
                if len(scoperte) > in_attesa:
                    return c, ab, []
                continue
            if ab.tipo == "vita":  # Dark Heart of the Wood: solo per non morire
                from app.ai.avversaria import danni_minacciati
                in_arrivo = sum(o.abilita.quante for o in p.pila
                                if o.controllore == nome and o.abilita and o.abilita.tipo == "vita")
                vita = p.giocatore(nome).vita + in_arrivo
                if vita - danni_minacciati(p, nome) <= 0 or vita <= 2:
                    return c, ab, []
                continue
            # Demonic Hordes (una creatura che si tappa): anche le terre base, ma dopo il combattimento
            orde = not ab.sacrifica_se and c.is_creatura
            if (ab.tipo == "distruggi" and ab.bersaglio == "terra" and _mia_principale(p, nome)
                    and (not orde or p.fase == Fase.PRINCIPALE_2)):
                # Strip Mine costa una terra anche a lei: solo per un bersaglio che vale (Maze, ultima fonte di un
                # colore, Library) e se non resta indietro col mana (o ne ha già abbastanza)
                terra = terra_da_distruggere(p, nome, c, minimo=0 if orde else 6)
                if terra and (not ab.sacrifica_se or _fonti(p, nome) >= min(_fonti(p, avv.nome), 4)):
                    return c, ab, [f"carta:{terra.id}"]
            if (ab.tipo == "distruggi" and ab.bersaglio in ("artefatto", "artefatto_o_incantesimo")
                    and not abilita_sacrificio_artefatto(c) and _mia_principale(p, nome)):
                bersagli = [t for t in avv[Zona.CAMPO] if bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)]
                if bersagli:  # altri «distruggi artefatto» attivati: sul suo artefatto migliore
                    return c, ab, [f"carta:{max(bersagli, key=valore_carta).id}"]
            if ab.tipo == "distruggi" and ab.bersaglio == "creatura_tappata":  # Royal Assassin
                tappate = [t for t in avv[Zona.CAMPO] if bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)]
                if tappate:
                    return c, ab, [f"carta:{max(tappate, key=lambda t: (t.forza_attuale, valore_carta(t))).id}"]
            if ab.tipo == "distruggi" and (ab.bersaglio.startswith("creatura_con_")  # Merfolk Assassin
                                             or ab.bersaglio == "djinn_o_efreet"):  # King Suleiman
                prede = [t for t in avv[Zona.CAMPO] if bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)]
                if prede:
                    return c, ab, [f"carta:{max(prede, key=lambda t: (t.forza_attuale, valore_carta(t))).id}"]
            if ab.tipo in ("pesca", "sindbad") and _fine_turno_avversario(p, nome):
                if getattr(ab, "costo_vita", 0) and not _conviene_pagare_vita(p, nome, ab):
                    continue
                return c, ab, []
            if ab.tipo == "ruba" and (_mia_principale(p, nome) or _fine_turno_avversario(p, nome)):  # Aladdin
                from app.ai.avversaria import artefatto_da_rubare
                if artefatto := artefatto_da_rubare(p, nome, c):
                    return c, ab, [f"carta:{artefatto.id}"]
            if ab.tipo == "bottiglia" and _fine_turno_avversario(p, nome):  # Bottle of Suleiman: il Djinn attacca subito
                if p.giocatore(nome).vita > 8 or protetta_da_ali(p, nome):
                    return c, ab, []
            if ab.tipo == "rimbalza" and ab.bersaglio == "creatura_avversaria":  # Witch Hunter
                if preda := _da_rimandare_in_mano(p, nome, c, ab):
                    return c, ab, [f"carta:{preda.id}"]
            if ab.tipo == "turno_extra":  # Time Vault: un turno in più appena è stappato
                return c, ab, []
            if ab.tipo == "pedina" and _fine_turno_avversario(p, nome):  # Serpent Generator: col mana avanzato
                return c, ab, []
            if ab.tipo == "neutralizza" and p.pila:  # Lifeforce sulla magia avversaria del colore giusto
                cima = p.pila[-1]
                if cima.controllore != nome and bersaglio_legale(p, ab.bersaglio, f"pila:{cima.id}", c):
                    return c, ab, [f"pila:{cima.id}"]
            if ab.tipo == "rianima":  # Hell's Caretaker: la creatura migliore del cimitero, se vale più del sacrificio
                morte = [m for m in p.giocatore(nome)[Zona.CIMITERO] if m.is_creatura]
                vive = [v for v in p.giocatore(nome)[Zona.CAMPO] if v.is_creatura]
                if morte and vive and valore_carta(max(morte, key=valore_carta)) > valore_carta(min(vive, key=valore_carta)):
                    return c, ab, [f"cimitero:{max(morte, key=valore_carta).id}"]
            if ab.tipo == "svuota_cimitero" and _fine_turno_avversario(p, nome):  # Tormod's Crypt
                suo = p.avversario_di(nome)[Zona.CIMITERO]
                if sum(1 for x in suo if x.is_creatura) >= 2 or any(x.nome in CARTE_MIGLIORI for x in suo):
                    return c, ab, [f"giocatore:{avv.nome}"]
            if ab.tipo == "sindbad" and _fine_turno_avversario(p, nome) and sindbad_conviene(p, nome):
                return c, ab, []
            if ab.tipo == "macina" and _fine_turno_avversario(p, nome):  # Millstone
                if (chi := bersaglio_millstone(p, nome)) is not None:
                    return c, ab, [f"giocatore:{chi}"]
            if ab.tipo == "scambia_vita" and avv.vita - p.giocatore(nome).vita >= 8:  # Mirror Universe
                return c, ab, [f"giocatore:{avv.nome}"]
            if (ab.tipo == "tappa" and p.giocatore_attivo.nome == avv.nome and p.fase == Fase.MANTENIMENTO
                    and not p.pila):
                creature = [t for t in avv[Zona.CAMPO] if t.is_creatura and not t.tappata
                            and bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)]
                if creature:
                    return c, ab, [f"carta:{max(creature, key=lambda t: t.forza_attuale).id}"]
                veleno = [t for t, _ in terre_avvelenate(p, nome) if bersaglio_legale(p, ab.bersaglio, f"carta:{t.id}", c)]
                if veleno:  # niente creature da fermare: la terra avvelenata (danni e un mana in meno)
                    return c, ab, [f"carta:{veleno[0].id}"]
                if ab.bersaglio == "artefatto" and (artefatto := artefatto_da_tappare(p, nome, c)):  # Relic Barrier
                    return c, ab, [f"carta:{artefatto.id}"]
            if ab.tipo == "tappa" and (veleno := tappa_il_veleno(p, nome, c, ab.bersaglio)):
                return c, ab, veleno
    return None
