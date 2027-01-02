<# : batch launcher - cmd runs the next lines, PowerShell runs everything after the comment end
@echo off
setlocal
title CoA classes for From The Ashes - clean the client
set "COA_PKG=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0'))"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
#>

# ---------------------------------------------------------------------------
#  Takes everything the CoA classes installer added out of a From The Ashes
#  client, so that the client works with an unchanged server again. The server
#  and its databases are not touched (install.bat, Revert, does that).
#
#  Removes: Data\patch-J, K, L, N and O.mpq, Wow-CoA.exe, the Cache folder
#  (the game makes a new one) and, if you want, the SquidBots and CompactRaidFrame
#  addons with their saved settings. The corrected files of DBM and
#  SpellChargeCooldowns stay: they work the same without the CoA classes. A patch that is not the one of this package is asked about
#  first. Nothing is deleted before you confirm the list.
#
#  To play the CoA classes again, run install.bat again.
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
$Pkg = $env:COA_PKG
$Patches = 'patch-J.mpq', 'patch-K.mpq', 'patch-L.mpq', 'patch-N.mpq', 'patch-O.mpq'
$Addons = 'SquidBotsLite', 'CompactRaidFrame'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Read-Client {
    while ($true) {
        $p = (Read-Host 'Client folder (the one with Wow.exe)').Trim().Trim('"').TrimEnd('\')
        if (-not $p) { continue }
        $missing = @('Wow.exe', 'Data' | Where-Object { -not (Test-Path -LiteralPath (Join-Path $p $_)) })
        if (-not $missing) { return (Resolve-Path -LiteralPath $p).ProviderPath }
        Say "  Not found there: $($missing -join ', ')" 'Yellow'
    }
}

function Test-GameRunning($client) {
    $prefix = $client.TrimEnd('\', '/') + [IO.Path]::DirectorySeparatorChar
    $busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and $_.Path.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) })
    if ($busy) { Say "Close the game first: $(($busy | ForEach-Object { $_.ProcessName } | Sort-Object -Unique) -join ', ')" 'Yellow' }
    return [bool]$busy
}

try {
    Say 'CoA classes for From The Ashes: clean the client' 'Cyan'
    $client = Read-Client
    while (Test-GameRunning $client) { Read-Host 'Press Enter when it is closed' | Out-Null }

    # The checksums of this package's patches.
    $ours = @{}
    $list = Join-Path $Pkg 'package.json'
    if (Test-Path -LiteralPath $list) {
        foreach ($f in (Get-Content -LiteralPath $list -Raw | ConvertFrom-Json).files) {
            if ($f.path -like 'client\*') { $ours[(Split-Path $f.path.Replace('\', '/') -Leaf)] = $f.sha1 }
        }
    }

    $remove = @()
    Say 'Checking the patches...'
    foreach ($name in $Patches) {
        $path = Join-Path (Join-Path $client 'Data') $name
        if (-not (Test-Path -LiteralPath $path)) { continue }
        if ($ours[$name] -ne (Get-FileHash -LiteralPath $path -Algorithm SHA1).Hash) {
            Say "Data\$name is not the one of this package: an older or newer version of it, or a patch from someone else." 'Yellow'
            if ((Read-Host "  Is it from the CoA classes, and should it go? (y/n)") -ne 'y') { continue }
        }
        $remove += $path
    }
    foreach ($name in 'Wow-CoA.exe', 'Cache') {
        $path = Join-Path $client $name
        if (Test-Path -LiteralPath $path) { $remove += $path }
    }

    $wtf = Join-Path (Join-Path $client 'WTF') 'Account'
    foreach ($addon in $Addons) {
        $addonDir = Join-Path (Join-Path (Join-Path $client 'Interface') 'AddOns') $addon
        $addonPaths = @()
        if (Test-Path -LiteralPath $addonDir) { $addonPaths += $addonDir }
        if (Test-Path -LiteralPath $wtf) {
            $addonPaths += @(Get-ChildItem -LiteralPath $wtf -Recurse -File | Where-Object {
                $_.Name -in "$addon.lua", "$addon.lua.bak" -and $_.Directory.Name -eq 'SavedVariables' } | ForEach-Object { $_.FullName })
        }
        if ($addonPaths -and (Read-Host "Remove the addon $addon and its saved settings too? (y/n)") -eq 'y') { $remove += $addonPaths }
    }

    if (-not $remove) { Say 'There is nothing to remove.' 'Green'; exit 0 }
    Say ''
    Say 'This will be deleted:'
    $settings = 0
    foreach ($path in $remove) {
        if ($path -match '[\\/]SavedVariables[\\/]') { $settings++; continue }
        Say "  $path"
    }
    if ($settings) { Say "  $settings files with the addons' settings in the WTF folder" }
    if ((Read-Host 'Delete them? (y/n)') -ne 'y') { Say 'Nothing done.'; exit 0 }
    foreach ($path in $remove) { Remove-Item -LiteralPath $path -Recurse -Force }

    Say ''
    Say 'The client is clean.' 'Green'
    Say '- Play with Wow.exe on a server without the CoA classes.'
    Say '- A server that has the CoA classes needs them in the client: run install.bat to add them again.'
} catch {
    Say ''
    Say ('Stopped: ' + $_.Exception.Message) 'Red'
    Say 'Close the game and any program that uses the client, then run this again: it goes on with what is left.' 'Yellow'
    exit 1
}
