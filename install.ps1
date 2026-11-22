<#
.SYNOPSIS
    Installs the WhatsApp -> Google Calendar skills for the Claude app (Claude Code).

.DESCRIPTION
    1. Installs missing dependencies with winget: Go, MSYS2 + mingw gcc (CGO for go-sqlite3),
       Python 3.12. With -WithTranscription also uv + FFmpeg (local Whisper voice notes).
    2. Builds the WhatsApp bridge (whatsapp-bridge.exe) from this repo, unless it already exists
       (use -Rebuild to force).
    3. Copies the runtime helper to  %USERPROFILE%\.claude\whatsapp-calendar\  (keeps your
       existing config.json / state.json) and the skills to  %USERPROFILE%\.claude\skills\.
    4. Adds a hidden "WhatsApp Bridge" shortcut to your Startup folder so the bridge runs at login
       (skip with -NoAutostart), then starts the bridge.

    Safe to re-run: it upgrades skills/helper in place and never touches your pairing session.

.EXAMPLE
    powershell -ExecutionPolicy Bypass -File .\install.ps1
    powershell -ExecutionPolicy Bypass -File .\install.ps1 -WithTranscription -Rebuild
#>
[CmdletBinding()]
param(
    [string]$RepoDir = "",
    [switch]$SkipDeps,
    [switch]$Rebuild,
    [switch]$WithTranscription,
    [switch]$NoAutostart
)

$ErrorActionPreference = "Stop"
$PkgDir    = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
# Standalone repo: whatsapp-bridge/ sits next to this script. Embedded in a whatsapp-mcp
# checkout (claude-skill/ subfolder): it sits one level up.
if (-not $RepoDir) {
    $RepoDir = if (Test-Path (Join-Path $PkgDir "whatsapp-bridge\main.go")) { $PkgDir } else { Split-Path -Parent $PkgDir }
}
$BridgeDir = Join-Path $RepoDir "whatsapp-bridge"
$ServerDir = Join-Path $RepoDir "whatsapp-mcp-server"
$ClaudeDir = Join-Path $env:USERPROFILE ".claude"
$HomeDir   = Join-Path $ClaudeDir "whatsapp-calendar"
$SkillsDir = Join-Path $ClaudeDir "skills"
$GccDir    = "C:\msys64\ucrt64\bin"

function Step($m) { Write-Host "`n==> $m" -ForegroundColor Cyan }
function Ok($m)   { Write-Host "    $m" -ForegroundColor Green }
function Warn($m) { Write-Host "    $m" -ForegroundColor Yellow }
function Have($cmd) { [bool](Get-Command $cmd -ErrorAction SilentlyContinue) }
function Refresh-Path {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}
function Winget-Install($id, $label) {
    if (-not (Have winget)) { throw "winget is not available - install '$label' manually and re-run." }
    Write-Host "    installing $label ($id)..."
    winget install --id $id -e --silent --accept-package-agreements --accept-source-agreements | Out-Host
    Refresh-Path
}

if (-not (Test-Path (Join-Path $BridgeDir "main.go"))) {
    throw "Bridge source not found at $BridgeDir. Pass -RepoDir <path to whatsapp-mcp repo>."
}

# ------------------------------------------------------------------ 1. dependencies
if (-not $SkipDeps) {
    Step "Checking dependencies"
    $exe = Join-Path $BridgeDir "whatsapp-bridge.exe"
    $needBuild = $Rebuild -or -not (Test-Path $exe)

    if ($needBuild) {
        if (Have go) { Ok "Go found" } else { Winget-Install "GoLang.Go" "Go" }
        if (Test-Path "$GccDir\gcc.exe") { Ok "gcc (MSYS2 ucrt64) found" }
        else {
            if (-not (Test-Path "C:\msys64\usr\bin\pacman.exe")) { Winget-Install "MSYS2.MSYS2" "MSYS2" }
            Write-Host "    installing mingw gcc via pacman..."
            & "C:\msys64\usr\bin\pacman.exe" -S --noconfirm --needed mingw-w64-ucrt-x86_64-gcc | Out-Host
        }
    } else { Ok "Bridge binary already built - skipping Go/gcc (use -Rebuild to rebuild)" }

    $py = Get-Command python -ErrorAction SilentlyContinue
    if ($py -and $py.Source -notlike "*WindowsApps*") { Ok "Python found ($($py.Source))" }
    else { Winget-Install "Python.Python.3.12" "Python 3.12" }

    if ($WithTranscription) {
        if (Have uv) { Ok "uv found" } else { Winget-Install "astral-sh.uv" "uv" }
        if (Have ffmpeg) { Ok "FFmpeg found" } else { Winget-Install "Gyan.FFmpeg" "FFmpeg" }
    }
}

