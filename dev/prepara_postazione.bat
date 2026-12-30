@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Prepara Postazione - Archivio Documenti Pro

set "NO_PAUSE=0"
set "OFFLINE_WH="

:PARSE_ARGS
if "%~1"=="" goto :ARGS_DONE
if /I "%~1"=="--nopause" goto :ARG_NOPAUSE
if /I "%~1"=="--offline" goto :ARG_OFFLINE
shift
goto :PARSE_ARGS

:ARG_NOPAUSE
set "NO_PAUSE=1"
shift
goto :PARSE_ARGS

:ARG_OFFLINE
set "OFFLINE_WH=%~2"
shift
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
if not errorlevel 1 echo [ATTENZIONE] La cartella codice sembra dentro OneDrive/Dropbox/Google Drive! Percorso consigliato: C:\Sviluppo\Archivio_Documenti

REM 2. Verifica Git
set "GIT_EXE=git"
where git >nul 2>&1
if errorlevel 1 call :FIND_GIT_FALLBACK
if "%GIT_EXE%"=="" goto :END_ERR
for /f "delims=" %%v in ('"%GIT_EXE%" --version') do echo [OK] %%v

REM 3. Verifica Python >= 3.12 (evita stub Microsoft Store WindowsApps, fallback py -3)
set "SYS_PY="
set "SYS_PY_VER="
call :FIND_PYTHON
if errorlevel 1 goto :END_ERR
echo [OK] %SYS_PY_VER% [%SYS_PY%]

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

REM 6. Confronto versioni ambiente e governance globale (bloccante su exit 15 o errore)
if not exist "%CD%\dev\check_ambiente.py" goto :MISSING_CHECK_AMBIENTE
set "ENV_RC=0"
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --verifica
set "ENV_RC=%ERRORLEVEL%"
if "%ENV_RC%"=="0" goto :CHECK_SECRETS
if "%ENV_RC%"=="10" goto :WARN_ENV_SOFTWARE
echo [BLOCCO] check_ambiente.py --verifica ha restituito codice %ENV_RC%!
goto :END_ERR

:MISSING_CHECK_AMBIENTE
echo [ERRORE] Script obbligatorio dev\check_ambiente.py mancante!
goto :END_ERR

:WARN_ENV_SOFTWARE
echo [AVVISO] Alcuni programmi Windows risultano indietro ^(exit 10^). Verifica appena possibile.

:CHECK_SECRETS
echo.
echo [INFO] Controllo anti-segreti nella cartella codice ...
"%VENV_PY%" "%CD%\dev\check_ambiente.py" --controllo-segreti
if errorlevel 1 goto :END_ERR

REM 7. Rigenerazione automatica Kit Collaudo sintetico (se assente su PC nuovo)
if exist "C:\Collaudo_Archivio_Kit\sintetici" goto :AFTER_KIT
if exist "%CD%\dev\genera_kit_collaudo.py" "%VENV_PY%" "%CD%\dev\genera_kit_collaudo.py"
if errorlevel 1 echo [AVVISO] Rigenerazione kit sintetico non riuscita.

:AFTER_KIT
REM 8. Test automatici locali con pytest (include i test di governance)
echo.
echo [INFO] Avvio test automatici locali ^(pytest^) ...
"%VENV_PY%" -m pytest -q
if errorlevel 1 goto :FAIL_TESTS
echo [OK] Tutti i test automatici superati.

REM 9. Ruff + Controllo JS + Verifica Moduli (+ pip-audit online)
if not exist "%VENV_RUFF%" goto :MISSING_RUFF
echo.
echo [INFO] Controllo qualita' codice - Ruff ...
"%VENV_RUFF%" check .
if errorlevel 1 goto :FAIL_RUFF

if not exist "%CD%\dev\check_frontend_js.py" goto :SKIP_JS_CHECK
echo.
echo [INFO] Controllo sintassi Frontend JS ...
"%VENV_PY%" "%CD%\dev\check_frontend_js.py"
if errorlevel 1 goto :FAIL_JS

:SKIP_JS_CHECK
if not exist "%CD%\dev\verifica_moduli.py" goto :SKIP_MODULI
if not "%OFFLINE_WH%"=="" goto :RUN_MODULI_OFFLINE
if not exist "%VENV_AUDIT%" goto :MISSING_AUDIT
echo.
echo [INFO] Verifica moduli e audit dipendenze online ^(pip-audit^) ...
"%VENV_PY%" "%CD%\dev\verifica_moduli.py" --with-audit
if errorlevel 1 goto :FAIL_MODULI
goto :SKIP_MODULI

