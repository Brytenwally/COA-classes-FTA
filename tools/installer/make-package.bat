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
#   server\      the Windows server build from FTA-Build (a release, or a zip
#                you give): worldserver.exe, authserver.exe, DLLs, *.conf.dist
#   dbc\         the merged DBCs (dbcmerge.py) and the starter gear's Item
#                tables (itempatch.py)
#   sql\world\   coa_world_import.sql (worldimport.py)
#   client\Data\ patch-J (DBCs), patch-K (class art), patch-L (character
#                creation screen), patch-N (starter gear)
#   install.bat, README.txt, package.json (version and SHA-1 of each file)
#
#  The DBCs, MPQs and SQL are built on your PC from your game data (see
#  tools/dbc-merge/README.md); they are never part of the repository.
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
$Tools = $env:COA_TOOLS.TrimEnd('\')
$BuildRepo = 'Brytenwally/FTA-Build'
$BinsAsset = 'FTA-server-windows-x64.zip'

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Read-Path($prompt, [scriptblock]$ok, $hint) {
    while ($true) {
        $p = (Read-Host $prompt).Trim().Trim('"').TrimEnd('\')
        if ($p -and (& $ok $p)) { return $p }
        Say "  $hint" 'Yellow'
    }
}

try {
    # 1. Server build.
    $zip = (Read-Host "Server build zip ($BinsAsset), or Enter for the latest release of $BuildRepo").Trim().Trim('"')
    $version = $null
    $tmp = Join-Path ([IO.Path]::GetTempPath()) ("coa-package-" + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory $tmp | Out-Null
    if (-not $zip) {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $release = Invoke-RestMethod "https://api.github.com/repos/$BuildRepo/releases/latest" -Headers @{ 'User-Agent' = 'coa-package' }
        $asset = $release.assets | Where-Object { $_.name -eq $BinsAsset } | Select-Object -First 1
        if (-not $asset) { throw "Release $($release.tag_name) has no $BinsAsset." }
        $zip = Join-Path $tmp $BinsAsset
        Say "Downloading $BinsAsset of release $($release.tag_name)..."
        Invoke-WebRequest $asset.browser_download_url -OutFile $zip -UseBasicParsing -Headers @{ 'User-Agent' = 'coa-package' }
        $version = $release.tag_name
    } elseif (-not (Test-Path -LiteralPath $zip)) { throw "Not found: $zip" }
    $bins = Join-Path $tmp 'bins'
    Expand-Archive -LiteralPath $zip -DestinationPath $bins
    if (-not (Test-Path (Join-Path $bins 'worldserver.exe'))) { throw 'The zip has no worldserver.exe at its top.' }
    if (-not $version) { $version = 'local-' + (Get-Date -Format 'yyyyMMdd') }

    # 2. Merge output.
    $merge = Read-Path 'Merge output folder (with dbc\, items_dbc\, world\ and client\)' {
        param($p) -not @('dbc\Spell.dbc', 'items_dbc\Item.dbc', 'world\coa_world_import.sql' |
            Where-Object { -not (Test-Path -LiteralPath (Join-Path $p $_)) })
    } 'It needs dbc\Spell.dbc, items_dbc\Item.dbc and world\coa_world_import.sql (dbcmerge, itempatch, worldimport).'
    $patches = [ordered]@{}
    foreach ($name in 'patch-J', 'patch-K', 'patch-L', 'patch-N') {
        $p = Join-Path $merge "client\$name.mpq"
        if (-not (Test-Path -LiteralPath $p)) {
            $p = Read-Path "Where is $name.mpq?" { param($x) (Test-Path -LiteralPath $x -PathType Leaf) -and $x -like '*.mpq' } 'Give the path of the .mpq file.'
        }
        $patches[$name] = $p
    }
    $outRoot = Read-Path 'Output folder for the package' { param($p) Test-Path -LiteralPath $p -PathType Container } 'That folder does not exist.'

    # 3. Lay out the package.
    $name = "FTA-CoA-Classes-$version"
    $pkg = Join-Path $outRoot $name
    if (Test-Path -LiteralPath $pkg) { throw "$pkg exists already; remove it or pick another folder." }
    Say "Building $pkg"
    $server = Join-Path $pkg 'server'
    New-Item -ItemType Directory -Force $server | Out-Null
    foreach ($f in Get-ChildItem -LiteralPath $bins -Recurse -File) {
        $rel = $f.FullName.Substring($bins.Length + 1)
        # Left out: the SQL sources (the repack has its own), notes and debug files, and real configs.
        if ($rel -like 'source\*' -or $rel -like '*.pdb' -or $rel -eq 'README.txt' -or $rel -match '\.conf$') { continue }
        $dst = Join-Path $server $rel
        New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
        Copy-Item -LiteralPath $f.FullName $dst
    }
    $dbc = Join-Path $pkg 'dbc'
    New-Item -ItemType Directory -Force $dbc | Out-Null
    Copy-Item (Join-Path $merge 'dbc\*.dbc') $dbc
    Copy-Item (Join-Path $merge 'items_dbc\*.dbc') $dbc -Force
    $sql = Join-Path $pkg 'sql\world'
    New-Item -ItemType Directory -Force $sql | Out-Null
    Copy-Item (Join-Path $merge 'world\coa_world_import.sql') $sql
    $clientData = Join-Path $pkg 'client\Data'
    New-Item -ItemType Directory -Force $clientData | Out-Null
    foreach ($p in $patches.GetEnumerator()) { Copy-Item -LiteralPath $p.Value (Join-Path $clientData "$($p.Key).mpq") }
    Copy-Item -LiteralPath (Join-Path $Tools 'install.bat') $pkg
    Copy-Item -LiteralPath (Join-Path $Tools 'README.txt') $pkg

    $files = foreach ($f in Get-ChildItem -LiteralPath $pkg -Recurse -File) {
        $rel = $f.FullName.Substring($pkg.Length + 1)
        if ($rel -in 'install.bat', 'README.txt') { continue }
        [ordered]@{ path = $rel; sha1 = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA1).Hash.ToLower() }
    }
    [ordered]@{ name = 'FTA CoA classes'; version = $version; created = (Get-Date -Format 's'); files = @($files) } |
        ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $pkg 'package.json') -Encoding UTF8

    Say 'Zipping...'
    Compress-Archive -Path $pkg -DestinationPath "$pkg.zip"
    Say ("Done: {0}.zip ({1:N0} MB, {2} files)" -f $pkg, ((Get-Item "$pkg.zip").Length / 1MB), @($files).Count) 'Green'
} catch {
    Say ('Stopped: ' + $_.Exception.Message) 'Red'
    exit 1
} finally {
    if ($tmp -and (Test-Path -LiteralPath $tmp)) { Remove-Item -LiteralPath $tmp -Recurse -Force }
}
