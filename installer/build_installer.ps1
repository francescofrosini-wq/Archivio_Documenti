<#
.SYNOPSIS
    Genera UN UNICO FILE di installazione/aggiornamento Windows (.exe) con Inno Setup 6.
.DESCRIPTION
    Legge automaticamente la versione da backend/version.py, raccoglie solo i file applicativi
    puliti (backend, frontend, avvia.bat, setup_venv.bat, requirements.txt, docs/guida_ufficio.md,
    CHANGELOG.md) e compila dist\Setup_ArchivioDocumentiPro_vX.Y.Z.exe tramite Inno Setup (ISCC.exe).
    L'installer aggiorna il programma in %LOCALAPPDATA%\ArchivioDocumentiPro_App senza mai
    toccare i dati aziendali (%LOCALAPPDATA%\ArchivioDocumentiPro) ne' la cartella Sync.
#>

param(
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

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

$IsccCandidates = @(
    "C:\Program Files (x86)\Inno Setup 6\ISCC.exe",
    "C:\Program Files\Inno Setup 6\ISCC.exe",
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe")
)
$IsccExe = $IsccCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $IsccExe) {
    $cmd = Get-Command ISCC.exe -ErrorAction SilentlyContinue
    if ($cmd) { $IsccExe = $cmd.Source }
}
if (-not $IsccExe) {
    throw "Inno Setup 6 (ISCC.exe) non trovato. Installalo con: winget install --id JRSoftware.InnoSetup --exact"
}

if ([string]::IsNullOrWhiteSpace($OutputDir)) {
    $OutputDir = Join-Path $ProjectRoot "dist"
}
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null
$OutputDirResolved = (Resolve-Path $OutputDir).Path

$StageDir = Join-Path ([System.IO.Path]::GetTempPath()) ("archivio_pkg_stage_" + [guid]::NewGuid().ToString("N"))

try {
    New-Item -ItemType Directory -Path $StageDir -Force | Out-Null

    # Copia pulita dei soli file applicativi (esclusi __pycache__, .pyc, dati, test, dev, git)
    foreach ($Folder in @("backend", "frontend")) {
        $SrcDir = Join-Path $ProjectRoot $Folder
        $DstDir = Join-Path $StageDir $Folder
        Copy-Item -Path $SrcDir -Destination $DstDir -Recurse -Force
        Get-ChildItem -Path $DstDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Path $DstDir -Recurse -File -Filter "*.pyc" | Remove-Item -Force -ErrorAction SilentlyContinue
    }

    foreach ($RelFile in @("avvia.bat", "requirements.txt", "requirements.lock.txt", "CHANGELOG.md")) {
        $SrcF = Join-Path $ProjectRoot $RelFile
        if (Test-Path $SrcF) {
            Copy-Item -Path $SrcF -Destination (Join-Path $StageDir $RelFile) -Force
        }
    }

    $SetupVenvSrc = Join-Path $ProjectRoot "installer\setup_venv.bat"
    Copy-Item -Path $SetupVenvSrc -Destination (Join-Path $StageDir "setup_venv.bat") -Force

    $GuideSrc = Join-Path $ProjectRoot "docs\guida_ufficio.md"
    if (Test-Path $GuideSrc) {
        New-Item -ItemType Directory -Path (Join-Path $StageDir "docs") -Force | Out-Null
        Copy-Item -Path $GuideSrc -Destination (Join-Path $StageDir "docs\guida_ufficio.md") -Force
    }

    $IssScript = Join-Path $ProjectRoot "installer\archivio_setup.iss"
    & $IsccExe "/Q" "/DMyAppVersion=$AppVersion" "/DMySourceDir=$StageDir" "/DMyOutputDir=$OutputDirResolved" $IssScript
    if ($LASTEXITCODE -ne 0) {
        throw "Compilazione Inno Setup fallita (codice $LASTEXITCODE)."
    }

    $OutExe = Join-Path $OutputDirResolved ("Setup_ArchivioDocumentiPro_v{0}.exe" -f $AppVersion)
    if (-not (Test-Path $OutExe)) {
        throw "Installer atteso non trovato: $OutExe"
    }
    Write-Host "[OK] Installer Inno Setup creato: $OutExe"
    Write-Host ("     Versione: v{0} | Dimensione: {1:N1} KB" -f $AppVersion, ((Get-Item $OutExe).Length / 1KB))
}
finally {
    if (Test-Path $StageDir) { Remove-Item -Path $StageDir -Recurse -Force -ErrorAction SilentlyContinue }
}