:RUN_MODULI_OFFLINE
echo.
echo [INFO] Verifica moduli offline ^(pip-audit saltato in modalita' offline^) ...
"%VENV_PY%" "%CD%\dev\verifica_moduli.py"
if errorlevel 1 goto :FAIL_MODULI

:SKIP_MODULI
REM 10. Verifica licenze commerciali token-level (zero GPL/AGPL, anche doppia licenza)
if not exist "%VENV_LIC%" goto :MISSING_LIC
echo.
echo [INFO] Controllo licenze commerciali - pip-licenses ...
"%VENV_LIC%" --summary
"%VENV_PY%" -c "import csv, io, re, subprocess, sys; out = subprocess.check_output([sys.argv[1], '--format=csv'], text=True); bad = [r.get('Name','') + ': ' + r.get('License','') for r in csv.DictReader(io.StringIO(out)) if any(re.search(r'\bA?GPL(?:\b|[-_v0-9])', t.strip(), re.I) for t in re.split(r'[;,/()]|\b(?:OR|AND)\b', r.get('License',''), flags=re.I))]; print('[OK] Nessuna libreria GPL/AGPL rilevata.' if not bad else '[ERRORE] Licenze GPL/AGPL trovate:\n' + '\n'.join(bad)); sys.exit(1 if bad else 0)" "%VENV_LIC%"
if errorlevel 1 goto :END_ERR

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

:FAIL_TESTS
echo [ERRORE] Uno o piu' test automatici pytest sono falliti!
goto :END_ERR

:MISSING_RUFF
echo [ERRORE] Ruff non trovato in .venv!
goto :END_ERR

:FAIL_RUFF
echo [ERRORE] Ruff ha segnalato errori!
goto :END_ERR

:FAIL_JS
echo [ERRORE] Controllo sintassi JS fallito!
goto :END_ERR

:MISSING_AUDIT
echo [ERRORE] pip-audit non trovato in .venv!
goto :END_ERR

:FAIL_MODULI
echo [ERRORE] Verifica moduli o audit dipendenze fallito!
goto :END_ERR

:MISSING_LIC
echo [ERRORE] pip-licenses non trovato in .venv!
goto :END_ERR

:FIND_GIT_FALLBACK
if exist "C:\Program Files\Git\cmd\git.exe" set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
if exist "C:\Program Files\Git\cmd\git.exe" exit /b 0
echo [ERRORE] Git non trovato.
set "GIT_EXE="
exit /b 1

:FIND_PYTHON
for /f "delims=" %%p in ('where python 2^>nul') do call :TRY_PY_CAND "%%p"
if defined SYS_PY exit /b 0
where py >nul 2>&1
if errorlevel 1 goto :NO_PYTHON
set "PY_FROM_LAUNCHER="
for /f "delims=" %%p in ('py -3 -c "import sys; print(sys.executable)" 2^>nul') do set "PY_FROM_LAUNCHER=%%p"
if defined PY_FROM_LAUNCHER call :TRY_PY_CAND "%PY_FROM_LAUNCHER%"
if defined SYS_PY exit /b 0
:NO_PYTHON
echo [ERRORE] Python 3.12+ non trovato ^(stub WindowsApps ignorato^). Installa Python 3.14 nel PATH.
exit /b 1

:TRY_PY_CAND
if defined SYS_PY exit /b 0
set "CAND=%~1"
if "%CAND%"=="" exit /b 0
echo "%CAND%" | findstr /I "WindowsApps" >nul
if not errorlevel 1 exit /b 0
if not exist "%CAND%" exit /b 0
"%CAND%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)" >nul 2>&1
if errorlevel 1 exit /b 0
set "SYS_PY=%CAND%"
for /f "delims=" %%v in ('"%CAND%" --version 2^>nul') do set "SYS_PY_VER=%%v"
exit /b 0

:ENSURE_VENV
if not exist "%CD%\.venv\Scripts\python.exe" goto :CREATE_VENV
set "VENV_PY_VER="
for /f "delims=" %%v in ('"%CD%\.venv\Scripts\python.exe" --version 2^>nul') do set "VENV_PY_VER=%%v"
if "%VENV_PY_VER%"=="" goto :VENV_BROKEN
if "%VENV_PY_VER%"=="%SYS_PY_VER%" goto :VENV_OK
echo [INFO] Cambio versione Python rilevato ^(%VENV_PY_VER% -^> %SYS_PY_VER%^): ricreo .venv pulito...
rmdir /s /q "%CD%\.venv"
if exist "%CD%\.venv" goto :VENV_RM_FAIL
goto :CREATE_VENV

:VENV_BROKEN
echo [ERRORE] Impossibile leggere la versione di .venv\Scripts\python.exe. Non elimino .venv automaticamente.
exit /b 1

:VENV_RM_FAIL
echo [ERRORE] Impossibile rimuovere la vecchia cartella .venv. Chiudi eventuali processi Python.
exit /b 1

:CREATE_VENV
echo [INFO] Creazione ambiente virtuale isolato .venv con %SYS_PY_VER% ...
"%SYS_PY%" -m venv "%CD%\.venv"
if errorlevel 1 exit /b 1
exit /b 0

:VENV_OK
echo [OK] Ambiente virtuale .venv gia' allineato a %SYS_PY_VER%.
exit /b 0

:INSTALL_ONLINE
echo.
echo [INFO] Installazione dipendenze applicative + dev ...
if not exist "%CD%\requirements.lock.txt" goto :APP_NO_LOCK
"%VENV_PY%" -m pip install -r "%CD%\requirements.lock.txt" --quiet
if errorlevel 1 goto :APP_LOCK_FAIL
goto :INSTALL_DEV_ONLINE

:APP_NO_LOCK
echo [AVVISO] requirements.lock.txt assente - installo da requirements.txt.
"%VENV_PY%" -m pip install -r "%CD%\requirements.txt" --quiet
if errorlevel 1 exit /b 1

:INSTALL_DEV_ONLINE
if not exist "%CD%\dev\requirements-dev.lock.txt" goto :DEV_NO_LOCK
"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.lock.txt" --quiet
if errorlevel 1 goto :DEV_LOCK_FAIL
exit /b 0

:DEV_NO_LOCK
echo [AVVISO] dev\requirements-dev.lock.txt assente - aggiorno pip e installo da dev\requirements-dev.txt.
"%VENV_PY%" -m pip install --upgrade pip --quiet
"%VENV_PY%" -m pip install -r "%CD%\dev\requirements-dev.txt" --quiet
if errorlevel 1 exit /b 1
exit /b 0

:APP_LOCK_FAIL
echo [ERRORE] Installazione da requirements.lock.txt fallita! Fallback automatico disattivato.
exit /b 1

:DEV_LOCK_FAIL
echo [ERRORE] Installazione da dev\requirements-dev.lock.txt fallita! Fallback automatico disattivato.
exit /b 1

:DO_INSTALL_OFFLINE
echo.
echo [INFO] Installazione 100%% OFFLINE da Wheelhouse: %OFFLINE_WH% ...
set "APP_WH=%OFFLINE_WH%"
if exist "%OFFLINE_WH%\app_wheels" set "APP_WH=%OFFLINE_WH%\app_wheels"
set "DEV_WH=%OFFLINE_WH%"
if exist "%OFFLINE_WH%\dev_wheels" set "DEV_WH=%OFFLINE_WH%\dev_wheels"
if not exist "%CD%\requirements.lock.txt" goto :OFFLINE_NO_APP_LOCK
"%VENV_PY%" -m pip install --no-index --find-links="%APP_WH%" -r "%CD%\requirements.lock.txt" --quiet
if errorlevel 1 exit /b 1
if not exist "%CD%\dev\requirements-dev.lock.txt" goto :OFFLINE_NO_DEV_LOCK
"%VENV_PY%" -m pip install --no-index --find-links="%DEV_WH%" -r "%CD%\dev\requirements-dev.lock.txt" --quiet
if errorlevel 1 exit /b 1
exit /b 0

:OFFLINE_NO_APP_LOCK
echo [ERRORE] requirements.lock.txt obbligatorio in modalita' offline!
exit /b 1

:OFFLINE_NO_DEV_LOCK
echo [ERRORE] dev\requirements-dev.lock.txt obbligatorio in modalita' offline!
exit /b 1

:END_ERR
echo.
echo ====================================================================
echo   [ERRORE] Preparazione interrotta. Leggi il messaggio sopra.
echo ====================================================================
if "%NO_PAUSE%"=="0" pause
exit /b 1
