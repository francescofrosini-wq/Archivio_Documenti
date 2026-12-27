<#
.SYNOPSIS
    Installa i programmi base della postazione di sviluppo su un PC Windows nuovo tramite winget (o cartella offline).
.DESCRIPTION
    Parte del Kit Emergenza PC (Disaster Recovery) per C:\Sviluppo.
    Installa gli 8 componenti della postazione completa:
      1. RoboForm (Password Manager)
      2. Dropbox (Sync Business + Cassaforte)
      3. Microsoft Visual C++ Redistributable 2015-2022 x64 (prerequisito librerie native Windows)
      4. Python 3.14
      5. Git per Windows
      6. Node.js LTS (per Chrome DevTools QA e controllo sintassi JS)
      7. Google Chrome
      8. Inno Setup 6 (compilatore installer .exe)
      9. Visual Studio Code (+ 3 estensioni essenziali: Python, Ruff, Markdown Mermaid)
    Se trova la cartella ..\01_SOFTWARE_TERZE_PARTI_OFFLINE con installer locali, segnala il supporto offline.
#>

param(
    [switch]$OfflineOnly
)

$ErrorActionPreference = "Continue"

Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "  01 - INSTALLAZIONE SOFTWARE BASE POSTAZIONE (100% RIPETIBILE)" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host ""

$OfflineSwDir = Join-Path (Split-Path $PSScriptRoot -Parent) "01_SOFTWARE_TERZE_PARTI_OFFLINE"
if (Test-Path $OfflineSwDir) {
    Write-Host "[INFO] Rilevata cartella installer offline: $OfflineSwDir" -ForegroundColor Green
}

$wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
if (-not $OfflineOnly -and -not $wingetCmd) {
    Write-Host "[AVVISO] winget non trovato su questo PC." -ForegroundColor Yellow
    if (Test-Path $OfflineSwDir) {
        Write-Host "         Puoi lanciare manualmente gli installer salvati in: $OfflineSwDir" -ForegroundColor Yellow
    } else {
        Write-Host "         Aggiorna 'Programma di installazione app' da Microsoft Store o segui 00_MANUALE_RIPRISTINO_EMERGENZA.md."
    }
    Read-Host "Premi INVIO per chiudere"
    exit 1
}

$SoftwareList = @(
    @{ Name = "RoboForm (Password Manager)";                  Id = "SiberSystems.RoboForm" },
    @{ Name = "Dropbox (Sync Business)";                      Id = "Dropbox.Dropbox" },
    @{ Name = "Microsoft VC++ Redistributable 2015-2022 x64"; Id = "Microsoft.VCRedist.2015+.x64" },
    @{ Name = "Python 3.14";                                  Id = "Python.Python.3.14" },
    @{ Name = "Git per Windows";                              Id = "Git.Git" },
    @{ Name = "Node.js LTS (Chrome QA & JS check)";           Id = "OpenJS.NodeJS.LTS" },
    @{ Name = "Google Chrome";                                Id = "Google.Chrome" },
    @{ Name = "Inno Setup 6 (installer .exe)";                Id = "JRSoftware.InnoSetup" },
    @{ Name = "Visual Studio Code";                           Id = "Microsoft.VisualStudioCode" }

    # --- OPZIONALE (togli '#' per installare anche KeePassXC per Cassaforte Segreti AES-256) ---
    # @{ Name = "KeePassXC (Cassaforte Segreti Offline)";     Id = "KeePassXCTeam.KeePassXC" }
)

if (-not $OfflineOnly) {
    Write-Host "[OK] winget rilevato: $($wingetCmd.Source)" -ForegroundColor Green
    Write-Host ""
    foreach ($app in $SoftwareList) {
        Write-Host "--------------------------------------------------------------------"
        Write-Host "[INFO] Installazione / verifica: $($app.Name) ($($app.Id))..." -ForegroundColor Yellow
        winget install --id $app.Id --exact --accept-package-agreements --accept-source-agreements
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] $($app.Name) installato o gia' aggiornato." -ForegroundColor Green
        } else {
            Write-Host "[AVVISO] winget ha restituito codice $LASTEXITCODE per $($app.Name) (se gia' presente, ok)." -ForegroundColor DarkYellow
        }
    }
} elseif (Test-Path $OfflineSwDir) {
    Write-Host "[INFO] Modalita' OfflineOnly: apri la cartella $OfflineSwDir e installa gli eseguibili congelati." -ForegroundColor Cyan
    Start-Process explorer.exe $OfflineSwDir
}

Write-Host ""
Write-Host "--------------------------------------------------------------------"
Write-Host "[INFO] Verifica percorsi Git, Python e Node nel PATH utente Windows..." -ForegroundColor Yellow

