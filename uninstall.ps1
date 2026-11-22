<#
.SYNOPSIS
    Removes the WhatsApp calendar skills, the bridge autostart shortcut, and (with -RemoveData)
    the helper's config/state. Never touches the bridge's WhatsApp session or message store.
    Delete the Claude app scheduled task "WhatsApp → Calendar scan" from the app's Scheduled tab.
#>
param([switch]$RemoveData)
$ErrorActionPreference = "Stop"
$claude = Join-Path $env:USERPROFILE ".claude"
Get-Process whatsapp-bridge -ErrorAction SilentlyContinue | Stop-Process -Force
Get-ChildItem (Join-Path $PSScriptRoot "skills") -Directory | ForEach-Object {
    $d = Join-Path $claude "skills\$($_.Name)"
    if (Test-Path $d) { Remove-Item $d -Recurse -Force; Write-Host "removed /$($_.Name)" }
}
$lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "WhatsApp Bridge.lnk"
if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host "removed autostart shortcut" }
$home2 = Join-Path $claude "whatsapp-calendar"
if ($RemoveData -and (Test-Path $home2)) { Remove-Item $home2 -Recurse -Force; Write-Host "removed $home2" }
elseif (Test-Path $home2) { Remove-Item (Join-Path $home2 "wacal.py") -Force -ErrorAction SilentlyContinue; Write-Host "kept config/state in $home2 (use -RemoveData to delete)" }
