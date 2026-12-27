@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Prepara Postazione - Archivio Documenti Pro

set "NO_PAUSE=0"
set "OFFLINE_WH="

:PARSE_ARGS
if "%~1"=="" goto :ARGS_DONE
if /I "%~1"=="--nopause" (
    set "NO_PAUSE=1"
    shift
    goto :PARSE_ARGS
)
if /I "%~1"=="--offline" (
    set "OFFLINE_WH=%~2"
    shift
    shift
    goto :PARSE_ARGS
)
shift
goto :PARSE_ARGS

:ARGS_DONE
echo ====================================================================
echo   PREPARA POSTAZIONE DI SVILUPPO - Archivio Documenti Pro
echo   Cartella attiva: %CD%
if not "%OFFLINE_WH%"=="" echo   Modalita' OFFLINE Wheelhouse: %OFFLINE_WH%
echo ====================================================================
echo.

REM 1. Avviso se la cartella codice si trova dentro un cloud sync
echo %CD% | findstr /I "OneDrive Dropbox Google" >nul
if not errorlevel 1 (
    echo [ATTENZIONE] La cartella codice sembra trovarsi dentro OneDrive/Dropbox/Google Drive!
    echo              Percorso consigliato identico su Casa e Ufficio: C:\Sviluppo\Archivio_Documenti
    echo.
)

REM 2. Verifica Git
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR
for /f "delims=" %%v in ('"%GIT_EXE%" --version') do echo [OK] %%v

REM 3. Verifica Python >= 3.12
where python >nul 2>&1
if errorlevel 1 (
    echo [ERRORE] Python non trovato nel PATH. Installa Python 3.14 spuntando Add python.exe to PATH.
    goto :END_ERR
)
for /f "delims=" %%v in ('python --version') do set "SYS_PY_VER=%%v"
echo [OK] %SYS_PY_VER%

python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
if errorlevel 1 (
    echo [ERRORE] Versione Python troppo vecchia: %SYS_PY_VER%. Richiesto Python 3.12+ - consigliato 3.14.
    goto :END_ERR
)

REM 4. Verifica o creazione .venv
call :ENSURE_VENV
if errorlevel 1 goto :END_ERR

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"
set "VENV_LIC=%CD%\.venv\Scripts\pip-licenses.exe"
set "VENV_AUDIT=%CD%\.venv\Scripts\pip-audit.exe"

REM 5. Installazione dipendenze app + dev (offline da Wheelhouse o online da lockfile)
if not "%OFFLINE_WH%"=="" goto :INSTALL_OFFLINE
call :INSTALL_ONLINE
if errorlevel 1 goto :END_ERR
goto :AFTER_INSTALL

:INSTALL_OFFLINE
call :DO_INSTALL_OFFLINE
if errorlevel 1 goto :END_ERR

:AFTER_INSTALL
echo [OK] Dipendenze installate correttamente in .venv.

REM 6. Confronto versioni ambiente
if exist "%CD%\dev\check_ambiente.py" "%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica

REM 7. Rigenerazione automatica Kit Collaudo sintetico (se assente su PC nuovo)
if not exist "C:\Collaudo_Archivio_Kit\sintetici" (
    if exist "%CD%\dev\genera_kit_collaudo.py" "%VENV_PY%" "%CD%\dev\genera_kit_collaudo.py"
)

REM 8. Test automatici locali
echo.
echo [INFO] Avvio test automatici locali ...
"%VENV_PY%" -m unittest discover -s tests -p "test_*.py" -v
if errorlevel 1 (
    echo [ERRORE] Uno o piu' test automatici sono falliti!
    goto :END_ERR
)
echo [OK] Tutti i test automatici superati.

REM 9. Ruff + Controllo JS + Verifica Moduli
if exist "%VENV_RUFF%" (
    echo.
    echo [INFO] Controllo qualita' codice - Ruff ...
    "%VENV_RUFF%" check .
)
if exist "%CD%\dev\check_frontend_js.py" "%VENV_PY%" "%CD%\dev\check_frontend_js.py"
if exist "%CD%\dev\verifica_moduli.py" "%VENV_PY%" "%CD%\dev\verifica_moduli.py"