function Add-ToUserPathIfMissing {
    param([string]$DirPath)
    if (-not (Test-Path $DirPath)) { return $false }
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $userPath) { $userPath = "" }
    $entries = $userPath -split ";" | Where-Object { $_.Trim() -ne "" }
    $already = $entries | Where-Object { $_.TrimEnd("\") -ieq $DirPath.TrimEnd("\") }
    if (-not $already) {
        $newUserPath = if ($userPath) { "$userPath;$DirPath" } else { $DirPath }
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
        if ($env:Path -notlike "*$DirPath*") { $env:Path = "$env:Path;$DirPath" }
        Write-Host "[OK] Aggiunto al PATH utente: $DirPath" -ForegroundColor Green
        return $true
    }
    Write-Host "[OK] Gia' presente nel PATH utente: $DirPath" -ForegroundColor Green
    return $true
}

Add-ToUserPathIfMissing "C:\Program Files\Git\cmd" | Out-Null
Add-ToUserPathIfMissing "C:\Program Files\nodejs" | Out-Null
foreach ($pyCandidate in @("C:\Python314", "C:\Python314\Scripts", "$env:LocalAppData\Programs\Python\Python314", "$env:LocalAppData\Programs\Python\Python314\Scripts")) {
    if (Test-Path $pyCandidate) { Add-ToUserPathIfMissing $pyCandidate | Out-Null }
}

# Installazione delle 3 estensioni VS Code essenziali (da .vsix locale se presente, altrimenti Marketplace)
$codeCmd = Get-Command code -ErrorAction SilentlyContinue
$codeExe = if ($codeCmd) { $codeCmd.Source } else { Join-Path $env:LOCALAPPDATA "Programs\Microsoft VS Code\bin\code.cmd" }
if (Test-Path $codeExe) {
    Write-Host ""
    Write-Host "--------------------------------------------------------------------"
    Write-Host "[INFO] Installazione 3 estensioni essenziali Visual Studio Code..." -ForegroundColor Yellow
    $vsixDir = Join-Path $OfflineSwDir "vscode_extensions"
    $vsixFiles = if (Test-Path $vsixDir) { Get-ChildItem -Path $vsixDir -Filter "*.vsix" } else { @() }
    if ($vsixFiles.Count -gt 0) {
        foreach ($v in $vsixFiles) {
            Write-Host "   [OFFLINE .vsix] $($v.Name)"
            & $codeExe --install-extension $v.FullName --force | Out-Null
        }
    } elseif (-not $OfflineOnly) {
        foreach ($ext in @("ms-python.python", "charliermarsh.ruff", "bierner.markdown-mermaid")) {
            Write-Host "   [Marketplace] $ext"
            & $codeExe --install-extension $ext --force | Out-Null
        }
    }
    Write-Host "[OK] Estensioni VS Code allineate." -ForegroundColor Green
}

# Configurazione Git globale
Write-Host ""
Write-Host "--------------------------------------------------------------------"
Write-Host "[INFO] Configurazione profilo Git globale..." -ForegroundColor Yellow
$gitExe = "git"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    if (Test-Path "C:\Program Files\Git\cmd\git.exe") { $gitExe = "C:\Program Files\Git\cmd\git.exe" }
}
if ((Get-Command $gitExe -ErrorAction SilentlyContinue) -or (Test-Path $gitExe)) {
    $currentName = & $gitExe config --global user.name 2>$null
    $currentEmail = & $gitExe config --global user.email 2>$null
    if (-not $currentName) { & $gitExe config --global user.name "Francesco" }
    if (-not $currentEmail) { & $gitExe config --global user.email "francescofrosini@gmail.com" }
    Write-Host "[OK] Profilo Git globale verificato." -ForegroundColor Green
}

# Apertura pagina ufficiale Google Antigravity
if (-not $OfflineOnly) {
    Write-Host ""
    Write-Host "--------------------------------------------------------------------"
    $openAgy = Read-Host "Vuoi aprire adesso la pagina ufficiale per scaricare Google Antigravity? (S/N)"
    if ($openAgy -match "^[Ss]") {
        Start-Process "https://antigravity.google/"
    }
}

Write-Host ""
Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "  PROSSIMI PASSI:" -ForegroundColor Cyan
Write-Host "  1. Chiudi questa finestra (o riavvia il PC) per applicare il PATH." -ForegroundColor White
Write-Host "  2. Apri RoboForm (Login #0), poi Dropbox Business, Google e GitHub." -ForegroundColor White
Write-Host "  3. In Antigravity installa plugin Chrome DevTools; in Chrome attiva" -ForegroundColor White
Write-Host "     chrome://inspect/#remote-debugging ." -ForegroundColor White
Write-Host "  4. Lancia 02_ricostruisci_progetti.bat (supporta anche ripristino OFFLINE!)." -ForegroundColor White
Write-Host "====================================================================" -ForegroundColor Cyan
Read-Host "Premi INVIO per chiudere"
