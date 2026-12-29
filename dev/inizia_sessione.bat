@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Inizia Sessione - Archivio Documenti Pro

echo ====================================================================
echo   INIZIA SESSIONE ^(ALLINEAMENTO CASA ^<--^> UFFICIO^)
echo   Cartella attiva: %CD%
echo ====================================================================
echo.

set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Git\cmd\git.exe" (
        set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
    ) else (
        echo [ERRORE] Git non trovato.
        goto :END_ERR
    )
)

for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current') do set "CUR_BRANCH=%%b"
echo [INFO] Branch attivo: %CUR_BRANCH%

echo [INFO] Aggiornamento riferimenti e tag da GitHub ^(git fetch --all --tags^) ...
"%GIT_EXE%" fetch --all --tags
if errorlevel 1 (
    echo [ERRORE] Impossibile contattare GitHub. Controlla la rete o il login Git.
    goto :END_ERR
)

REM Verifica se ci sono modifiche locali non salvate prima di fare pull
set "DIRTY="
for /f "delims=" %%s in ('"%GIT_EXE%" status --porcelain') do set "DIRTY=1"
if defined DIRTY (
    echo.
    echo [ATTENZIONE] Ci sono modifiche locali non salvate su questo PC!
    "%GIT_EXE%" status -s
    echo.
    echo Non eseguo git pull automatico per non rischiare conflitti.
    echo Chiedi ad Antigravity: "Controlla git status e allineami senza perdere modifiche".
    goto :AFTER_PULL
)

echo [INFO] Scaricamento ultimi aggiornamenti su %CUR_BRANCH% ...
"%GIT_EXE%" pull --ff-only origin %CUR_BRANCH%
if errorlevel 1 (
    echo [ATTENZIONE] git pull --ff-only non riuscito - forse i branch divergono.
    echo              Chiedi ad Antigravity di verificare git status e allineare il branch.
    goto :END_ERR
)

:AFTER_PULL
if not exist "%CD%\.venv\Scripts\python.exe" (
    echo.
    echo [ATTENZIONE] Ambiente .venv non trovato! Lancia prima: dev\prepara_postazione.bat
    goto :END_ERR
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"

REM 1. Confronto automatico versioni software con l'ultima sessione chiusa sull'altro PC
if exist "%CD%\dev\check_ambiente.py" (
    "%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica --interattivo
    if errorlevel 20 (
        echo.
        echo [AZIONE RICHIESTA] Python e' stato appena aggiornato!
        echo                    Chiudi questa finestra, riaprila e lancia:
        echo                    dev\prepara_postazione.bat
        goto :END_OK_PAUSE
    )
)

REM 2. Allineamento automatico delle librerie Python in .venv (Livello A)
echo.
echo [INFO] Allineamento automatico librerie in .venv ...
if exist "%CD%\requirements.lock.txt" (
    "%VENV_PY%" -m pip install -r "%CD%\requirements.lock.txt" --quiet
    if errorlevel 1 (
        echo [AVVISO] Lockfile non compatibile col Python di questo PC - uso fallback requirements.txt ...
        "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
    )
) else (
    "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
)
"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet

echo [INFO] Test rapidi di integrita' ...
"%VENV_PY%" -m unittest discover -s tests -p "test_*.py"
if errorlevel 1 (
    echo [ERRORE] Test falliti dopo l'allineamento!
    goto :END_ERR
)

echo.
echo ====================================================================
echo   [OK] PC ALLINEATO E PRONTO PER LAVORARE!
echo   Ultima modifica:
"%GIT_EXE%" log -n 1 --oneline
echo.
echo   Apri una chat nuova in Antigravity su questa cartella e scrivi solo:
echo   ripartiamo
echo   ^(legge in automatico GEMINI.md e STATO_CORRENTE.md^)
if exist "%CD%\STATO_CORRENTE.md" (
    echo   [OK] Lavagna STATO_CORRENTE.md pronta per la ripresa automatica.
) else (
    echo   [AVVISO] STATO_CORRENTE.md non trovato.
)
echo ====================================================================

:END_OK_PAUSE
if /I not "%~1"=="--nopause" pause
exit /b 0

:END_ERR
if /I not "%~1"=="--nopause" pause
exit /b 1
