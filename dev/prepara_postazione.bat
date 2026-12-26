@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Prepara Postazione - Archivio Documenti Pro

echo ====================================================================
echo   PREPARA POSTAZIONE DI SVILUPPO - Archivio Documenti Pro
echo   Cartella attiva: %CD%
echo ====================================================================
echo.

REM 1. Avviso se la cartella codice si trova dentro un cloud sync (OneDrive/Dropbox/Drive)
echo %CD% | findstr /I "OneDrive Dropbox Google" >nul
if not errorlevel 1 (
    echo [ATTENZIONE] La cartella codice sembra trovarsi dentro OneDrive/Dropbox/Google Drive!
    echo              Git e i servizi cloud possono entrare in conflitto su .git.
    echo              Percorso consigliato identico su Casa e Ufficio:
    echo              C:\Sviluppo\Archivio_Documenti
    echo.
)

REM 2. Verifica Git (nel PATH o percorso standard Windows)
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 (
    if exist "C:\Program Files\Git\cmd\git.exe" (
        set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
        echo [INFO] Git trovato in C:\Program Files\Git\cmd\git.exe
    ) else (
        echo [ERRORE] Git non trovato. Installalo da https://git-scm.com/download/win
        goto :END_ERR
    )
)
for /f "delims=" %%v in ('"%GIT_EXE%" --version') do echo [OK] %%v

REM 3. Verifica Python e versione minima (>= 3.12, consigliato 3.14)
where python >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato nel PATH.
    echo          Installa Python 3.14 da https://www.python.org/downloads/windows/
    echo          spuntando "Add python.exe to PATH".
    goto :END_ERR
)
for /f "delims=" %%v in ('python --version') do set "SYS_PY_VER=%%v"
echo [OK] %SYS_PY_VER%

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
    echo [ERRORE] Versione Python troppo vecchia: %SYS_PY_VER%.
    echo          Richiesto Python 3.12+ - consigliato 3.14 per allineamento Casa/Ufficio.
    echo          Puoi aggiornare con: winget install --id Python.Python.3.14 -e
    goto :END_ERR
)

REM 4. Verifica se .venv esiste ma con una versione Python diversa da quella di sistema
if exist "%CD%\.venv\Scripts\python.exe" (
    for /f "delims=" %%v in ('"%CD%\.venv\Scripts\python.exe" --version 2^>nul') do set "VENV_PY_VER=%%v"
    if not "%VENV_PY_VER%"=="%SYS_PY_VER%" (
        echo [INFO] Rilevato cambio versione Python ^(%VENV_PY_VER% -^> %SYS_PY_VER%^): ricreo .venv pulito...
        rmdir /s /q "%CD%\.venv"
    )
)

if not exist "%CD%\.venv\Scripts\python.exe" (
    echo.
    echo [INFO] Creazione ambiente virtuale isolato .venv con %SYS_PY_VER% ...
    python -m venv "%CD%\.venv"
    if errorlevel 1 (
        echo [ERRORE] Impossibile creare .venv.
        goto :END_ERR
    )
) else (
    echo [OK] Ambiente virtuale .venv gia' allineato a %SYS_PY_VER%.
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"
set "VENV_LIC=%CD%\.venv\Scripts\pip-licenses.exe"
set "VENV_AUDIT=%CD%\.venv\Scripts\pip-audit.exe"

REM 5. Aggiorna pip e installa dipendenze app (da lockfile esatto, con fallback sicuro) + strumenti dev
echo.
echo [INFO] Aggiornamento pip e installazione dipendenze applicative + dev ...
"%VENV_PY%" -m pip install --upgrade pip --quiet
if exist "%CD%\requirements.lock.txt" (
    echo [INFO] Installazione versioni esatte da requirements.lock.txt ...
    "%VENV_PY%" -m pip install -r "%CD%\requirements.lock.txt" --quiet
    if errorlevel 1 (
        echo [AVVISO] requirements.lock.txt non compatibile con %SYS_PY_VER% - uso fallback requirements.txt ...
        "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
        if errorlevel 1 (
            echo [ERRORE] Installazione di requirements.txt fallita.
            goto :END_ERR
        )
    )
) else (
    "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
    if errorlevel 1 (
        echo [ERRORE] Installazione di requirements.txt fallita.
        goto :END_ERR
    )
)

"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet
if errorlevel 1 (
    echo [ERRORE] Installazione di dev\requirements-dev.txt fallita.
    goto :END_ERR
)
echo [OK] Dipendenze installate correttamente in .venv.

REM 6. Confronto versioni ambiente con ultima sessione chiusa (non bloccante)
if exist "%CD%\dev\check_ambiente.py" (
    "%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica
)

REM 7. Esecuzione test automatici locali (gratis, zero chiamate API)
echo.
echo [INFO] Avvio test automatici locali ...
"%VENV_PY%" -m unittest discover -s tests -p "test_*.py" -v
if errorlevel 1 (
    echo [ERRORE] Uno o piu' test automatici sono falliti!
    goto :END_ERR
)
echo [OK] Tutti i test automatici superati.

REM 8. Controllo qualita' codice con Ruff
echo.
echo [INFO] Controllo qualita' codice - Ruff ...
"%VENV_RUFF%" check backend tests
if errorlevel 1 (
    echo [ATTENZIONE] Ruff ha segnalato alcuni avvisi di stile/qualita' - vedi sopra.
) else (
    echo [OK] Ruff: nessun problema rilevato.
)

REM 9. Verifica licenze commerciali sulle librerie applicative (zero GPL/AGPL)
echo.
echo [INFO] Controllo licenze commerciali - pip-licenses ...
"%VENV_LIC%" --summary
"%VENV_PY%" -c "import subprocess, sys; out=subprocess.check_output([sys.argv[1], '--format=csv'], text=True); bad=[l for l in out.splitlines()[1:] if 'GPL' in l.upper() and 'LGPL' not in l.upper()]; print('[OK] Nessuna libreria GPL/AGPL rilevata.' if not bad else '[ATTENZIONE] Licenze GPL/AGPL trovate:\n' + '\n'.join(bad)); sys.exit(1 if bad else 0)" "%VENV_LIC%"
if errorlevel 1 (
    echo [ERRORE] Rilevata libreria con licenza GPL/AGPL incompatibile con uso commerciale!
    goto :END_ERR
)

REM 10. Controllo vulnerabilita' sicurezza librerie (pip-audit, richiede rete)
if exist "%VENV_AUDIT%" (
    echo.
    echo [INFO] Controllo vulnerabilita' note librerie - pip-audit ...
    "%VENV_AUDIT%" -r "%CD%\requirements.lock.txt" --progress-spinner off
    if errorlevel 1 (
        echo [AVVISO] pip-audit ha rilevato vulnerabilita' o rete non disponibile - controlla sopra.
    ) else (
        echo [OK] pip-audit: nessuna vulnerabilita' nota nelle librerie applicative.
    )
)

REM 11. Riepilogo Git corrente
echo.
echo [INFO] Stato Git corrente:
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current') do echo        Branch attivo: %%b
"%GIT_EXE%" log -n 1 --oneline

echo.
echo ====================================================================
echo   [OK] POSTAZIONE PRONTA AL 100%%!
echo   - Apri questa cartella in Antigravity: %CD%
echo   - App reale: avvia.bat ^(porta 8765^)
echo   - App di prova isolata: dev\avvia_dev.bat ^(porta 8766^)
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 0

:END_ERR
echo.
echo ====================================================================
echo   [ERRORE] Preparazione interrotta. Leggi il messaggio sopra.
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 1