# ------------------------------------------------------------------ 2. bridge build
$exe = Join-Path $BridgeDir "whatsapp-bridge.exe"
if ($Rebuild -or -not (Test-Path $exe)) {
    Step "Building the WhatsApp bridge"
    Get-Process whatsapp-bridge -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1
    if (Test-Path $exe) {
        $bak = "$exe.bak-" + (Get-Date -Format "yyyyMMdd-HHmmss")
        Move-Item $exe $bak
        Ok "previous binary backed up to $(Split-Path -Leaf $bak)"
    }
    if (Test-Path "$GccDir\gcc.exe") { $env:Path = "$GccDir;$env:Path"; $env:CC = "$GccDir\gcc.exe" }
    $env:CGO_ENABLED = "1"
    Push-Location $BridgeDir
    try {
        go build -o whatsapp-bridge.exe .
        if ($LASTEXITCODE -ne 0) { throw "go build failed (exit $LASTEXITCODE)" }
    } finally { Pop-Location }
    Ok "built $exe"
} else { Step "Bridge binary present"; Ok $exe }

if ($WithTranscription) {
    Step "Syncing the Python environment for local Whisper"
    Push-Location $ServerDir
    try { uv sync | Out-Host } finally { Pop-Location }
}

# ------------------------------------------------------------------ 3. runtime + skills
Step "Installing runtime to $HomeDir"
New-Item -ItemType Directory -Force -Path $HomeDir, $SkillsDir | Out-Null
Copy-Item (Join-Path $PkgDir "runtime\wacal.py") $HomeDir -Force

$cfgPath = Join-Path $HomeDir "config.json"
$cfg = if (Test-Path $cfgPath) { Get-Content $cfgPath -Raw -Encoding UTF8 | ConvertFrom-Json } else { [pscustomobject]@{} }
$cfg | Add-Member -NotePropertyName bridge_dir -NotePropertyValue $BridgeDir -Force
if ($WithTranscription) { $cfg | Add-Member -NotePropertyName transcribe_audio -NotePropertyValue $true -Force }
# UTF-8 without BOM so Python's json module reads it cleanly
[IO.File]::WriteAllText($cfgPath, ($cfg | ConvertTo-Json -Depth 10), (New-Object Text.UTF8Encoding $false))
Ok "config: $cfgPath"

Step "Installing skills to $SkillsDir"
Get-ChildItem (Join-Path $PkgDir "skills") -Directory | ForEach-Object {
    $dest = Join-Path $SkillsDir $_.Name
    if (Test-Path $dest) { Remove-Item $dest -Recurse -Force }
    Copy-Item $_.FullName $dest -Recurse
    Ok "/$($_.Name)"
}

# ------------------------------------------------------------------ 4. autostart + start
Refresh-Path
$python  = (Get-Command python -ErrorAction SilentlyContinue).Source
$pythonw = if ($python) { Join-Path (Split-Path $python) "pythonw.exe" } else { $null }
$wacal   = Join-Path $HomeDir "wacal.py"

if (-not $NoAutostart -and $pythonw -and (Test-Path $pythonw)) {
    Step "Adding bridge autostart (Startup folder shortcut)"
    $lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "WhatsApp Bridge.lnk"
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = $pythonw
    $s.Arguments = "`"$wacal`" bridge-start"
    $s.WorkingDirectory = $HomeDir
    $s.WindowStyle = 7
    $s.Description = "Starts the WhatsApp bridge for the Claude calendar skill"
    $s.Save()
    Ok $lnk
}

Step "Starting the bridge"
if ($python) { & $python $wacal bridge-start | Out-Host } else { Warn "python not on PATH yet - open a new terminal and re-run" }

Write-Host ""
Write-Host "Installed. In the Claude app (Code tab), start a new session and run:" -ForegroundColor Green
Write-Host "   /whatsapp-connect      pair your phone (QR) if not already linked"
Write-Host "   /whatsapp-setup        scan window, group-size limit, schedule, permissions"
Write-Host "   /whatsapp-scan         scan now and write events to Google Calendar"
Write-Host "Make sure the Google Calendar connector is enabled in Claude (Settings > Connectors)."