REM 10. Verifica licenze commerciali (zero GPL/AGPL)
if exist "%VENV_LIC%" (
    echo.
    echo [INFO] Controllo licenze commerciali - pip-licenses ...
    "%VENV_LIC%" --summary
    "%VENV_PY%" -c "import subprocess, sys; out=subprocess.check_output([sys.argv[1], '--format=csv'], text=True); bad=[l for l in out.splitlines()[1:] if 'GPL' in l.upper() and 'LGPL' not in l.upper()]; print('[OK] Nessuna libreria GPL/AGPL rilevata.' if not bad else '[ATTENZIONE] Licenze GPL/AGPL trovate:\n' + '\n'.join(bad)); sys.exit(1 if bad else 0)" "%VENV_LIC%"
    if errorlevel 1 goto :END_ERR
)

echo.
echo [INFO] Stato Git corrente:
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current') do echo        Branch attivo: %%b
"%GIT_EXE%" log -n 1 --oneline

echo.
echo ====================================================================
echo   [OK] POSTAZIONE PRONTA AL 100%%!
echo   - App reale: avvia.bat - porta 8765
echo   - App di prova isolata: dev\avvia_dev.bat - porta 8766
echo ====================================================================
if "%NO_PAUSE%"=="0" pause
exit /b 0

:FIND_GIT_FALLBACK
if exist "C:\Program Files\Git\cmd\git.exe" (
    set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
) else (
    echo [ERRORE] Git non trovato.
    set "GIT_EXE="
)
exit /b 0

:ENSURE_VENV
if exist "%CD%\.venv\Scripts\python.exe" (
    for /f "delims=" %%v in ('"%CD%\.venv\Scripts\python.exe" --version 2^>nul') do set "VENV_PY_VER=%%v"
    if not "%VENV_PY_VER%"=="%SYS_PY_VER%" (
        echo [INFO] Cambio versione Python rilevato: ricreo .venv pulito...
        rmdir /s /q "%CD%\.venv"
    )
)
if not exist "%CD%\.venv\Scripts\python.exe" (
    echo [INFO] Creazione ambiente virtuale isolato .venv con %SYS_PY_VER% ...
    python -m venv "%CD%\.venv"
    if errorlevel 1 exit /b 1
) else (
    echo [OK] Ambiente virtuale .venv gia' allineato a %SYS_PY_VER%.
)
exit /b 0

:INSTALL_ONLINE
echo.
echo [INFO] Aggiornamento pip e installazione dipendenze applicative + dev ...
"%VENV_PY%" -m pip install --upgrade pip --quiet
if exist "%CD%\requirements.lock.txt" (
    "%VENV_PY%" -m pip install -r "%CD%\requirements.lock.txt" --quiet
    if errorlevel 1 "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
) else (
    "%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
)
if errorlevel 1 exit /b 1

if exist "%CD%\dev\requirements-dev.lock.txt" (
    "%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.lock.txt" --quiet
    if errorlevel 1 "%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet
) else (
    "%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet
)
if errorlevel 1 exit /b 1
exit /b 0

:DO_INSTALL_OFFLINE
echo.
echo [INFO] Installazione 100%% OFFLINE da Wheelhouse: %OFFLINE_WH% ...
set "APP_WH=%OFFLINE_WH%"
if exist "%OFFLINE_WH%\app_wheels" set "APP_WH=%OFFLINE_WH%\app_wheels"
set "DEV_WH=%OFFLINE_WH%"
if exist "%OFFLINE_WH%\dev_wheels" set "DEV_WH=%OFFLINE_WH%\dev_wheels"

"%VENV_PY%" -m pip install --no-index --find-links="%APP_WH%" -r "%CD%\requirements.lock.txt" --quiet
if errorlevel 1 exit /b 1

if exist "%CD%\dev\requirements-dev.lock.txt" (
    "%VENV_PY%" -m pip install --no-index --find-links="%DEV_WH%" -r "%CD%\dev\requirements-dev.lock.txt" --quiet
) else (
    "%VENV_PY%" -m pip install --no-index --find-links="%DEV_WH%" -r "%CD%\dev\requirements-dev.txt" --quiet
)
if errorlevel 1 exit /b 1
exit /b 0

:END_ERR
echo.
echo ====================================================================
echo   [ERRORE] Preparazione interrotta. Leggi il messaggio sopra.
echo ====================================================================
if "%NO_PAUSE%"=="0" pause
exit /b 1
