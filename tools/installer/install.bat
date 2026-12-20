<# : batch launcher - cmd runs the next lines, PowerShell runs everything after the comment end
@echo off
setlocal
title CoA classes for From The Ashes - installer
set "COA_PKG=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -Command "iex ([IO.File]::ReadAllText('%~f0'))"
set "RC=%ERRORLEVEL%"
echo.
pause
exit /b %RC%
#>

# ---------------------------------------------------------------------------
#  Installs the Conquest of Azeroth classes (12-32) into an existing
#  From The Ashes repack and its client, or reverts an earlier install.
#
#  Install:
#   - world database: the classes' rows (character creation, trainers,
#     spells, pets, starter items). The tables it changes are dumped first.
#   - server folder: worldserver.exe, authserver.exe and their DLLs, the
#     *.conf.dist files, and the merged DBCs (into DataDir\dbc).
#   - configs: no *.conf file is replaced. Options the new server knows and
#     a .conf lacks are added at its end, between BEGIN/END marker lines.
#     A module .conf that does not exist yet is made from its .conf.dist.
#   - client folder: the client patches (Data\patch-*.mpq), Wow-CoA.exe
#     (a copy of Wow.exe that can show more than 10 classes; Wow.exe itself
#     is never changed), and the old Cache folder is moved to the backup.
#
#  Every file it replaces is copied to <server>\CoA-classes-backup\<time>
#  first, with a list of what it did (manifest.json). Revert reads that list,
#  puts every file back, deletes the files it added, removes the config
#  blocks and restores the database tables from the dump.
#
#  The database password is read from worldserver.conf and only written to a
#  temporary option file for mysql, which is deleted at once.
# ---------------------------------------------------------------------------

$ErrorActionPreference = 'Stop'
$Pkg = $env:COA_PKG.TrimEnd('\')
$Utf8 = New-Object Text.UTF8Encoding $false
$BackupDirName = 'CoA-classes-backup'
$WowSha1 = '6c4ddbcb61d044882340e36234d1f040756be8f1'
# Wow.exe 3.3.5a (12340): the class picker of the character creation screen
# has room for 10 classes; these edits give it 31 (see exepatch.py).
$WowEdits = @(
    @{ Va = 0x4E0F53; Old = '83ec28';   New = '83ec7c' },
    @{ Va = 0x4E0F8B; Old = '894cb5d8'; New = '894cb584' },
    @{ Va = 0x4E0FA0; Old = '8b4485d8'; New = '8b448584' },
    @{ Va = 0x4E0FC0; Old = '8b4485d8'; New = '8b448584' }
)

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }
function Fail($text) { throw $text }

