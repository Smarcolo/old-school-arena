@echo off
REM Pubblica i mazzi del negozio per il PC di casa (operazione pianificata mensile: tools\pubblica_mazzi.py registra).
REM Scrive cosa ha fatto in data\pubblica_mazzi.log.
cd /d "%~dp0.."
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
".venv\Scripts\python.exe" tools\pubblica_mazzi.py >> "data\pubblica_mazzi.log" 2>&1
exit /b %errorlevel%
