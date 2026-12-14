r"""Riscrive in app/web/dojo.html la sezione «Dalle partite vere» (tra i due commenti PARTITE VERE) da
app/partite_vere.py, così il Dojo e il Maestro dicono le stesse cose. Uso: .venv\Scripts\python.exe tools\dojo_partite_vere.py"""
import html
import os
import sys
from pathlib import Path

sys.path.insert(0, os.getcwd())
from app import partite_vere  # noqa: E402

INIZIO, FINE = "<!-- PARTITE VERE: inizio (tools/dojo_partite_vere.py) -->", "<!-- PARTITE VERE: fine -->"


def sezione() -> str:
    righe = [INIZIO, '  <section class="kata" id="partite-vere">', '    <div class="sigillo" aria-hidden="true">史</div>',
             '    <div class="corpo">', "      <h2>Dalle partite vere</h2>",
             '      <p class="detto">«Chi ha già perso per un errore ti insegna gratis.»</p>',
             "      <p>Errori e giocate raccontati nei resoconti dei tornei Old School: chi li ha fatti, dove, e cosa "
             "insegnano. Il Maestro, a fine partita, ti cita quella che parla delle tue stesse carte.</p>"]
    for lz in partite_vere.tutte():
        righe.append(f'      <p class="esempio" id="vera-{lz["chiave"]}">{html.escape(lz["testo"])} '
                     f'<a href="{html.escape(lz["url"])}" target="_blank" rel="noopener">{html.escape(lz["chi"])}</a></p>')
    righe.append("      <h3>I piani contro ogni mazzo</h3>")
    for a in partite_vere.ARCHETIPI:
        righe.append(f'      <p class="esempio"><strong>{html.escape(a.nome)}:</strong> {html.escape(a.piano)} '
                     f'<a href="{html.escape(a.url)}" target="_blank" rel="noopener">(fonte)</a></p>')
    righe += ['      <span class="stato fatto">Il Maestro le usa a fine partita</span>', "    </div>", "  </section>", FINE]
    return "\n".join(righe)


def main() -> None:
    p = Path("app/web/dojo.html")
    s = p.read_text(encoding="utf-8")
    if INIZIO in s:
        prima, resto = s.split(INIZIO, 1)
        dopo = resto.split(FINE, 1)[1]
        s = prima + sezione() + dopo
    else:
        s = s.replace("\n  <footer>", "\n" + sezione() + "\n\n  <footer>", 1)
    p.write_text(s, encoding="utf-8")
    print("sezione scritta:", len(partite_vere.LEZIONI), "lezioni,", len(partite_vere.ARCHETIPI), "piani")


if __name__ == "__main__":
    main()