function Read-Folder($prompt, [string[]]$mustHave) {
    while ($true) {
        $p = (Read-Host $prompt).Trim().Trim('"').TrimEnd('\')
        if (-not $p) { continue }
        $missing = @($mustHave | Where-Object { -not (Test-Path -LiteralPath (Join-Path $p $_)) })
        if (-not $missing) { return (Resolve-Path -LiteralPath $p).Path }
        Say ("  Not found in that folder: " + ($missing -join ', ')) 'Yellow'
    }
}

function Get-Sha1($path) {
    (Get-FileHash -LiteralPath $path -Algorithm SHA1).Hash.ToLower()
}

# ---------------------------------------------------------------- configs
function Get-ConfValue($file, $key) {
    $value = $null
    foreach ($line in [IO.File]::ReadAllLines($file)) {
        if ($line -match ('^\s*' + [regex]::Escape($key) + '\s*=\s*(.*?)\s*$')) { $value = $Matches[1].Trim('"') }
    }
    return $value
}

function Get-ConfKeys($lines) {
    $keys = @{}
    foreach ($line in $lines) {
        if ($line -match '^\s*([A-Za-z][\w\.\-]*)\s*=') { $keys[$Matches[1]] = $true }
    }
    return $keys
}

# Appends the options of $dist that $conf lacks, each with its comment block from the .dist.
function Add-MissingOptions($conf, $dist, $stamp) {
    $confText = [IO.File]::ReadAllText($conf)
    $have = Get-ConfKeys ($confText -split "`r?`n")
    $distLines = [IO.File]::ReadAllLines($dist)
    $out = New-Object Collections.Generic.List[string]
    $added = 0
    $shown = @{}  # comment blocks already copied (one block can describe several options)
    for ($i = 0; $i -lt $distLines.Count; $i++) {
        if ($distLines[$i] -notmatch '^\s*([A-Za-z][\w\.\-]*)\s*=') { continue }
        if ($have.ContainsKey($Matches[1])) { continue }
        $have[$Matches[1]] = $true
        # The option's notes: the '#' lines above it, past blank lines and the options of its group.
        $k = $i - 1
        while ($k -ge 0 -and $distLines[$k] -notmatch '^\s*#') { $k-- }
        $end = $k
        while ($k -ge 0 -and $distLines[$k] -match '^\s*#') { $k-- }
        $start = $k + 1
        $out.Add('')
        if ($end -ge 0 -and ($i - $end) -le 12 -and ($end - $start) -lt 60 -and -not $shown.ContainsKey($start)) {
            $shown[$start] = $true
            for ($j = $start; $j -le $end; $j++) { $out.Add($distLines[$j]) }
        }
        $out.Add($distLines[$i])
        $added++
    }
    if (-not $added) { return 0 }
    $nl = if ($confText -match "`r`n") { "`r`n" } else { "`n" }
    $block = @('', "# BEGIN CoA classes installer $stamp",
               '# Options the new server knows that this file did not have, with their defaults.',
               '# Revert (install.bat) removes everything up to the END line.') + $out + @("# END CoA classes installer $stamp")
    $text = ($block -join $nl) + $nl
    if (-not $confText.EndsWith("`n")) { $text = $nl + $text }
    [IO.File]::AppendAllText($conf, $text, $Utf8)
    return $added
}

function Remove-OptionBlock($conf, $stamp) {
    if (-not (Test-Path -LiteralPath $conf)) { return $false }
    $text = [IO.File]::ReadAllText($conf)
    $pattern = '(\r?\n)?# BEGIN CoA classes installer ' + [regex]::Escape($stamp) + '[\s\S]*?# END CoA classes installer ' + [regex]::Escape($stamp) + '\r?\n?'
    $new = [regex]::Replace($text, $pattern, '')
    if ($new -eq $text) { return $false }
    [IO.File]::WriteAllText($conf, $new, $Utf8)
    return $true
}

# ---------------------------------------------------------------- MySQL
function Get-Db($serverDir) {
    $conf = Join-Path $serverDir 'configs\worldserver.conf'
    $info = Get-ConfValue $conf 'WorldDatabaseInfo'
    if (-not $info) { Fail "No WorldDatabaseInfo in $conf" }
    $p = $info.Split(';')
    $bin = Join-Path $serverDir 'mysql\bin'
    $mysql = Join-Path $bin 'mysql.exe'
    $dump = Join-Path $bin 'mysqldump.exe'
    if (-not (Test-Path -LiteralPath $mysql)) {
        $mysql = (Get-Command mysql.exe -ErrorAction SilentlyContinue).Source
        $dump = (Get-Command mysqldump.exe -ErrorAction SilentlyContinue).Source
    }
    if (-not $mysql -or -not $dump) { Fail 'mysql.exe / mysqldump.exe not found (neither in <server>\mysql\bin nor on PATH).' }
    return @{ Host = $p[0]; Port = $p[1]; User = $p[2]; Pass = $p[3]; Name = $p[4]; Mysql = $mysql; Dump = $dump }
}

function Invoke-Db($db, $exe, [string[]]$arguments, $stdin, $stdout) {
    $cnf = [IO.Path]::GetTempFileName()
    $err = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($cnf, "[client]`r`nhost=$($db.Host)`r`nport=$($db.Port)`r`nuser=$($db.User)`r`npassword=$($db.Pass)`r`n", $Utf8)
        $all = @("--defaults-extra-file=`"$cnf`"") + $arguments
        $sp = @{ FilePath = $exe; ArgumentList = $all; NoNewWindow = $true; Wait = $true; PassThru = $true; RedirectStandardError = $err }
        if ($stdin) { $sp.RedirectStandardInput = $stdin }
        if ($stdout) { $sp.RedirectStandardOutput = $stdout }
        $proc = Start-Process @sp
        if ($proc.ExitCode -ne 0) { Fail ("MySQL error: " + [IO.File]::ReadAllText($err).Trim()) }
    } finally {
        Remove-Item -LiteralPath $cnf, $err -Force -ErrorAction SilentlyContinue
    }
}

# ---------------------------------------------------------------- Wow.exe
function ConvertFrom-Hex([string]$hex) {
    $bytes = New-Object byte[] ($hex.Length / 2)
    for ($i = 0; $i -lt $bytes.Length; $i++) { $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16) }
    return ,$bytes
}

function New-PatchedWow($source, $target) {
    $data = [IO.File]::ReadAllBytes($source)
    $pe = [BitConverter]::ToInt32($data, 0x3C)
    $sections = [BitConverter]::ToUInt16($data, $pe + 6)
    $optional = [BitConverter]::ToUInt16($data, $pe + 20)
    $base = [BitConverter]::ToUInt32($data, $pe + 24 + 28)
    foreach ($e in $WowEdits) {
        $offset = -1
        for ($i = 0; $i -lt $sections; $i++) {
            $o = $pe + 24 + $optional + $i * 40
            $va = [BitConverter]::ToUInt32($data, $o + 12)
            $size = [BitConverter]::ToUInt32($data, $o + 16)
            $raw = [BitConverter]::ToUInt32($data, $o + 20)
            if ($e.Va -ge $base + $va -and $e.Va -lt $base + $va + $size) { $offset = $raw + $e.Va - $base - $va }
        }
        if ($offset -lt 0) { Fail 'Wow.exe: address not in any section' }
        $old = ConvertFrom-Hex $e.Old
        $new = ConvertFrom-Hex $e.New
        for ($k = 0; $k -lt $old.Length; $k++) {
            if ($data[$offset + $k] -ne $old[$k]) { Fail 'Wow.exe: unexpected bytes, not patched' }
            $data[$offset + $k] = $new[$k]
        }
    }
    [IO.File]::WriteAllBytes($target, $data)
}

# ---------------------------------------------------------------- backup log
$script:Manifest = $null
$script:ManifestPath = $null
$script:BackupDir = $null

function Save-Manifest { $script:Manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $script:ManifestPath -Encoding UTF8 }

function Add-Entry($entry) { $script:Manifest.entries += , $entry; Save-Manifest }

# Copies a package file to $root\$rel, keeping what was there in the backup.
function Install-File($src, $rootName, $root, $rel) {
    $dst = Join-Path $root $rel
    $action = 'created'
    if (Test-Path -LiteralPath $dst) {
        if ((Get-Sha1 $src) -eq (Get-Sha1 $dst)) { return }
        $bak = Join-Path $script:BackupDir (Join-Path $rootName $rel)
        New-Item -ItemType Directory -Force (Split-Path $bak) | Out-Null
        Copy-Item -LiteralPath $dst $bak -Force
        $action = 'replaced'
    } else {
        New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
    }
    Add-Entry ([ordered]@{ kind = 'file'; action = $action; root = $rootName; path = $rel })
    Copy-Item -LiteralPath $src $dst -Force
}

function Test-Running($serverDir, $clientDir) {
    $busy = @(Get-Process -ErrorAction SilentlyContinue | Where-Object {
        $_.Path -and (($serverDir -and $_.Path.StartsWith($serverDir + '\', 'OrdinalIgnoreCase') -and $_.ProcessName -match '^(worldserver|authserver)$') -or
                      ($clientDir -and $_.Path.StartsWith($clientDir + '\', 'OrdinalIgnoreCase'))) })
    if ($busy) {
        Say ('Close these first: ' + (($busy | ForEach-Object { $_.ProcessName }) -join ', ')) 'Yellow'
        Say '(MySQL must keep running.)' 'Yellow'
        return $true
    }
    return $false
}

function Get-DataDir($serverDir) {
    $d = Get-ConfValue (Join-Path $serverDir 'configs\worldserver.conf') 'DataDir'
    if (-not $d) { $d = '.' }
    if (-not [IO.Path]::IsPathRooted($d)) { $d = Join-Path $serverDir $d }
    return [IO.Path]::GetFullPath($d)
}

# ======================================================================== install
function Install {
    $info = Get-Content -LiteralPath (Join-Path $Pkg 'package.json') -Raw | ConvertFrom-Json
    Say "Package: $($info.name) $($info.version)" 'Cyan'
    Say 'Checking the package files...'
    $bad = @()
    foreach ($f in $info.files) {
        $p = Join-Path $Pkg $f.path
        if (-not (Test-Path -LiteralPath $p) -or (Get-Sha1 $p) -ne $f.sha1) { $bad += $f.path }
    }
    if ($bad) { Fail ("The package is incomplete or damaged: " + ($bad[0..([Math]::Min(9, $bad.Count - 1))] -join ', ')) }

    $server = Read-Folder 'Server folder (the one with worldserver.exe)' @('worldserver.exe', 'configs\worldserver.conf')
    $client = Read-Folder 'Client folder (the one with Wow.exe)' @('Wow.exe', 'Data')
    while (Test-Running $server $client) { Read-Host 'Press Enter when they are closed' | Out-Null }

    $earlier = @(Get-ChildItem -LiteralPath (Join-Path $server $BackupDirName) -Filter manifest.json -Recurse -ErrorAction SilentlyContinue |
        Where-Object { -not (Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json).reverted })
    if ($earlier) {
        Say "An earlier install was not reverted. Installing again makes a new backup of the current state;" 'Yellow'
        Say "to go back to the original files later, revert the newest install first, then the older ones." 'Yellow'
        if ((Read-Host 'Continue? (y/n)') -ne 'y') { return }
    }

    $db = Get-Db $server
    $dataDir = Get-DataDir $server
    $wowOk = (Get-Sha1 (Join-Path $client 'Wow.exe')) -eq $WowSha1
    Say ''
    Say "Server:   $server"
    Say "DataDir:  $dataDir"
    Say "Client:   $client"
    Say "Database: $($db.Name) on $($db.Host):$($db.Port)"
    if (-not $wowOk) { Say 'Wow.exe is not the 3.3.5a (12340) build this patch knows: Wow-CoA.exe will not be made.' 'Yellow' }
    if ((Read-Host 'Install? (y/n)') -ne 'y') { return }

    Say 'Checking the database connection...'
    Invoke-Db $db $db.Mysql @('-e', '"SELECT 1"', $db.Name) $null $null

    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $script:BackupDir = Join-Path $server "$BackupDirName\$stamp"
    New-Item -ItemType Directory -Force $script:BackupDir | Out-Null
    $script:ManifestPath = Join-Path $script:BackupDir 'manifest.json'
    $script:Manifest = [ordered]@{ package = "$($info.name) $($info.version)"; stamp = $stamp; server = $server
                                   client = $client; dataDir = $dataDir; reverted = $false; entries = @() }
    Save-Manifest
    Say "Backup folder: $script:BackupDir" 'Cyan'

    # 1. Database: dump every table the SQL changes, then apply it.
    $sqlFiles = @(Get-ChildItem -LiteralPath (Join-Path $Pkg 'sql\world') -Filter *.sql | Sort-Object Name)
    $tables = @{}
    foreach ($f in $sqlFiles) {
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($f.FullName), '(?m)^(?:DELETE FROM|ALTER TABLE|INSERT INTO) `(\w+)`')) { $tables[$m.Groups[1].Value] = $true }
    }
    $dumpFile = Join-Path $script:BackupDir 'world_tables.sql'
    Say "Backing up $($tables.Count) world tables..."
    Invoke-Db $db $db.Dump (@('--single-transaction', '--default-character-set=utf8mb4', $db.Name) + @($tables.Keys | Sort-Object)) $null $dumpFile
    Add-Entry ([ordered]@{ kind = 'database'; database = $db.Name; dump = 'world_tables.sql' })
    foreach ($f in $sqlFiles) {
        Say "Applying $($f.Name)..."
        Invoke-Db $db $db.Mysql @('--default-character-set=utf8mb4', $db.Name) $f.FullName $null
    }

    # 2. Server files and DBCs.
    $serverPkg = Join-Path $Pkg 'server'
    $files = @(Get-ChildItem -LiteralPath $serverPkg -Recurse -File)
    Say "Copying $($files.Count) server files..."
    foreach ($f in $files) {
        $rel = $f.FullName.Substring($serverPkg.Length + 1)
        if ($rel -match '\.conf$') { continue }
        Install-File $f.FullName 'server' $server $rel
    }
    $dbcPkg = Join-Path $Pkg 'dbc'
    $dbcs = @(Get-ChildItem -LiteralPath $dbcPkg -Filter *.dbc)
    Say "Copying $($dbcs.Count) DBC files into $dataDir\dbc..."
    foreach ($f in $dbcs) { Install-File $f.FullName 'datadir' $dataDir (Join-Path 'dbc' $f.Name) }

    # 3. Configs: add what is missing, replace nothing.
    foreach ($dist in @(Get-ChildItem -LiteralPath (Join-Path $server 'configs') -Filter *.conf.dist -Recurse)) {
        $conf = $dist.FullName.Substring(0, $dist.FullName.Length - 5)
        $rel = $conf.Substring($server.Length + 1)
        if (-not (Test-Path -LiteralPath (Join-Path $serverPkg ($rel + '.dist')))) { continue }  # not one of ours
        if (-not (Test-Path -LiteralPath $conf)) {
            Copy-Item -LiteralPath $dist.FullName $conf
            Add-Entry ([ordered]@{ kind = 'file'; action = 'created'; root = 'server'; path = $rel })
            Say "  made $rel from its .dist"
            continue
        }
        $bak = Join-Path $script:BackupDir (Join-Path 'server' $rel)
        New-Item -ItemType Directory -Force (Split-Path $bak) | Out-Null
        Copy-Item -LiteralPath $conf $bak -Force
        $n = Add-MissingOptions $conf $dist.FullName $stamp
        if ($n) {
            Add-Entry ([ordered]@{ kind = 'conf'; path = $rel; stamp = $stamp; added = $n })
            Say "  $rel`: $n options added"
        }
    }

    # 4. Client.
    $clientPkg = Join-Path $Pkg 'client'
    foreach ($f in @(Get-ChildItem -LiteralPath $clientPkg -Recurse -File)) {
        $rel = $f.FullName.Substring($clientPkg.Length + 1)
        Say "  client: $rel"
        Install-File $f.FullName 'client' $client $rel
    }
    if ($wowOk) {
        $tmp = Join-Path $script:BackupDir 'Wow-CoA.exe.new'
        New-PatchedWow (Join-Path $client 'Wow.exe') $tmp
        Install-File $tmp 'client' $client 'Wow-CoA.exe'
        Remove-Item -LiteralPath $tmp
        Say '  client: Wow-CoA.exe'
    }
    $cache = Join-Path $client 'Cache'
    if (Test-Path -LiteralPath $cache) {
        Move-Item -LiteralPath $cache (Join-Path $script:BackupDir 'client-Cache')
        Add-Entry ([ordered]@{ kind = 'cache'; path = 'Cache'; backup = 'client-Cache' })
        Say '  client: old Cache moved to the backup (the client makes a new one)'
    }

    Say ''
    Say 'Installed.' 'Green'
    Say '- Start MySQL (if stopped), authserver and worldserver as usual.'
    Say '- Play with Wow-CoA.exe; the original Wow.exe cannot show the new classes.'
    $pb = Get-ConfValue (Join-Path $server 'configs\modules\playerbots.conf') 'PlayerbotsDatabaseInfo'
    if ($pb) {
        $pbName = $pb.Split(';')[4]
        $tmpOut = [IO.Path]::GetTempFileName()
        try {
            Invoke-Db $db $db.Mysql @('-N', '-e', "`"SHOW DATABASES LIKE '$pbName'`"") $null $tmpOut
            if (-not ([IO.File]::ReadAllText($tmpOut).Trim())) {
                Say "- The playerbots database ($pbName) does not exist yet: run apply-playerbots-sql.bat in the server folder." 'Yellow'
            }
        } finally { Remove-Item -LiteralPath $tmpOut -Force -ErrorAction SilentlyContinue }
    }
    Say "- To undo everything: run install.bat again and choose Revert. Keep the folder $BackupDirName."
}

# ======================================================================== revert
function Revert {
    $server = Read-Folder 'Server folder (the one with worldserver.exe)' @('worldserver.exe', $BackupDirName)
    $list = @(Get-ChildItem -LiteralPath (Join-Path $server $BackupDirName) -Filter manifest.json -Recurse |
        ForEach-Object { $m = Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json; $m | Add-Member dir $_.DirectoryName -PassThru } |
        Where-Object { -not $_.reverted } | Sort-Object stamp -Descending)
    if (-not $list) { Say 'No install to revert.'; return }
    for ($i = 0; $i -lt $list.Count; $i++) { Say ("  [{0}] {1}  {2}" -f ($i + 1), $list[$i].stamp, $list[$i].package) }
    if ($list.Count -gt 1) { Say '  Revert the newest first (1).' 'Yellow' }
    $pick = Read-Host 'Which one? (number)'
    $m = $list[[int]$pick - 1]
    $client = $m.client
    while (Test-Running $server $client) { Read-Host 'Press Enter when they are closed' | Out-Null }
    if ((Read-Host "Revert the install of $($m.stamp)? (y/n)") -ne 'y') { return }

    $roots = @{ server = $m.server; client = $m.client; datadir = $m.dataDir }
    $entries = @($m.entries)
    [array]::Reverse($entries)
    foreach ($e in $entries) {
        switch ($e.kind) {
            'file' {
                $dst = Join-Path $roots[$e.root] $e.path
                if ($e.action -eq 'replaced') {
                    Copy-Item -LiteralPath (Join-Path $m.dir (Join-Path $e.root $e.path)) $dst -Force
                } elseif (Test-Path -LiteralPath $dst) {
                    Remove-Item -LiteralPath $dst -Force
                }
            }
            'conf' {
                if (-not (Remove-OptionBlock (Join-Path $m.server $e.path) $e.stamp)) {
                    Say "  $($e.path): its block was not found (left as it is)" 'Yellow'
                }
            }
            'cache' {
                $cache = Join-Path $client $e.path
                if (Test-Path -LiteralPath $cache) { Remove-Item -LiteralPath $cache -Recurse -Force }
                Move-Item -LiteralPath (Join-Path $m.dir $e.backup) $cache
            }
            'database' {
                Say "Restoring the world tables from $($e.dump)..."
                $db = Get-Db $m.server
                Invoke-Db $db $db.Mysql @('--default-character-set=utf8mb4', $e.database) (Join-Path $m.dir $e.dump) $null
            }
        }
    }
    $path = Join-Path $m.dir 'manifest.json'
    $raw = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    $raw.reverted = $true
    $raw | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $path -Encoding UTF8
    Say 'Reverted.' 'Green'
}

# ======================================================================== menu
try {
    Say 'CoA classes for From The Ashes' 'Cyan'
    Say '  [1] Install'
    Say '  [2] Revert an earlier install'
    switch (Read-Host 'Choose') {
        '1' { Install }
        '2' { Revert }
        default { Say 'Nothing done.' }
    }
} catch {
    Say ''
    Say ('Stopped: ' + $_.Exception.Message) 'Red'
    if ($script:ManifestPath) {
        Say "What was done so far is listed in $script:ManifestPath; Revert undoes it." 'Yellow'
    }
    exit 1
}
