@echo off
REM Old School Arena installata: controlla se c'e' una versione nuova, poi apre il gioco.
REM Con --rete si gioca anche dall'iPad (collegamento "Old School Arena (iPhone e iPad)").
cd /d "%~dp0"
set "OSA_DATI=%~dp0dati"
title Old School Arena
python\python.exe -m app.aggiornamento
python\python.exe -m app.avvio %*
if errorlevel 1 pause
