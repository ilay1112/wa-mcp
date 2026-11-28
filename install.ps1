<#
.SYNOPSIS
    Installs the WA -> Google Calendar skills for the Claude app (Claude Code).

.DESCRIPTION
    1. Installs missing dependencies with winget: Go, MSYS2 + mingw gcc (CGO for go-sqlite3),
       Python 3.12. With -WithTranscription also uv + FFmpeg (local Whisper voice notes).
    2. Builds the bridge (wa-bridge.exe) from this repo, unless it already exists
       (use -Rebuild to force).
    3. Copies the runtime helper to  %USERPROFILE%\.claude\wa-calendar\  (keeps your
       existing config.json / state.json) and the skills to  %USERPROFILE%\.claude\skills\.
    4. Adds a hidden "WA Bridge" shortcut to your Startup folder so the bridge runs at login
       (skip with -NoAutostart), then starts the bridge.

    Safe to re-run: it upgrades skills/helper in place and never touches your pairing session.
    Installs made before the rename to "wa" (whatsapp-* skills, ~/.claude/whatsapp-calendar,
    whatsapp-bridge.exe, "WhatsApp Bridge" shortcut) are migrated automatically.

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
# Standalone repo: wa-bridge/ sits next to this script. Embedded in an older checkout
# (claude-skill/ subfolder next to whatsapp-bridge/): it sits one level up.
function First-Existing($base, [string[]]$names) {
    foreach ($n in $names) { $p = Join-Path $base $n; if (Test-Path $p) { return $p } }
    return (Join-Path $base $names[0])
}
if (-not $RepoDir) {
    $RepoDir = if ((Test-Path (Join-Path $PkgDir "wa-bridge\main.go")) -or (Test-Path (Join-Path $PkgDir "whatsapp-bridge\main.go"))) { $PkgDir } else { Split-Path -Parent $PkgDir }
}
$BridgeDir = First-Existing $RepoDir @("wa-bridge", "whatsapp-bridge")
$ServerDir = First-Existing $RepoDir @("wa-mcp-server", "whatsapp-mcp-server")
$ClaudeDir = Join-Path $env:USERPROFILE ".claude"
$HomeDir   = Join-Path $ClaudeDir "wa-calendar"
$OldHomeDir = Join-Path $ClaudeDir "whatsapp-calendar"
$ExeNames  = @("wa-bridge", "whatsapp-bridge")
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
    throw "Bridge source not found at $BridgeDir. Pass -RepoDir <path to the wa-mcp repo>."
}

# ------------------------------------------------------------------ 0. migrate pre-rename install
# After `git pull` the tracked files move to wa-bridge\, but the untracked store\ (WhatsApp
# link + messages) and the built exe stay behind in whatsapp-bridge\. Bring them along.
$leftover = Join-Path $RepoDir "whatsapp-bridge"
if ((Split-Path -Leaf $BridgeDir) -ne "wa-bridge" -or -not (Test-Path $leftover)) { $leftover = $null }
$oldExe = Join-Path $BridgeDir "whatsapp-bridge.exe"
$newExe = Join-Path $BridgeDir "wa-bridge.exe"
$needMigrate = ((Test-Path $OldHomeDir) -and -not (Test-Path $HomeDir)) -or
               ((Test-Path $oldExe) -and -not (Test-Path $newExe)) -or [bool]$leftover
if ($needMigrate) {
    Step "Migrating the previous install to the new 'wa' names"
    Get-Process $ExeNames -ErrorAction SilentlyContinue | Stop-Process -Force
    Start-Sleep -Seconds 1
    if ($leftover) {
        $oldStore = Join-Path $leftover "store"
        $newStore = Join-Path $BridgeDir "store"
        if ((Test-Path $oldStore) -and -not (Test-Path $newStore)) {
            Move-Item $oldStore $newStore
            Ok "WhatsApp link and messages moved to $newStore"
        } elseif (Test-Path $oldStore) {
            Warn "both $oldStore and $newStore exist - kept both; the bridge uses $newStore"
        }
        $leftExe = Join-Path $leftover "whatsapp-bridge.exe"
        if ((Test-Path $leftExe) -and -not (Test-Path $newExe)) { Move-Item $leftExe $newExe; Ok "bridge binary moved to $newExe" }
        if (-not (Get-ChildItem $leftover -Force)) { Remove-Item $leftover -Force }
        else { Warn "left $leftover in place (it still has old backups or other files); delete it once you've checked it" }
    }
    if ((Test-Path $OldHomeDir) -and -not (Test-Path $HomeDir)) {
        Move-Item $OldHomeDir $HomeDir
        Ok "settings, block list and tracked events moved to $HomeDir"
    }
    if ((Test-Path $oldExe) -and -not (Test-Path $newExe)) {
        Move-Item $oldExe $newExe
        Ok "bridge binary renamed to wa-bridge.exe"
    }
}

# ------------------------------------------------------------------ 1. dependencies
if (-not $SkipDeps) {
    Step "Checking dependencies"
    $exe = Join-Path $BridgeDir "wa-bridge.exe"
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
$exe = Join-Path $BridgeDir "wa-bridge.exe"
if ($Rebuild -or -not (Test-Path $exe)) {
    Step "Building the bridge"
    Get-Process $ExeNames -ErrorAction SilentlyContinue | Stop-Process -Force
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
        go build -o wa-bridge.exe .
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
foreach ($old in "block", "connect", "permissions", "scan", "setup", "status", "unblock") {
    $d = Join-Path $SkillsDir "whatsapp-$old"
    if (Test-Path (Join-Path $d "SKILL.md")) { Remove-Item $d -Recurse -Force; Ok "removed old /whatsapp-$old (now /wa-$old)" }
}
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
    $oldLnk = Join-Path ([Environment]::GetFolderPath("Startup")) "WhatsApp Bridge.lnk"
    if (Test-Path $oldLnk) { Remove-Item $oldLnk -Force }
    $lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "WA Bridge.lnk"
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = $pythonw
    $s.Arguments = "`"$wacal`" bridge-start"
    $s.WorkingDirectory = $HomeDir
    $s.WindowStyle = 7
    $s.Description = "Starts the WA bridge for the Claude calendar skill"
    $s.Save()
    Ok $lnk
}

Step "Starting the bridge"
if ($python) { & $python $wacal bridge-start | Out-Host } else { Warn "python not on PATH yet - open a new terminal and re-run" }

Write-Host ""
Write-Host "Installed. In the Claude app (Code tab), start a new session and run:" -ForegroundColor Green
Write-Host "   /wa-connect      pair your phone (QR) if not already linked"
Write-Host "   /wa-setup        scan window, group-size limit, schedule, permissions"
Write-Host "   /wa-scan         scan now and write events to Google Calendar"
if ($needMigrate) { Write-Host "   Upgraded from the old /whatsapp-* commands: run /wa-setup once so the scheduled scan uses the new names." -ForegroundColor Yellow }
Write-Host "Make sure the Google Calendar connector is enabled in Claude (Settings > Connectors)."
