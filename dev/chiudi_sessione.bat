@echo off
setlocal EnableExtensions
cd /d "%~dp0.."
title Chiudi Sessione - Archivio Documenti Pro

echo ====================================================================
echo   CHIUDI SESSIONE (CONTROLLO PRIMA DI CAMBIARE PC)
echo   Cartella attiva: %CD%
echo ====================================================================
echo.

set "GIT_EXE=git"
where git >nul 2>&1
if %errorlevel% neq 0 (
    if exist "C:\Program Files\Git\cmd\git.exe" (
        set "GIT_EXE=C:\Program Files\Git\cmd\git.exe"
    ) else (
        echo [ERRORE] Git non trovato.
        goto :END_ERR
    )
)

set "VENV_PY=%CD%\.venv\Scripts\python.exe"
set "VENV_RUFF=%CD%\.venv\Scripts\ruff.exe"

if exist "%VENV_PY%" (
    echo [INFO] Esecuzione test automatici prima di chiudere ...
    "%VENV_PY%" -m unittest discover -s tests -p "test_*.py"
    if %errorlevel% neq 0 (
        echo [ATTENZIONE] Alcuni test sono falliti! Sistema prima di fare push.
    ) else (
        echo [OK] Test automatici verdi.
    )
)

if exist "%VENV_RUFF%" (
    echo.
    echo [INFO] Controllo Ruff ...
    "%VENV_RUFF%" check backend tests
    if %errorlevel% equ 0 echo [OK] Ruff pulito.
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
echo      Impostazioni ^& Sync -^> Esporta verso Sync (e attendi OneDrive/Dropbox).
echo   2. Se sopra compaiono file modificati o commit non caricati:
echo      chiedi ad Antigravity di fare commit e push (git push origin HEAD --tags).
echo   3. Sull'altro PC lancia: dev\inizia_sessione.bat
echo ====================================================================
if /I not "%~1"=="--nopause" pause
exit /b 0

:END_ERR
if /I not "%~1"=="--nopause" pause
exit /b 1
