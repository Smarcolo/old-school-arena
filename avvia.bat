@echo off
REM Avvia Old School Arena su Windows: crea l'ambiente la prima volta, poi apre il browser.
cd /d "%~dp0"
if not exist .venv (
    echo Creo l'ambiente Python...
    python -m venv .venv || goto errore
    call .venv\Scripts\activate.bat
    pip install -r requirements.txt || goto errore
) else (
    call .venv\Scripts\activate.bat
)
REM Aggiornamento automatico: se su GitHub c'e' una versione nuova la scarica (i mazzi e i salvataggi restano)
python -m app.aggiorna
REM app.avvio apre il browser e non fa partire un secondo server se il gioco e' gia' acceso
python -m app.avvio
pause
goto :eof
:errore
echo Qualcosa e' andato storto. Serve Python 3.11 o superiore installato e nel PATH.
pause
