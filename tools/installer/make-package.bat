<# : batch launcher - cmd runs the next lines, PowerShell runs everything after the comment end
@echo off
setlocal
title CoA classes for From The Ashes - make the install package
set "COA_TOOLS=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0'))"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
#>

# ---------------------------------------------------------------------------
#  Puts together the install package for the CoA classes (for install.bat):
#
#   server\         the Windows server build from FTA-Build (a release, or a
#                   zip or folder you give): worldserver.exe, authserver.exe,
#                   DLLs, *.conf.dist, and the two playerbots database scripts
#   dbc\            the merged DBCs (dbcmerge.py) and the starter gear's Item
#                   tables (itempatch.py)
#   sql\world\      coa_world_import.sql (worldimport.py), then coa_world_rules.sql
#                   (which buffs stack, from the module repository)
#   sql\playerbots\ data\sql of the playerbots module
#   client\Data\    patch-J (DBCs), patch-K (class art), patch-L (character
#                   creation screen), patch-N (starter gear), patch-O
#                   (interface: talents, resource bars)
#   client\Interface\AddOns\  the SquidBots addon and the raid frames
#                   (CompactRaidFrame, made by tools/raid-frames/adapt.py)
#   client-fixes\  corrected files of FTA's own addons (tools/addon-fixes/
#                   fix_addons.py); install.bat replaces only the known originals
#   install.bat, clean-client.bat, README.txt, package.json (version and SHA-1 of each file)
#
#  Without the two .exe files (answer "later") everything else is packed but not
#  zipped: copy them into server\ yourself, then zip the folder.
#
#  The DBCs, MPQs and SQL are built on your PC from your game data (see
#  tools/dbc-merge/README.md); they are never part of the repository.
#
#  Answers can be given beforehand in the environment: COA_BUILD, COA_DBC,
#  COA_ITEMS, COA_WORLD_SQL, COA_PATCHES, COA_ADDON, COA_RAIDFRAMES,
#  COA_FIXES, COA_OUT, COA_VERSION.
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # makes Invoke-WebRequest much faster
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Tools = $env:COA_TOOLS.TrimEnd('\')
$BuildRepo = 'Brytenwally/FTA-Build'
$BinsAsset = 'FTA-server-windows-x64.zip'
$BotsRepo = 'Brytenwally/mod-playerbots-COAFTA'
$BotsBranch = 'coa'
$Raw = 'https://raw.githubusercontent.com/Brytenwally'
$Agent = @{ 'User-Agent' = 'coa-package' }
$PatchNames = 'patch-J', 'patch-K', 'patch-L', 'patch-N', 'patch-O'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }

