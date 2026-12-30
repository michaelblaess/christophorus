#Requires -Version 5.1
<#
.SYNOPSIS
    Compiles christophorus into a standalone Windows binary with Nuitka.

.DESCRIPTION
    Produces a self-contained --standalone build (no Python install needed on
    the target machine). Output: dist\christophorus\christophorus.exe plus its DLLs,
    and a zipped dist\christophorus-vX.Y.Z-win64.zip ready to hand out.
#>

$ErrorActionPreference = "Stop"

# Pfade - alles relativ zum Skriptverzeichnis, damit der Aufruf ortsunabhaengig ist
$root    = $PSScriptRoot
$entry   = Join-Path $root "src\christo\__main__.py"
$initPy  = Join-Path $root "src\christo\__init__.py"
$outDir  = Join-Path $root "dist"
$distDir = Join-Path $outDir "christophorus"

# venv-Python bevorzugen, sonst System-Python
$venvPython = Join-Path $root ".venv\Scripts\python.exe"
$python = if (Test-Path $venvPython) { $venvPython } else { "python" }

# venv mit dem Lockfile abgleichen, damit Nuitka keine veralteten
# (Git-)Dependencies einkompiliert. --inexact laesst Extra-Pakete wie das
# ad-hoc installierte nuitka unangetastet.
if (Get-Command uv -ErrorAction SilentlyContinue) {
    Write-Host "Syncing venv to lockfile (uv sync --inexact)..." -ForegroundColor Cyan
    & uv sync --inexact --project $root
    if ($LASTEXITCODE -ne 0) { throw "uv sync fehlgeschlagen" }
} else {
    Write-Host "uv nicht gefunden - venv-Sync uebersprungen" -ForegroundColor Yellow
}

# Version aus __init__.py lesen, damit die EXE-Metadaten nicht von pyproject driften
$version = ([regex]'__version__\s*=\s*"([^"]+)"').Match((Get-Content -Raw $initPy)).Groups[1].Value
if (-not $version) { throw "Konnte __version__ nicht aus $initPy lesen" }

Write-Host "Compiling christophorus v$version with Nuitka..." -ForegroundColor Cyan

# Alten Build verwerfen - das Ergebnis soll reproduzierbar sein
if (Test-Path $distDir) { Remove-Item -Recurse -Force $distDir }

$started = Get-Date

# --standalone        : self-contained, kein Python auf dem Zielrechner noetig
# --remove-output     : C-/Objekt-Zwischendateien nach dem Build aufraeumen
# --include-package-data=christo : eingebettete Datendateien (tcss etc.) mitnehmen
# (kein --windows-console-mode: Default behaelt die Konsole - noetig fuer das TUI)
# Nuitka als Build-Tool sicherstellen (kein Dev-Dep, wird ad-hoc installiert).
# 'uv sync' ohne --inexact entfernt es wieder, daher: nach jedem Sync pruefen.
& $python -m nuitka --version 2>$null 1>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Nuitka fehlt im venv - installiere..." -ForegroundColor Yellow
    & uv pip install nuitka
    if ($LASTEXITCODE -ne 0) { throw "Nuitka-Installation fehlgeschlagen" }
}

& $python -m nuitka `
    --standalone `
    --assume-yes-for-downloads `
    --remove-output `
    --include-package=christo `
    --include-package-data=christo `
    --output-dir=$outDir `
    --output-filename=christophorus.exe `
    --company-name="Michael Blaess" `
    --product-name="christophorus" `
    --file-version=$version `
    --product-version=$version `
    $entry

if ($LASTEXITCODE -ne 0) { throw "Nuitka-Build fehlgeschlagen (Exit $LASTEXITCODE)" }

# Nuitka benennt den dist-Ordner nach dem Hauptmodul (__main__.dist) - umbenennen
$nuitkaDist = Join-Path $outDir "__main__.dist"
if (Test-Path $nuitkaDist) { Rename-Item -Path $nuitkaDist -NewName "christophorus" }

# Selbsttest gegen die FERTIGE Binary: ein gruener Compile beweist nicht, dass
# das Programm startet.
$exe = Join-Path $distDir "christophorus.exe"
Write-Host "Selbsttest..." -ForegroundColor Cyan
$ErrorActionPreference = "Continue"
$ausgabe = (& $exe --version 2>&1 | Out-String).Trim()
$code = $LASTEXITCODE
$ErrorActionPreference = "Stop"
if ($code -ne 0) { throw "Selbsttest fehlgeschlagen (Exit $code): $ausgabe" }
if ($ausgabe -notmatch [regex]::Escape($version)) {
    throw "Selbsttest nennt Version $version nicht: $ausgabe"
}

$elapsed = [int]((Get-Date) - $started).TotalSeconds
$sizeMB  = [math]::Round(((Get-ChildItem -Recurse $distDir | Measure-Object Length -Sum).Sum) / 1MB, 1)

# Verteilbares ZIP erzeugen - der Top-Level-Ordner bleibt im Archiv erhalten,
# der Empfaenger entpackt also direkt einen sauberen christophorus-Ordner
$zip = Join-Path $outDir "christophorus-v$version-win64.zip"
if (Test-Path $zip) { Remove-Item -Force $zip }
Compress-Archive -Path $distDir -DestinationPath $zip
$zipMB = [math]::Round((Get-Item $zip).Length / 1MB, 1)

Write-Host ""
Write-Host "Done in ${elapsed}s" -ForegroundColor Green
Write-Host "  dist folder : $distDir  (${sizeMB} MB)"
Write-Host "  zip         : $zip  (${zipMB} MB)"
Write-Host "  run         : $exe"
