<#
.SYNOPSIS
    Installa i programmi base della postazione di sviluppo su un PC Windows nuovo tramite winget.
.DESCRIPTION
    Parte del Kit Emergenza PC (Disaster Recovery) per C:\Sviluppo.
    Installa: RoboForm, Dropbox, Python 3.14, Git per Windows (con verifica PATH) e Google Chrome.
    Configura Git globale e apre il link ufficiale di Google Antigravity.
    Per ampliare la lista software in futuro, basta decommentare o aggiungere una riga in $SoftwareList.
#>

$ErrorActionPreference = "Continue"

Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "  01 - INSTALLAZIONE SOFTWARE BASE POSTAZIONE (winget)" -ForegroundColor Cyan
Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Verifica disponibilita' winget
$wingetCmd = Get-Command winget -ErrorAction SilentlyContinue
if (-not $wingetCmd) {
    Write-Host "[ERRORE] winget non trovato su questo PC." -ForegroundColor Red
    Write-Host "         Aggiorna 'Programma di installazione app' dal Microsoft Store,"
    Write-Host "         oppure installa i programmi manualmente seguendo 00_MANUALE_RIPRISTINO_EMERGENZA.md."
    Read-Host "Premi INVIO per chiudere"
    exit 1
}
Write-Host "[OK] winget rilevato: $($wingetCmd.Source)" -ForegroundColor Green
Write-Host ""

# 2. Lista software da installare (facilmente ampliabile aggiungendo nuove righe)
$SoftwareList = @(
    @{ Name = "RoboForm (Password Manager)";     Id = "SiberSystems.RoboForm" },
    @{ Name = "Dropbox (Sync Business)";         Id = "Dropbox.Dropbox" },
    @{ Name = "Python 3.14";                     Id = "Python.Python.3.14" },
    @{ Name = "Git per Windows";                 Id = "Git.Git" },
    @{ Name = "Google Chrome";                   Id = "Google.Chrome" }

    # --- SPAZIO PER AMPLIARE LA LISTA IN FUTURO (togli il '#' iniziale per attivare) ---
    # @{ Name = "Inno Setup (installer .exe)";   Id = "JRSoftware.InnoSetup" },
    # @{ Name = "7-Zip";                         Id = "7zip.7zip" },
    # @{ Name = "Notepad++";                     Id = "Notepad++.Notepad++" },
    # @{ Name = "Visual Studio Code";            Id = "Microsoft.VisualStudioCode" }
)

foreach ($app in $SoftwareList) {
    Write-Host "--------------------------------------------------------------------"
    Write-Host "[INFO] Installazione / verifica: $($app.Name) ($($app.Id))..." -ForegroundColor Yellow
    winget install --id $app.Id --exact --accept-package-agreements --accept-source-agreements
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[OK] $($app.Name) installato o gia' aggiornato." -ForegroundColor Green
    } else {
        Write-Host "[AVVISO] winget ha restituito codice $LASTEXITCODE per $($app.Name)." -ForegroundColor DarkYellow
        Write-Host "         Se il programma e' gia' installato, puoi ignorare questo avviso."
    }
}

Write-Host ""
Write-Host "--------------------------------------------------------------------"
Write-Host "[INFO] Verifica percorso Git e Python nel PATH utente Windows..." -ForegroundColor Yellow

function Add-ToUserPathIfMissing {
    param([string]$DirPath)
    if (-not (Test-Path $DirPath)) {
        return $false
    }
    $userPath = [Environment]::GetEnvironmentVariable("Path", "User")
    if (-not $userPath) { $userPath = "" }
    $entries = $userPath -split ";" | Where-Object { $_.Trim() -ne "" }
    $already = $entries | Where-Object { $_.TrimEnd("\") -ieq $DirPath.TrimEnd("\") }
    if (-not $already) {
        $newUserPath = if ($userPath) { "$userPath;$DirPath" } else { $DirPath }
        [Environment]::SetEnvironmentVariable("Path", $newUserPath, "User")
        if ($env:Path -notlike "*$DirPath*") {
            $env:Path = "$env:Path;$DirPath"
        }
        Write-Host "[OK] Aggiunto al PATH utente: $DirPath" -ForegroundColor Green
        return $true
    } else {
        Write-Host "[OK] Gia' presente nel PATH utente: $DirPath" -ForegroundColor Green
        return $true
    }
}

$gitAdded = Add-ToUserPathIfMissing "C:\Program Files\Git\cmd"
if (-not $gitAdded) {
    Write-Host "[AVVISO] Cartella C:\Program Files\Git\cmd non trovata (controlla se Git e' in altro percorso)." -ForegroundColor DarkYellow
}

foreach ($pyCandidate in @("C:\Python314", "C:\Python314\Scripts", "$env:LocalAppData\Programs\Python\Python314", "$env:LocalAppData\Programs\Python\Python314\Scripts")) {
    if (Test-Path $pyCandidate) {
        Add-ToUserPathIfMissing $pyCandidate | Out-Null
    }
}

# 3. Configurazione Git globale (nome ed email per i commit)
Write-Host ""
Write-Host "--------------------------------------------------------------------"
Write-Host "[INFO] Configurazione profilo Git globale..." -ForegroundColor Yellow

$gitExe = "git"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    if (Test-Path "C:\Program Files\Git\cmd\git.exe") {
        $gitExe = "C:\Program Files\Git\cmd\git.exe"
    }
}

if ((Get-Command $gitExe -ErrorAction SilentlyContinue) -or (Test-Path $gitExe)) {
    $currentName = & $gitExe config --global user.name 2>$null
    $currentEmail = & $gitExe config --global user.email 2>$null
    if (-not $currentName) {
        & $gitExe config --global user.name "Francesco"
        Write-Host "[OK] Impostato git user.name = Francesco" -ForegroundColor Green
    } else {
        Write-Host "[OK] git user.name gia' impostato: $currentName" -ForegroundColor Green
    }
    if (-not $currentEmail) {
        & $gitExe config --global user.email "francescofrosini@gmail.com"
        Write-Host "[OK] Impostato git user.email = francescofrosini@gmail.com" -ForegroundColor Green
    } else {
        Write-Host "[OK] git user.email gia' impostato: $currentEmail" -ForegroundColor Green
    }
} else {
    Write-Host "[AVVISO] Impossibile eseguire git ora: chiudi e riapri PowerShell dopo l'installazione." -ForegroundColor DarkYellow
}

# 4. Apertura pagina ufficiale Google Antigravity
Write-Host ""
Write-Host "--------------------------------------------------------------------"
$openAgy = Read-Host "Vuoi aprire adesso la pagina ufficiale per scaricare Google Antigravity? (S/N)"
if ($openAgy -match "^[Ss]") {
    Start-Process "https://antigravity.google/"
}

Write-Host ""
Write-Host "====================================================================" -ForegroundColor Cyan
Write-Host "  PROSSIMI PASSI:" -ForegroundColor Cyan
Write-Host "  1. Chiudi questa finestra (o riavvia il PC) per applicare il PATH." -ForegroundColor White
Write-Host "  2. Apri RoboForm (Login #0), poi Dropbox Business, Google e GitHub." -ForegroundColor White
Write-Host "  3. Lancia 02_ricostruisci_progetti.bat per clonare e preparare tutto." -ForegroundColor White
Write-Host "====================================================================" -ForegroundColor Cyan
Read-Host "Premi INVIO per chiudere"