# An answer from the environment, or asked for until it is right.
function Read-Path($variable, $prompt, [scriptblock]$ok, $hint) {
    $given = [Environment]::GetEnvironmentVariable($variable)
    if ($given) {
        if (& $ok $given) { return $given }
        throw "$variable ($given): $hint"
    }
    while ($true) {
        $p = (Read-Host $prompt).Trim().Trim('"').TrimEnd('\')
        if ($p -and (& $ok $p)) { return $p }
        Say "  $hint" 'Yellow'
    }
}

# How many spell effects use an aura type of CoA's own (above 316).
function Get-CoaAuraCount($path) {
    $data = [IO.File]::ReadAllBytes($path)
    $rows = [BitConverter]::ToInt32($data, 4)
    $size = [BitConverter]::ToInt32($data, 12)
    $n = 0
    for ($i = 0; $i -lt $rows; $i++) {
        $at = 20 + $i * $size + 380
        if ([BitConverter]::ToUInt32($data, $at) -gt 316) { $n++ }
    }
    return $n
}

try {
    # 1. Server build.
    $build = $env:COA_BUILD
    if (-not $build) {
        $build = (Read-Host "Server build ($BinsAsset or its unzipped folder), Enter for the latest release of $BuildRepo, or 'later' to add the .exe files yourself").Trim().Trim('"').TrimEnd('\')
    }
    $later = $build -eq 'later'
    $version = $env:COA_VERSION
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("coa-package-" + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $tmp | Out-Null
    $bins = Join-Path $tmp 'bins'
    if (-not $build -or $later) {
        $release = Invoke-RestMethod "https://api.github.com/repos/$BuildRepo/releases/latest" -Headers $Agent
        $asset = $release.assets | Where-Object { $_.name -eq $BinsAsset } | Select-Object -First 1
        if (-not $asset) { throw "Release $($release.tag_name) has no $BinsAsset." }
        $build = Join-Path $tmp $BinsAsset
        Say "Downloading $BinsAsset of release $($release.tag_name)..."
        Invoke-WebRequest $asset.browser_download_url -OutFile $build -UseBasicParsing -Headers $Agent
        if (-not $version -and -not $later) { $version = $release.tag_name }
    }
    if (Test-Path -LiteralPath $build -PathType Container) { $bins = (Resolve-Path -LiteralPath $build).Path }
    elseif (Test-Path -LiteralPath $build) { Expand-Archive -LiteralPath $build -DestinationPath $bins }
    else { throw "Not found: $build" }
    if (-not (Test-Path (Join-Path $bins 'worldserver.exe'))) { throw 'The server build has no worldserver.exe at its top.' }
    if (-not $version) { $version = 'local-' + (Get-Date -Format 'yyyyMMdd') }

    # 2. What was built on this PC.
    $dbcDir = Read-Path 'COA_DBC' 'Folder with the merged DBCs for the server (dbcmerge.py)' {
        param($p) -not @('Spell.dbc', 'ChrClasses.dbc', 'CharacterAdvancement.dbc' | Where-Object { -not (Test-Path -LiteralPath (Join-Path $p $_)) })
    } 'It needs all merged DBCs (about 70), not only the ones changed last.'
    if ((Get-CoaAuraCount (Join-Path $dbcDir 'Spell.dbc')) -eq 0) {
        throw "$dbcDir holds the client's Spell.dbc (made by aurafix.py). The server needs the one from before that step."
    }
    $itemsDir = Read-Path 'COA_ITEMS' 'Folder with the server''s Item.dbc and ItemDisplayInfo.dbc (itempatch.py)' {
        param($p) (Test-Path -LiteralPath (Join-Path $p 'Item.dbc')) -and (Test-Path -LiteralPath (Join-Path $p 'ItemDisplayInfo.dbc'))
    } 'It needs Item.dbc and ItemDisplayInfo.dbc.'
    $worldSql = Read-Path 'COA_WORLD_SQL' 'Path of coa_world_import.sql (worldimport.py)' {
        param($p) (Test-Path -LiteralPath $p -PathType Leaf) -and $p -like '*.sql'
    } 'Give the path of the .sql file.'
    $patchDir = Read-Path 'COA_PATCHES' "Folder with $($PatchNames -join ', ') (such as the Data folder of the client you tested with)" {
        param($p) -not @($PatchNames | Where-Object { -not (Test-Path -LiteralPath (Join-Path $p "$_.mpq")) })
    } "It needs all of: $($PatchNames -join ', ') (.mpq)."
    $addonOk = { param($p) (Test-Path -LiteralPath (Join-Path $p 'SquidBotsLite.toc')) -and (Test-Path -LiteralPath (Join-Path $p 'LICENSE')) }
    $addonDir = Join-Path (Split-Path (Resolve-Path -LiteralPath $patchDir).ProviderPath) 'Interface\AddOns\SquidBotsLite'  # that client's
    if ($env:COA_ADDON -or -not (& $addonOk $addonDir)) {
        $addonDir = Read-Path 'COA_ADDON' 'Folder of the SquidBots addon (Interface\AddOns\SquidBotsLite)' $addonOk 'It needs SquidBotsLite.toc and LICENSE.'
    }
    $framesOk = { param($p) $toc = Join-Path $p 'CompactRaidFrame.toc'; (Test-Path -LiteralPath $toc) -and [IO.File]::ReadAllText($toc) -match '(?m)^## Version: \S+-CoA\d' }
    $framesDir = Join-Path (Split-Path (Resolve-Path -LiteralPath $patchDir).ProviderPath) 'Interface\AddOns\CompactRaidFrame'  # that client's
    if ($env:COA_RAIDFRAMES -or -not (& $framesOk $framesDir)) {
        $framesDir = Read-Path 'COA_RAIDFRAMES' 'Folder of the raid frames addon (CompactRaidFrame, from tools\raid-frames\adapt.py)' $framesOk 'It needs CompactRaidFrame.toc with a version that ends in -CoA and a number.'
    }
    $fixesDir = Read-Path 'COA_FIXES' 'Folder with the corrected addon files (output of tools\addon-fixes\fix_addons.py)' {
        param($p) Test-Path -LiteralPath (Join-Path $p 'replaces.json')
    } 'It needs replaces.json.'
    $outRoot = Read-Path 'COA_OUT' 'Output folder for the package' { param($p) Test-Path -LiteralPath $p -PathType Container } 'That folder does not exist.'

    # 3. Lay out the package.
    $name = "FTA-CoA-Classes-$version"
    $pkg = Join-Path $outRoot $name
    if (Test-Path -LiteralPath $pkg) { throw "$pkg exists already; remove it or pick another folder." }
    Say "Building $pkg"
    $server = Join-Path $pkg 'server'
    New-Item -ItemType Directory -Force $server | Out-Null
    $wanted = @(Get-ChildItem -LiteralPath $bins -File | Where-Object { $_.Extension -in '.exe', '.dll' })
    $wanted += @(Get-ChildItem -LiteralPath (Join-Path $bins 'configs') -Recurse -File | Where-Object { $_.Name -like '*.conf.dist' })
    foreach ($f in $wanted) {
        if ($later -and $f.Name -in 'worldserver.exe', 'authserver.exe') { continue }
        $dst = Join-Path $server $f.FullName.Substring($bins.Length + 1)
        New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
        Copy-Item -LiteralPath $f.FullName $dst
    }
    Say 'Downloading the playerbots SQL, the database scripts and the current config defaults...'
    $fetch = [ordered]@{ 'apply-playerbots-sql.bat' = "$Raw/FTA-Build/main/tools/apply-playerbots-sql.bat"
                         'fix-playerbots-db-access.bat' = "$Raw/FTA-Build/main/tools/fix-playerbots-db-access.bat" }
    if ($later) {  # the .exe files will be newer than the release the rest comes from
        $fetch['configs\worldserver.conf.dist'] = "$Raw/AzerothCore_FTA/main/src/server/apps/worldserver/worldserver.conf.dist"
        $fetch['configs\modules\mod_coa_classes.conf.dist'] = "$Raw/COA-classes-FTA/main/conf/mod_coa_classes.conf.dist"
        $fetch['configs\modules\mod-10-man-world.conf.dist'] = "$Raw/mod-10-man-world/master/conf/mod-10-man-world.conf.dist"
        $fetch['configs\modules\playerbots.conf.dist'] = "$Raw/mod-playerbots-COAFTA/$BotsBranch/conf/playerbots.conf.dist"
    }
    foreach ($rel in $fetch.Keys) { Invoke-WebRequest $fetch[$rel] -OutFile (Join-Path $server $rel) -UseBasicParsing -Headers $Agent }
    $botsZip = Join-Path $tmp 'playerbots.zip'
    Invoke-WebRequest "https://github.com/$BotsRepo/archive/refs/heads/$BotsBranch.zip" -OutFile $botsZip -UseBasicParsing -Headers $Agent
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::OpenRead($botsZip)
    try {
        foreach ($e in $archive.Entries) {
            if ($e.FullName -notmatch '^[^/]+/data/sql/((?:playerbots/(?:base|updates|custom)|world/(?:base|updates)|characters/(?:base|updates))/[^/]+\.sql)$') { continue }
            $dst = Join-Path $pkg ('sql\playerbots\' + $Matches[1].Replace('/', '\'))
            New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
            [IO.Compression.ZipFileExtensions]::ExtractToFile($e, $dst)
        }
    } finally { $archive.Dispose() }

    $dbc = Join-Path $pkg 'dbc'
    New-Item -ItemType Directory -Force $dbc | Out-Null
    Copy-Item (Join-Path $dbcDir '*.dbc') $dbc
    foreach ($t in 'Item.dbc', 'ItemDisplayInfo.dbc') { Copy-Item -LiteralPath (Join-Path $itemsDir $t) $dbc -Force }
    $sql = Join-Path $pkg 'sql\world'
    New-Item -ItemType Directory -Force $sql | Out-Null
    Copy-Item -LiteralPath $worldSql (Join-Path $sql 'coa_world_import.sql')
    # Runs after the import (the installer goes by name) and replaces its older buff rules.
    Invoke-WebRequest "$Raw/COA-classes-FTA/main/sql/coa_world_rules.sql" -OutFile (Join-Path $sql 'coa_world_rules.sql') -UseBasicParsing -Headers $Agent
    $clientData = Join-Path $pkg 'client\Data'
    New-Item -ItemType Directory -Force $clientData | Out-Null
    foreach ($p in $PatchNames) { Copy-Item -LiteralPath (Join-Path $patchDir "$p.mpq") (Join-Path $clientData "$p.mpq") }
    $addons = Join-Path $pkg 'client\Interface\AddOns'
    New-Item -ItemType Directory -Force $addons | Out-Null
    Copy-Item -LiteralPath $addonDir (Join-Path $addons 'SquidBotsLite') -Recurse
    Copy-Item -LiteralPath $framesDir (Join-Path $addons 'CompactRaidFrame') -Recurse
    Copy-Item -LiteralPath $fixesDir (Join-Path $pkg 'client-fixes') -Recurse
    Copy-Item -LiteralPath (Join-Path $Tools 'install.bat') $pkg
    Copy-Item -LiteralPath (Join-Path $Tools 'clean-client.bat') $pkg
    Copy-Item -LiteralPath (Join-Path $Tools 'README.txt') $pkg
    # GitHub serves text files with Unix line ends, which cmd.exe can misread.
    foreach ($f in @(Get-ChildItem -LiteralPath $pkg -File) + @(Get-ChildItem -LiteralPath $server -Filter *.bat)) {
        $text = [IO.File]::ReadAllText($f.FullName)
        [IO.File]::WriteAllText($f.FullName, ($text -replace "`r?`n", "`r`n"), (New-Object Text.UTF8Encoding $false))
    }

    $files = foreach ($f in Get-ChildItem -LiteralPath $pkg -Recurse -File) {
        $rel = $f.FullName.Substring($pkg.Length + 1)
        if ($rel -in 'install.bat', 'clean-client.bat', 'README.txt') { continue }
        [ordered]@{ path = $rel; sha1 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA1).Hash.ToLower() }
    }
    [ordered]@{ name = 'FTA CoA classes'; version = $version; created = (Get-Date -Format 's'); build = $BinsAsset; files = @($files) } |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $pkg 'package.json') -Encoding UTF8

    if ($later) {
        Say ("Done: {0} ({1} files)" -f $pkg, @($files).Count) 'Green'
        Say 'Still to do: copy worldserver.exe and authserver.exe into its server folder.' 'Yellow'
    } else {
        Say 'Zipping...'
        Compress-Archive -Path $pkg -DestinationPath "$pkg.zip"
        Say ("Done: {0}.zip ({1:N0} MB, {2} files)" -f $pkg, ((Get-Item "$pkg.zip").Length / 1MB), @($files).Count) 'Green'
    }
} catch {
    Say ('Stopped: ' + $_.Exception.Message) 'Red'
    exit 1
} finally {
    if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Recurse -Force }
}
