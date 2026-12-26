<#
.SYNOPSIS
    Genera UN UNICO FILE di installazione/aggiornamento Windows per Archivio Documenti Pro.
.DESCRIPTION
    Legge automaticamente la versione da backend/version.py, impacchetta solo i file applicativi
    (backend, frontend, avvia.bat, requirements.txt, docs/guida_ufficio.md, CHANGELOG.md)
    e crea un unico file auto-estraente in dist\Installa_ArchivioDocumentiPro_vX.Y.Z.cmd.
    L'installer aggiorna il programma in %LOCALAPPDATA%\ArchivioDocumentiPro_App senza mai
    toccare i dati aziendali (%LOCALAPPDATA%\ArchivioDocumentiPro) ne' la cartella Sync.
#>

param(
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
Add-Type -AssemblyName System.IO.Compression.FileSystem

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$VersionFile = Join-Path $ProjectRoot "backend\version.py"
if (-not (Test-Path $VersionFile)) {
    throw "File versione non trovato: $VersionFile"
}

$VersionContent = Get-Content -Path $VersionFile -Raw -Encoding UTF8
$Match = [regex]::Match($VersionContent, 'APP_VERSION\s*=\s*["'']([^"'']+)["'']')
if (-not $Match.Success) {
    throw "Impossibile leggere APP_VERSION da $VersionFile"
}
$AppVersion = $Match.Groups[1].Value

if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $ProjectRoot "dist"
}
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

$StageDir = Join-Path ([System.IO.Path]::GetTempPath()) ("archivio_pkg_stage_" + [guid]::NewGuid().ToString("N"))
$ZipPath = Join-Path ([System.IO.Path]::GetTempPath()) ("archivio_pkg_" + [guid]::NewGuid().ToString("N") + ".zip")

try {
    New-Item -ItemType Directory -Path $StageDir -Force | Out-Null

    # Copia pulita dei soli file applicativi (esclusi __pycache__, .pyc, dati, test, git)
    foreach ($Folder in @("backend", "frontend")) {
        $SrcDir = Join-Path $ProjectRoot $Folder
        $DstDir = Join-Path $StageDir $Folder
        Copy-Item -Path $SrcDir -Destination $DstDir -Recurse -Force
        Get-ChildItem -Path $DstDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path $DstDir -Recurse -File -Filter "*.pyc" | Remove-Item -Force -ErrorAction SilentlyContinue
    }

    foreach ($RelFile in @("avvia.bat", "requirements.txt", "CHANGELOG.md")) {
        $SrcF = Join-Path $ProjectRoot $RelFile
        if (Test-Path $SrcF) {
            Copy-Item -Path $SrcF -Destination (Join-Path $StageDir $RelFile) -Force
        }
    }

    $GuideSrc = Join-Path $ProjectRoot "docs\guida_ufficio.md"
    if (Test-Path $GuideSrc) {
        New-Item -ItemType Directory -Path (Join-Path $StageDir "docs") -Force | Out-Null
        Copy-Item -Path $GuideSrc -Destination (Join-Path $StageDir "docs\guida_ufficio.md") -Force
    }

    if (Test-Path $ZipPath) { Remove-Item -Path $ZipPath -Force }
    [System.IO.Compression.ZipFile]::CreateFromDirectory($StageDir, $ZipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)
    $ZipBytes = [System.IO.File]::ReadAllBytes($ZipPath)
    $Base64Payload = [System.Convert]::ToBase64String($ZipBytes, [System.Base64FormattingOptions]::InsertLineBreaks)

    $OutInstaller = Join-Path $OutputDir ("Installa_ArchivioDocumentiPro_v{0}.cmd" -f $AppVersion)

    $HeaderScript = @"
@echo off
setlocal
title Installazione Archivio Documenti Pro v$AppVersion
echo ====================================================================
echo   Archivio Documenti Pro v$AppVersion - Installer / Aggiornamento Unico
echo ====================================================================
echo.
echo Questo installer installa o aggiorna il programma in:
echo   %LOCALAPPDATA%\ArchivioDocumentiPro_App
echo.
echo I tuoi dati aziendali (Database, PDF, Backup, API Key e cartella Sync)
echo NON vengono MAI toccati o cancellati.
echo.

where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERRORE] Python non trovato su questo PC.
    echo Installa Python 3.12+ (consigliato 3.14) da https://www.python.org/downloads/
    echo ricordando di spuntare "Add python.exe to PATH", poi rilancia questo file.
    pause
    exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "`$ErrorActionPreference='Stop'; `$ProgressPreference='SilentlyContinue'; Add-Type -AssemblyName System.IO.Compression.FileSystem; `$self='%~f0'; `$installDir=Join-Path `$env:LOCALAPPDATA 'ArchivioDocumentiPro_App'; `$lines=Get-Content -Path `$self; `$idx=[Array]::IndexOf(`$lines, '::PAYLOAD_BEGIN::'); if(`$idx -lt 0){ throw 'Payload non trovato nell installer.' }; `$b64=(`$lines[(`$idx+1)..(`$lines.Length-1)] -join ''); `$tmpZip=Join-Path `$env:TEMP ('archivio_install_' + [guid]::NewGuid().ToString('N') + '.zip'); `$tmpOut=Join-Path `$env:TEMP ('archivio_ext_' + [guid]::NewGuid().ToString('N')); [System.IO.File]::WriteAllBytes(`$tmpZip, [System.Convert]::FromBase64String(`$b64)); [System.IO.Compression.ZipFile]::ExtractToDirectory(`$tmpZip, `$tmpOut); New-Item -ItemType Directory -Path `$installDir -Force | Out-Null; foreach(`$d in @('backend','frontend')){ `$p=Join-Path `$installDir `$d; if(Test-Path `$p){ Remove-Item -Path `$p -Recurse -Force } }; Copy-Item -Path (Join-Path `$tmpOut '*') -Destination `$installDir -Recurse -Force; Remove-Item -Path `$tmpZip -Force; Remove-Item -Path `$tmpOut -Recurse -Force; Write-Host '[OK] File applicativi estratti in' `$installDir"
