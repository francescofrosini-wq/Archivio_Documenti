@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Chiudi Sessione - Archivio Documenti Pro

echo ====================================================================
echo   CHIUDI SESSIONE ^(CONTROLLO PRIMA DI CAMBIARE PC^)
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

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"
set "VENV_AUDIT=%CD%\.venv\Scripts\pip-audit.exe"
set "TESTS_OK=0"

if exist "%VENV_PY%" (
    echo [INFO] Esecuzione test automatici prima di chiudere ...
    "%VENV_PY%" -m unittest discover -s tests -p "test_*.py"
    if errorlevel 1 (
        echo [ATTENZIONE] Alcuni test sono falliti! Sistema prima di fare push.
    ) else (
        echo [OK] Test automatici verdi.
        set "TESTS_OK=1"
    )
)

if exist "%VENV_RUFF%" (
    echo.
    echo [INFO] Controllo Ruff ...
    "%VENV_RUFF%" check backend tests
    if not errorlevel 1 echo [OK] Ruff pulito.
)

if exist "%VENV_AUDIT%" (
    echo.
    echo [INFO] Controllo vulnerabilita' librerie - pip-audit ...
    "%VENV_AUDIT%" -r "%CD%\requirements.lock.txt" --progress-spinner off
    if errorlevel 1 (
        echo [AVVISO] pip-audit ha segnalato vulnerabilita' o rete non disponibile - controlla sopra.
    ) else (
        echo [OK] pip-audit: nessuna vulnerabilita' nota rilevata.
    )
)

REM Controllo anti-fuga segreti / file sensibili prima del push su GitHub
if exist "%CD%\dev\check_ambiente.py" (
    echo.
    echo [INFO] Controllo anti-segreti nella cartella codice ...
    "%VENV_PY%" "%CD%\dev\check_ambiente.py" --controllo-segreti
)

REM Aggiornamento automatico registro tempi, risorse Gemini, crescita e costi (Casa <-> Ufficio)
if exist "%CD%\dev\report_tempi_risorse.py" "%VENV_PY%" "%CD%\dev\report_tempi_risorse.py"

REM Verifica automatica moduli, dipendenze AST, compatibilita e CVE per modulo
if exist "%CD%\dev\verifica_moduli.py" "%VENV_PY%" "%CD%\dev\verifica_moduli.py" --with-audit

REM Salva fotografia versioni ambiente e lockfile aggiornato solo se i test sono verdi
if "%TESTS_OK%"=="1" (
    if exist "%CD%\dev\check_ambiente.py" (
        echo.
        echo [INFO] Aggiornamento fotografia versioni per l'altro PC ...
        "%VENV_PY%" "%CD%\dev\check_ambiente.py" --snapshot --aggiorna-lock
    )
)

echo.
echo [INFO] Stato Git locale:
for /f "delims=" %%b in ('"%GIT_EXE%" branch --show-current') do echo        Branch attivo: %%b
"%GIT_EXE%" status -s

echo.
echo [INFO] Commit locali ancora da caricare su GitHub:
"%GIT_EXE%" log @{u}..HEAD --oneline 2>nul

echo.
echo ====================================================================
echo   CHECKLIST PRIMA DI SPEGNERE / CAMBIARE PC:
echo   1. Se hai lavorato sui dati aziendali reali nell'app:
echo      Impostazioni ^& Sync -^> Esporta verso Sync ^(attendi Dropbox Business^).
echo   2. Se sopra compaiono file modificati o commit non caricati:
echo      chiedi ad Antigravity di fare commit e push su GitHub.
echo   3. Sull'altro PC lancia: dev\inizia_sessione.bat
echo      ^(rileva automaticamente eventuali software/librerie aggiornati qui!^)
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 0

:END_ERR
if /I not "%~1"=="--nopause" pause
exit /b 1