if %errorlevel% neq 0 (
    echo [ERRORE] Estrazione pacchetto fallita.
    pause
    exit /b 1
)

set "APP_DIR=%LOCALAPPDATA%\ArchivioDocumentiPro_App"
if not exist "%APP_DIR%\.venv\Scripts\python.exe" (
    echo [INFO] Creazione ambiente Python dedicato (.venv)...
    python -m venv "%APP_DIR%\.venv"
)

echo [INFO] Installazione / aggiornamento dipendenze...
"%APP_DIR%\.venv\Scripts\python.exe" -m pip install --upgrade pip >nul 2>&1
"%APP_DIR%\.venv\Scripts\python.exe" -m pip install -r "%APP_DIR%\requirements.txt"
if %errorlevel% neq 0 (
    echo [ERRORE] Installazione dipendenze fallita. Controlla la connessione Internet.
    pause
    exit /b 1
)

echo [INFO] Creazione collegamento sul Desktop...
powershell -NoProfile -ExecutionPolicy Bypass -Command "`$ws=New-Object -ComObject WScript.Shell; `$lnk=`$ws.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) 'Archivio Documenti Pro.lnk')); `$lnk.TargetPath=(Join-Path `$env:LOCALAPPDATA 'ArchivioDocumentiPro_App\avvia.bat'); `$lnk.WorkingDirectory=(Join-Path `$env:LOCALAPPDATA 'ArchivioDocumentiPro_App'); `$lnk.Description='Archivio Documenti Pro v$AppVersion'; `$lnk.Save()"

echo.
echo [OK] Installazione / aggiornamento alla v$AppVersion completato!
echo Trovi il collegamento "Archivio Documenti Pro" sul Desktop.
echo.
set /p START_NOW=Vuoi avviare Archivio Documenti Pro adesso? (S/N): 
if /I "%START_NOW%"=="S" (
    start "" "%APP_DIR%\avvia.bat"
)
exit /b 0
::PAYLOAD_BEGIN::
"@

    $FullContent = $HeaderScript + "`r`n" + $Base64Payload + "`r`n"
    [System.IO.File]::WriteAllText($OutInstaller, $FullContent, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "[OK] Installer unico creato: $OutInstaller"
    Write-Host ("     Versione: v{0} | Dimensione: {1:N1} KB" -f $AppVersion, ((Get-Item $OutInstaller).Length / 1KB))
}
finally {
    if (Test-Path $StageDir) { Remove-Item -Path $StageDir -Recurse -Force -ErrorAction SilentlyContinue }
    if (Test-Path $ZipPath) { Remove-Item -Path $ZipPath -Force -ErrorAction SilentlyContinue }
}
