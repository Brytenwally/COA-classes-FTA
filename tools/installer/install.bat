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
#   - playerbots: its database is made if missing and filled, and its world
#     and character tables are added (sql\playerbots, applied by the
#     bundled server\apply-playerbots-sql.bat).
#   - server folder: worldserver.exe, authserver.exe and their DLLs, the
#     *.conf.dist files, and the merged DBCs (into DataDir\dbc).
#   - configs: no *.conf file is replaced. Options the new server knows and
#     a .conf lacks are added at its end, between BEGIN/END marker lines.
#     A module .conf that does not exist yet is made from its .conf.dist.
#     A few options are then set in place (see $ConfValues): NPCBots off,
#     because playerbots take their role, playerbots' own SQL updater off,
#     because this installer applies that SQL, the bot pool on (offline bots
#     and arena teams) and level 70 as the highest level, as in FTA.
#   - client folder: the client patches (Data\patch-*.mpq), Wow-CoA.exe
#     (a copy of Wow.exe that can show more than 10 classes; Wow.exe itself
#     is never changed), the SquidBots addon and the raid frames (Interface\
#     AddOns\SquidBotsLite, CompactRaidFrame; a newer one is kept), and the
#     old Cache folder is moved to the backup. Two of FTA's addons (DBM-Core,
#     SpellChargeCooldowns) get a corrected file, if theirs is the known one.
#     clean-client.bat takes all but those corrections out of a client again.
#
#  Every file it replaces is copied to <server>\CoA-classes-backup\<time>
#  first, with a list of what it did (manifest.json). Revert reads that list,
#  puts every file back, deletes the files it added, removes the config
#  blocks, puts the options back and restores the world tables from the dump.
#  The accounts and characters are copied first too. Revert asks whether to
#  restore them, and the playerbots database with them; without that, all
#  three stay as they are (a server without playerbots ignores the last).
#  Installed more than once: Revert lists every backup, also those of older
#  versions of this installer, and undoes all installs back to the chosen one.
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

# Options set in place, after the missing ones were added.
$ConfValues = @(
    @{ File = 'configs\worldserver.conf'; Key = 'NpcBot.Enable'; Value = '0' },
    @{ File = 'configs\modules\playerbots.conf'; Key = 'Playerbots.Updates.EnableDatabases'; Value = '0' },
    # FTA's highest level is 70.
    @{ File = 'configs\worldserver.conf'; Key = 'MaxPlayerLevel'; Value = '70' },
    # Ordinary quests also count in a raid group.
    @{ File = 'configs\worldserver.conf'; Key = 'Quests.IgnoreRaid'; Value = '1' },
    # A full group in the queue of one battleground waits for a full group of the other side, by default 30 minutes.
    @{ File = 'configs\worldserver.conf'; Key = 'Battleground.PremadeGroupWaitForMatch'; Value = '5000' },
    @{ File = 'configs\modules\individualProgression.conf'; Key = 'IndividualProgression.BotAccountsMaxLevel'; Value = '70' }
)
# The random bots: how many play at once, the bot pool behind them, and the level 70 brackets.
$ConfValues += @(
    @('MinRandomBots', '75'), @('MaxRandomBots', '75'),
    @('RandomBotMaxLevel', '70'), @('ResetBotLevel.MaxLevel', '70'), @('RandomGearScoreLimit', '125'),
    @('BotPool.Size', '2000'), @('BotPool.MaxLevelPercent', '17'),
    @('BotPool.TankPercent', '20'), @('BotPool.HealerPercent', '20'),
    @('BotPool.KeepLevels', '1'), @('BotPool.BuildPerMinute', '30'),
    @('BotPool.OnDemand', '1'), @('BotPool.OnDemand.ExtraBots', '0'), @('BotPool.OnDemand.FillBattlegrounds', '1'),
    @('BotPool.ArenaTeams', '1'),
    @('RandomBotArenaTeamMinRating', '0'), @('RandomBotArenaTeamMaxRating', '2200'),
    @('RandomBotAutoJoinArenaBracket', '12'),
    @('RandomBotAutoJoinWSBrackets', '6'), @('RandomBotAutoJoinABBrackets', '5'),
    @('RandomBotAutoJoinAVBrackets', '1'), @('RandomBotAutoJoinEYBrackets', '1')
) | ForEach-Object { @{ File = 'configs\modules\playerbots.conf'; Key = "AiPlayerbot.$($_[0])"; Value = $_[1] } }
# 10 Man World is off as long as neither this file nor its .dist is on the server: only copied when wanted.
$TenManConf = 'configs\modules\mod-10-man-world.conf'
# Config files are read and written byte for byte, whatever their encoding.
$Bytes = [Text.Encoding]::GetEncoding(28591)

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
    # A last line without an end would swallow the block's first one. Revert then leaves that line end.
    if (-not $confText.EndsWith("`n")) { $text = $nl + $text }
    [IO.File]::AppendAllText($conf, $text, $Utf8)
    return $added
}

function Remove-OptionBlock($conf, $stamp) {
    if (-not (Test-Path -LiteralPath $conf)) { return $false }
    $text = [IO.File]::ReadAllText($conf, $Bytes)
    $pattern = '(\r?\n)?# BEGIN CoA classes installer ' + [regex]::Escape($stamp) + '[\s\S]*?# END CoA classes installer ' + [regex]::Escape($stamp) + '\r?\n?'
    $new = [regex]::Replace($text, $pattern, '')
    if ($new -eq $text) { return $false }
    [IO.File]::WriteAllText($conf, $new, $Bytes)
    return $true
}

# Sets an option where it stands (its last line counts, as in the server). Returns the old line, or $null
# when the option is not there or has the value already.
function Set-ConfValue($conf, $key, $value) {
    $text = [IO.File]::ReadAllText($conf, $Bytes)
    $found = [regex]::Matches($text, '(?m)^[ \t]*' + [regex]::Escape($key) + '[ \t]*=[ \t]*([^\r\n]*?)[ \t]*(?=\r?$)')
    if (-not $found.Count) { return $null }
    $last = $found[$found.Count - 1]
    if ($last.Groups[1].Value.Trim('"') -eq $value.Trim('"')) { return $null }
    $line = "$key = $value"
    [IO.File]::WriteAllText($conf, $text.Substring(0, $last.Index) + $line + $text.Substring($last.Index + $last.Length), $Bytes)
    return $last.Value
}

# Puts back a line that Set-ConfValue changed, if it is still as the installer left it.
function Restore-ConfValue($conf, $line, $old) {
    if (-not (Test-Path -LiteralPath $conf)) { return $false }
    $text = [IO.File]::ReadAllText($conf, $Bytes)
    $found = [regex]::Matches($text, '(?m)^' + [regex]::Escape($line) + '(?=\r?$)')
    if (-not $found.Count) { return $false }
    $last = $found[$found.Count - 1]
    [IO.File]::WriteAllText($conf, $text.Substring(0, $last.Index) + $old + $text.Substring($last.Index + $last.Length), $Bytes)
    return $true
}

# ---------------------------------------------------------------- MySQL
function Get-Db($serverDir) {
    $conf = Join-Path $serverDir 'configs\worldserver.conf'
    $info = Get-ConfValue $conf 'WorldDatabaseInfo'
    if (-not $info) { Fail "No WorldDatabaseInfo in $conf" }
    $p = $info.Split(';')
    $charInfo = Get-ConfValue $conf 'CharacterDatabaseInfo'
    $chars = if ($charInfo) { $charInfo.Split(';')[4] } else { 'acore_characters' }
    # Accounts on another MySQL server are left alone.
    $auth = $null
    $authInfo = Get-ConfValue $conf 'LoginDatabaseInfo'
    if ($authInfo) {
        $a = $authInfo.Split(';')
        if ($a[0] -eq $p[0] -and $a[1] -eq $p[1]) { $auth = $a[4] }
    }
    $bots = 'acore_playerbots'
    $botConf = Join-Path $serverDir 'configs\modules\playerbots.conf'
    if (Test-Path -LiteralPath $botConf) {
        $botInfo = Get-ConfValue $botConf 'PlayerbotsDatabaseInfo'
        if ($botInfo) { $bots = $botInfo.Split(';')[4] }
    }
    $bin = Join-Path $serverDir 'mysql\bin'
    $mysql = Join-Path $bin 'mysql.exe'
    $dump = Join-Path $bin 'mysqldump.exe'
    if (-not (Test-Path -LiteralPath $mysql)) {
        $mysql = (Get-Command mysql.exe -ErrorAction SilentlyContinue).Source
        $dump = (Get-Command mysqldump.exe -ErrorAction SilentlyContinue).Source
    }
    if (-not $mysql -or -not $dump) { Fail 'mysql.exe / mysqldump.exe not found (neither in <server>\mysql\bin nor on PATH).' }
    return @{ Host = $p[0]; Port = $p[1]; User = $p[2]; Pass = $p[3]; Name = $p[4]; Auth = $auth; Chars = $chars; Bots = $bots; Mysql = $mysql; Dump = $dump }
}

function Invoke-Db($db, $exe, [string[]]$arguments, $stdin, $stdout) {
    $cnf = [IO.Path]::GetTempFileName()
    $err = [IO.Path]::GetTempFileName()
    try {
        $pass = $db.Pass -replace '\\', '\\' -replace '"', '\"'
        [IO.File]::WriteAllText($cnf, "[client]`nhost=$($db.Host)`nport=$($db.Port)`nuser=$($db.User)`npassword=`"$pass`"`n", $Utf8)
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

# The lines a query returns.
function Get-DbLines($db, [string]$query) {
    $in = [IO.Path]::GetTempFileName()
    $out = [IO.Path]::GetTempFileName()
    try {
        [IO.File]::WriteAllText($in, $query, $Utf8)
        Invoke-Db $db $db.Mysql @('-N', '--batch', '--default-character-set=utf8mb4') $in $out
        return @([IO.File]::ReadAllLines($out) | Where-Object { $_ })
    } finally { Remove-Item -LiteralPath $in, $out -Force -ErrorAction SilentlyContinue }
}

function Get-DbTables($db, $name) {
    return @(Get-DbLines $db "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = '$name'")
}

# The names in the updates table (what the server's updater and the playerbots script recorded).
function Get-DbUpdates($db, $name) {
    if ((Get-DbTables $db $name) -notcontains 'updates') { return @() }
    return @(Get-DbLines $db "SELECT ``name`` FROM ``$name``.``updates``")
}

# A whole database into a file.
function Export-Database($db, $name, $file) {
    Invoke-Db $db $db.Dump @('--single-transaction', '--no-tablespaces', '--hex-blob', '--default-character-set=utf8mb4', $name) $null $file
}

# A database as it is in a dump; without a dump, empty.
function Restore-Database($db, $name, $file) {
    $q = "USE ``$name``;`nSET FOREIGN_KEY_CHECKS = 0;`n"
    foreach ($t in @(Get-DbLines $db "SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = '$name' AND TABLE_TYPE = 'BASE TABLE'")) {
        $q += "DROP TABLE IF EXISTS ``$t``;`n"
    }
    Get-DbLines $db $q | Out-Null
    if ($file) { Invoke-Db $db $db.Mysql @('--default-character-set=utf8mb4', $name) $file $null }
}

# Accounts, characters and playerbots belong together: the bots' records name accounts and characters by number.
# Copies those that have tables to $dir; returns what Restore-Players needs.
function Backup-Players($db, $dir) {
    $list = @()
    foreach ($pair in @(@($db.Auth, 'accounts.sql'), @($db.Chars, 'characters.sql'), @($db.Bots, 'playerbots.sql'))) {
        if (-not $pair[0]) { continue }
        $dump = ''
        if (@(Get-DbTables $db $pair[0]).Count) {
            $dump = $pair[1]
            Export-Database $db $pair[0] (Join-Path $dir $dump)
        } elseif ($pair[0] -ne $db.Bots) { continue }
        $list += , ([ordered]@{ database = $pair[0]; dump = $dump })
    }
    return $list
}

# The copy of how they are now goes to a new folder in $keep.
function Restore-Players($db, $databases, $dir, $keep) {
    foreach ($d in $databases) {
        if ($d.dump -and -not (Test-Path -LiteralPath (Join-Path $dir $d.dump))) { Fail "$($d.dump) is missing in $dir. Accounts and characters were not changed." }
    }
    $now = Join-Path $keep ('before-revert-' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
    New-Item -ItemType Directory -Force $now | Out-Null
    Say "  copying today's accounts and characters to $now"
    Backup-Players $db $now | Out-Null
    foreach ($d in $databases) {
        if (-not $d.dump -and -not @(Get-DbTables $db $d.database).Count) { continue }
        Say $(if ($d.dump) { "  restoring $($d.database)" } else { "  emptying $($d.database)" })
        Restore-Database $db $d.database $(if ($d.dump) { Join-Path $dir $d.dump } else { $null })
    }
}

# Runs one of the package's database scripts with this server's settings, in its own PowerShell.
function Invoke-DbScript($db, $serverDir, $script) {
    $set = @{ FTA_DB_HOST = $db.Host; FTA_DB_PORT = $db.Port; FTA_DB_USER = $db.User; FTA_DB_PASSWORD = $db.Pass
              FTA_DB_WORLD = $db.Name; FTA_DB_CHARACTERS = $db.Chars; FTA_DB_PLAYERBOTS = $db.Bots
              FTA_MYSQL_EXE = $db.Mysql; FTA_MYSQL_DIR = (Join-Path $serverDir 'mysql')
              FTA_SQL_DIR = (Join-Path $Pkg 'sql\playerbots'); FTA_NONINTERACTIVE = '1'; COA_SCRIPT = $script }
    try {
        foreach ($k in $set.Keys) { [Environment]::SetEnvironmentVariable($k, [string]$set[$k]) }
        $shell = (Get-Process -Id $PID).Path
        & $shell -NoProfile -ExecutionPolicy Bypass -Command 'iex ([IO.File]::ReadAllText($env:COA_SCRIPT))' | Out-Host
        return ($LASTEXITCODE -eq 0)
    } finally {
        foreach ($k in $set.Keys) { [Environment]::SetEnvironmentVariable($k, $null) }
    }
}

# The server's MySQL user must be able to make and use the playerbots database. In the repack it may not:
# then MySQL is started once by fix-playerbots-db-access.bat, which grants it without the root password.
function Grant-BotsDb($db, $serverDir) {
    while ($true) {
        try {
            Get-DbLines $db "CREATE DATABASE IF NOT EXISTS ``$($db.Bots)`` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci; USE ``$($db.Bots)``;" | Out-Null
            return
        } catch {
            if ($_.Exception.Message -notmatch '1044|1142|1227') { throw }
        }
        Say ''
        Say "MySQL user '$($db.User)' may not make the playerbots database ($($db.Bots)) yet." 'Yellow'
        if (-not (Test-Path -LiteralPath (Join-Path $serverDir 'mysql\bin\mysqld.exe'))) {
            Fail ("Run this as a MySQL admin, then install again: CREATE DATABASE ``$($db.Bots)`` DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci; " +
                  "GRANT ALL PRIVILEGES ON ``$($db.Bots)``.* TO '$($db.User)'@'localhost';")
        }
        Say 'This is fixed once, without a password: stop MySQL now (close its window or stop it in the launcher).' 'Yellow'
        if ((Read-Host 'Press Enter when MySQL is stopped (q to quit)') -eq 'q') { Fail 'Stopped before anything was changed.' }
        $ok = Invoke-DbScript $db $serverDir (Join-Path $Pkg 'server\fix-playerbots-db-access.bat')
        if ($ok) { Say 'Now start MySQL again (MySQL.bat or the launcher).' 'Yellow' }
        while ($true) {
            if ((Read-Host 'Press Enter when MySQL is running (q to quit)') -eq 'q') { Fail 'Stopped before anything was changed.' }
            try { Get-DbLines $db 'SELECT 1' | Out-Null; break } catch { Say ('  ' + $_.Exception.Message) 'Yellow' }
        }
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

# The version in an addon's .toc; 0.0 when there is none.
function Get-AddonVersion($dir) {
    $toc = Join-Path $dir ((Split-Path $dir -Leaf) + '.toc')
    if ((Test-Path -LiteralPath $toc) -and [IO.File]::ReadAllText($toc) -match '(?m)^##\s*Version:\s*(\d+(?:\.\d+){1,3})') { return [version]$Matches[1] }
    return [version]'0.0'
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
    foreach ($exe in 'worldserver.exe', 'authserver.exe') {
        if (-not (Test-Path -LiteralPath (Join-Path $Pkg "server\$exe"))) {
            Fail "The package has no server\$exe yet. Copy it there from $($info.build) (made by GitHub) and start again."
        }
    }

    $server = Read-Folder 'Server folder (the one with worldserver.exe)' @('worldserver.exe', 'configs\worldserver.conf')
    $client = Read-Folder 'Client folder (the one with Wow.exe)' @('Wow.exe', 'Data')
    while (Test-Running $server $client) { Read-Host 'Press Enter when they are closed' | Out-Null }

    $earlier = @(Get-ChildItem -LiteralPath (Join-Path $server $BackupDirName) -Filter manifest.json -Recurse -ErrorAction SilentlyContinue |
        Where-Object { -not (Get-Content -LiteralPath $_.FullName -Raw | ConvertFrom-Json).reverted })
    if ($earlier) {
        Say "An earlier install was not reverted. Installing again makes a new backup of the current state;" 'Yellow'
        Say "Revert can go back to before any of your installs later." 'Yellow'
        if ((Read-Host 'Continue? (y/n)') -ne 'y') { return }
    }

    $tenManDist = "$TenManConf.dist"
    $tenMan = $false
    $tenManHere = (Test-Path -LiteralPath (Join-Path $server $TenManConf)) -or (Test-Path -LiteralPath (Join-Path $server $tenManDist))
    if (Test-Path -LiteralPath (Join-Path $Pkg "server\$tenManDist")) {
        Say ''
        if ($tenManHere) {
            $tenMan = $true
            Say '10 Man World is on this server already and stays, with your settings.'
        } else {
            Say 'Optional: 10 Man World, for playing the whole game as a raid of up to 10.' 'Cyan'
            Say '  Raids can use the Dungeon Finder and queue for the Random Battleground.'
            Say '  Creatures in the open world and in dungeons become much tougher (ordinary ones in the open' 'Yellow'
            Say '  world: 4x the health, 3x the damage), also for people who play alone or in a small group.' 'Yellow'
            $tenMan = (Read-Host 'Turn on 10 Man World? (y/N)').Trim() -match '^(y|yes)$'
        }
    }

    $db = Get-Db $server
    $dataDir = Get-DataDir $server
    $wowOk = (Get-Sha1 (Join-Path $client 'Wow.exe')) -eq $WowSha1
    Say ''
    Say "Server:   $server"
    Say "DataDir:  $dataDir"
    Say "Client:   $client"
    Say "Database: $($db.Name) on $($db.Host):$($db.Port)"
    Say "10 Man World: $(if ($tenMan) { 'on' } else { 'off' })"
    if (-not $wowOk) { Say 'Wow.exe is not the 3.3.5a (12340) build this patch knows: Wow-CoA.exe will not be made.' 'Yellow' }
    if ((Read-Host 'Install? (y/n)') -ne 'y') { return }

    Say 'Checking the database connection...'
    Invoke-Db $db $db.Mysql @('-e', '"DO 1"', $db.Name) $null $null
    Invoke-Db $db $db.Mysql @('-e', '"DO 1"', $db.Chars) $null $null
    Grant-BotsDb $db $server

    $stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $script:BackupDir = Join-Path $server "$BackupDirName\$stamp"
    New-Item -ItemType Directory -Force $script:BackupDir | Out-Null
    $script:ManifestPath = Join-Path $script:BackupDir 'manifest.json'
    $script:Manifest = [ordered]@{ package = "$($info.name) $($info.version)"; stamp = $stamp; server = $server
                                   client = $client; dataDir = $dataDir; reverted = $false; entries = @() }
    Save-Manifest
    Say "Backup folder: $script:BackupDir" 'Cyan'

    # 1. Databases: dump every world table the SQL changes, then apply it.
    $sqlFiles = @(Get-ChildItem -LiteralPath (Join-Path $Pkg 'sql\world') -Filter *.sql | Sort-Object Name)
    $botsSql = Join-Path $Pkg 'sql\playerbots'
    $botsWorld = @(Get-ChildItem -LiteralPath (Join-Path $botsSql 'world') -Filter *.sql -Recurse)
    $tables = @{}
    foreach ($f in $sqlFiles + $botsWorld) {
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($f.FullName),
                '(?mi)^(?:DELETE FROM|ALTER TABLE|(?:INSERT|REPLACE)(?: IGNORE)? INTO|CREATE TABLE(?: IF NOT EXISTS)?) `?(\w+)`?')) { $tables[$m.Groups[1].Value] = $true }
    }
    $worldBefore = Get-DbTables $db $db.Name
    $charsBefore = Get-DbTables $db $db.Chars
    $updatesBefore = @{ $db.Name = @(Get-DbUpdates $db $db.Name); $db.Chars = @(Get-DbUpdates $db $db.Chars) }
    $dumped = @($tables.Keys | Where-Object { $worldBefore -contains $_ } | Sort-Object)
    $dumpFile = Join-Path $script:BackupDir 'world_tables.sql'
    Say "Backing up $($dumped.Count) world tables..."
    Invoke-Db $db $db.Dump (@('--single-transaction', '--default-character-set=utf8mb4', $db.Name) + $dumped) $null $dumpFile
    Add-Entry ([ordered]@{ kind = 'database'; database = $db.Name; dump = 'world_tables.sql' })
    Say 'Backing up accounts, characters and bots...'
    Add-Entry ([ordered]@{ kind = 'players'; databases = @(Backup-Players $db $script:BackupDir) })
    foreach ($f in $sqlFiles) {
        Say "Applying $($f.Name)..."
        Invoke-Db $db $db.Mysql @('--default-character-set=utf8mb4', $db.Name) $f.FullName $null
    }

    # The playerbots SQL. What it adds is logged even when it stops halfway.
    Say 'Applying the playerbots SQL (this takes a few minutes the first time)...'
    $names = @(Get-ChildItem -LiteralPath $botsSql -Filter *.sql -Recurse | ForEach-Object { $_.Name })
    try { $ok = Invoke-DbScript $db $server (Join-Path $Pkg 'server\apply-playerbots-sql.bat') }
    finally {
        foreach ($pair in @(@($db.Name, $worldBefore), @($db.Chars, $charsBefore))) {
            $newTables = @(Get-DbTables $db $pair[0] | Where-Object { $pair[1] -notcontains $_ })
            $newUpdates = @(Get-DbUpdates $db $pair[0] | Where-Object { $names -contains $_ -and $updatesBefore[$pair[0]] -notcontains $_ })
            if ($newTables -or $newUpdates) {
                Add-Entry ([ordered]@{ kind = 'tables'; database = $pair[0]; tables = $newTables; updates = $newUpdates })
            }
        }
    }
    if (-not $ok) { Fail 'The playerbots SQL was not applied (see above).' }

    # 2. Server files and DBCs.
    $serverPkg = Join-Path $Pkg 'server'
    $files = @(Get-ChildItem -LiteralPath $serverPkg -Recurse -File |
        Where-Object { $tenMan -or $_.Name -ne (Split-Path $tenManDist -Leaf) })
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
            if ($dist.Name -eq 'playerbots.conf.dist') {  # the same MySQL as the world database
                Set-ConfValue $conf 'PlayerbotsDatabaseInfo' "`"$($db.Host);$($db.Port);$($db.User);$($db.Pass);$($db.Bots)`"" | Out-Null
            }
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

    foreach ($o in $ConfValues) {
        $conf = Join-Path $server $o.File
        if (-not (Test-Path -LiteralPath $conf)) { continue }
        $old = Set-ConfValue $conf $o.Key $o.Value
        if ($null -eq $old) { continue }
        Add-Entry ([ordered]@{ kind = 'value'; path = $o.File; line = "$($o.Key) = $($o.Value)"; old = $old })
        Say "  $($o.File): $($o.Key) = $($o.Value)"
    }

    # 4. Client.
    $clientPkg = Join-Path $Pkg 'client'
    $keep = @()  # addons of which the client has a newer version
    foreach ($a in @(Get-ChildItem -LiteralPath (Join-Path $clientPkg 'Interface\AddOns') -Directory -ErrorAction SilentlyContinue)) {
        $rel = "Interface\AddOns\$($a.Name)"
        $have = Get-AddonVersion (Join-Path $client $rel)
        $new = Get-AddonVersion $a.FullName
        if ($have -gt $new) {
            $keep += "$rel\"
            Say "  client: $rel $have is newer than the package's $new and stays"
        } else { Say "  client: $rel $new" }
    }
    foreach ($f in @(Get-ChildItem -LiteralPath $clientPkg -Recurse -File)) {
        $rel = $f.FullName.Substring($clientPkg.Length + 1)
        if ($keep | Where-Object { $rel.StartsWith($_, [StringComparison]::OrdinalIgnoreCase) }) { continue }
        if ($rel -notlike 'Interface\AddOns\*') { Say "  client: $rel" }
        Install-File $f.FullName 'client' $client $rel
    }
    # Corrected files of FTA's own addons: only for the version they were made from.
    $fixes = Join-Path $Pkg 'client-fixes'
    $list = Join-Path $fixes 'replaces.json'
    if (Test-Path -LiteralPath $list) {
        foreach ($fix in (Get-Content -LiteralPath $list -Raw | ConvertFrom-Json).PSObject.Properties) {
            $part = $fix.Name.Replace('/', '\')
            $src = Join-Path $fixes $part
            $rel = Join-Path 'Interface\AddOns' $part
            $dst = Join-Path $client $rel
            if (-not (Test-Path -LiteralPath $dst)) { continue }
            $have = Get-Sha1 $dst
            if ($have -eq (Get-Sha1 $src)) { continue }
            if ($have -ne $fix.Value) {
                Say "  client: $rel is another version than the one this package corrects, and stays" 'Yellow'
                continue
            }
            Install-File $src 'client' $client $rel
            Say "  client: $rel corrected for the CoA classes"
        }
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
    Say '- The SquidBots addon gives orders to your bots; turn it on under AddOns on the character screen if it is off.'
    Say '- New raid frames (CompactRaidFrame): their options are under Interface > AddOns. Without the addon the game shows its old ones.'
    Say '- NPCBots are off: playerbots take their role. To use NPCBots instead, set NpcBot.Enable = 1 in worldserver.conf.'
    Say '- The highest level is 70, as in FTA (MaxPlayerLevel in worldserver.conf).'
    Say '- Ordinary quests count in a raid group too (Quests.IgnoreRaid in worldserver.conf).'
    if ($tenMan) { Say "- 10 Man World is on. Its settings, such as the creatures' health and damage: $TenManConf." }
    Say '- 75 random bots play at once, from a pool of 2000 that is built in the first hour or so of play.'
    Say '  Both are set in configs\modules\playerbots.conf: AiPlayerbot.MinRandomBots, MaxRandomBots and BotPool.Size.'
    Say '- To clean only the client, for a server without the CoA classes: clean-client.bat.'
    Say "- To undo everything: run install.bat again and choose Revert. Keep the folder $BackupDirName."
}

# ======================================================================== revert
# 20261228_142701 -> 2026-12-28 14:27
function Format-Stamp($stamp) {
    if ($stamp -match '^(\d{4})(\d\d)(\d\d)_(\d\d)(\d\d)') { return "$($Matches[1])-$($Matches[2])-$($Matches[3]) $($Matches[4]):$($Matches[5])" }
    return $stamp
}

# Every install recorded in the server folder, by whichever version of this installer, newest first.
function Get-Installs($server) {
    $root = Join-Path $server $BackupDirName
    $list = @()
    foreach ($f in @(Get-ChildItem -LiteralPath $root -Filter manifest.json -Recurse -ErrorAction SilentlyContinue)) {
        $m = $null
        try { $m = Get-Content -LiteralPath $f.FullName -Raw | ConvertFrom-Json } catch { }
        if (-not $m -or -not $m.stamp) {
            $m = [pscustomobject]@{ stamp = $f.Directory.Name; package = '(manifest.json cannot be read)'; reverted = $false; entries = @(); bad = @('manifest.json') }
        } else {
            $m | Add-Member bad @(Get-MissingBackup $m $f.DirectoryName)
        }
        $m | Add-Member dir $f.DirectoryName
        $list += $m
    }
    return @($list | Sort-Object stamp -Descending)
}

# What an undo needs and the backup folder no longer has.
function Get-MissingBackup($m, $dir) {
    foreach ($e in @($m.entries)) {
        $need = $null
        if ($e.kind -eq 'file' -and $e.action -eq 'replaced') { $need = Join-Path $e.root $e.path }
        if ($e.kind -eq 'database') { $need = $e.dump }
        if ($need -and -not (Test-Path -LiteralPath (Join-Path $dir $need))) { $need }
    }
}

# The accounts and characters an install saved; nothing when it saved none (installers before 27 December 2026).
function Get-SavedPlayers($m) {
    $e = @($m.entries | Where-Object { $_.kind -eq 'players' })
    if (-not $e) { return }
    $gone = @($e[0].databases | Where-Object { $_.dump -and -not (Test-Path -LiteralPath (Join-Path $m.dir $_.dump)) })
    if (-not $gone) { return $e[0] }
}

# Copies of the accounts and characters that fit what is installed now: one from before an install that is still
# there lacks the tables which that install added.
function Get-PlayerCopies($server, $installs) {
    $active = @($installs | Where-Object { -not $_.reverted })
    $since = $(if ($active) { $active[0].stamp } else { '' })
    $copies = @()
    foreach ($m in $installs) {
        if ($m.reverted -and (Get-SavedPlayers $m)) { $copies += @{ stamp = $m.stamp; dir = $m.dir; keep = $m.dir; note = "before the install of $($m.package)" } }
        foreach ($d in @(Get-ChildItem -LiteralPath $m.dir -Directory -Filter 'before-revert-*')) {
            if ((Test-Path -LiteralPath (Join-Path $d.FullName 'accounts.sql')) -and (Test-Path -LiteralPath (Join-Path $d.FullName 'characters.sql'))) {
                $copies += @{ stamp = $d.Name.Substring(14); dir = $d.FullName; keep = $m.dir; note = 'kept by a revert' }
            }
        }
    }
    return @($copies | Where-Object { $_.stamp -gt $since } | Sort-Object { $_.stamp } -Descending)
}

function Restore-PlayerCopy($server, $copy, $installed) {
    Say ''
    Say "Accounts and characters go back to $(Format-Stamp $copy.stamp). Files, settings and the world stay as they are."
    Say 'Everything made or played since then is lost: accounts, characters, levels, items, mail, bots.' 'Yellow'
    Say 'A copy of how they are now is kept first.'
    if (-not $installed) { Say "Characters of the new classes don't work without the CoA classes, which are not installed now." 'Yellow' }
    while (Test-Running $server $null) { Read-Host 'Press Enter when they are closed' | Out-Null }
    if ((Read-Host 'Restore them? (y/n)') -ne 'y') { return }
    $db = Get-Db $server
    $list = @(@{ database = $db.Auth; dump = 'accounts.sql' }, @{ database = $db.Chars; dump = 'characters.sql' })
    if ($db.Bots) {
        $has = Test-Path -LiteralPath (Join-Path $copy.dir 'playerbots.sql')
        $list += @{ database = $db.Bots; dump = $(if ($has) { 'playerbots.sql' } else { '' }) }
    }
    Restore-Players $db $list $copy.dir $copy.keep
    Say 'Done.' 'Green'
}

function Revert {
    $server = Read-Folder 'Server folder (the one with worldserver.exe)' @('worldserver.exe', $BackupDirName)
    $installs = @(Get-Installs $server)
    $active = @($installs | Where-Object { -not $_.reverted })
    $copies = @(Get-PlayerCopies $server $installs)

    # One point in time per install that is still there. Going back to one undoes that install and all newer ones.
    Say ''
    if ($active) { Say "Installed now: $($active[0].package), since $(Format-Stamp $active[0].stamp)" 'Cyan' }
    $points = @()
    $blocked = $null
    for ($i = 0; $i -lt $active.Count; $i++) {
        $m = $active[$i]
        $after = $(if ($i + 1 -lt $active.Count) { "with $($active[$i + 1].package)" } else { 'before the first install' })
        $players = $(if (Get-SavedPlayers $m) { 'with accounts and characters' } else { 'no accounts and characters saved' })
        $text = "$(Format-Stamp $m.stamp)  $after  ($players; undoes $($i + 1) install$(if ($i) { 's' }))"
        if (-not $blocked -and $m.bad) {
            $blocked = "$(Format-Stamp $m.stamp): $($m.bad.Count) file(s) are missing in $($m.dir), such as $($m.bad[0])"
        }
        if ($blocked) { Say "  [-] $text" 'DarkGray'; continue }
        $points += @{ kind = 'install'; count = $i + 1 }
        Say "  [$($points.Count)] $text"
    }
    if ($blocked) { Say "  [-] cannot be reached. $blocked" 'Yellow' }
    foreach ($c in $copies) {
        $points += @{ kind = 'players'; copy = $c }
        Say "  [$($points.Count)] $(Format-Stamp $c.stamp)  only accounts and characters  ($($c.note))"
    }
    foreach ($m in @($installs | Where-Object { $_.reverted })) { Say "  Undone already: $($m.package), installed $(Format-Stamp $m.stamp)" 'DarkGray' }
    if (-not $points) { Say 'Nothing to go back to.'; return }

    while ($true) {
        $pick = (Read-Host 'Go back to which one? (number, Enter for none)').Trim()
        if (-not $pick) { Say 'Nothing done.'; return }
        if ($pick -match '^\d{1,4}$' -and [int]$pick -ge 1 -and [int]$pick -le $points.Count) { break }
        Say "  Type a number from 1 to $($points.Count)." 'Yellow'
    }
    $point = $points[[int]$pick - 1]
    if ($point.kind -eq 'players') { Restore-PlayerCopy $server $point.copy ($active.Count -gt 0); return }
    $undo = @($active[0..($point.count - 1)])
    $target = $undo[-1]

    # The client folders of these installs, which may have moved since.
    $clients = @{}
    foreach ($m in $undo) {
        if ($clients.ContainsKey($m.client)) { continue }
        $clients[$m.client] = $m.client
        if (Test-Path -LiteralPath (Join-Path $m.client 'Wow.exe')) { continue }
        Say "The client is no longer in $($m.client)." 'Yellow'
        $clients[$m.client] = ''
        while ($true) {
            $p = (Read-Host 'Its folder now (Enter: leave the client as it is)').Trim().Trim('"').TrimEnd('\')
            if (-not $p) { break }
            if (Test-Path -LiteralPath (Join-Path $p 'Wow.exe')) { $clients[$m.client] = (Resolve-Path -LiteralPath $p).Path; break }
            Say '  No Wow.exe in that folder.' 'Yellow'
        }
    }
    foreach ($c in @($clients.Values) + '') {
        while (Test-Running $server $c) { Read-Host 'Press Enter when they are closed' | Out-Null }
    }

    # The accounts: from the chosen point, or from the oldest install after it that saved them.
    $playersOf = $null
    foreach ($m in $undo) { if (Get-SavedPlayers $m) { $playersOf = $m.stamp } }
    if ($playersOf) {
        Say ''
        if ($playersOf -ne $target.stamp) { Say "The installer of $(Format-Stamp $target.stamp) saved no accounts and characters. The oldest copy after it is from $(Format-Stamp $playersOf)." 'Yellow' }
        Say "Accounts and characters can go back to how they were on $(Format-Stamp $playersOf)."
        Say 'Everything made or played since then is lost: accounts, characters, levels, items, mail, bots.' 'Yellow'
        Say "With n they stay as they are now. Characters of the new classes don't work without the CoA classes."
        if ((Read-Host 'Restore accounts and characters too? (y/n)') -ne 'y') { $playersOf = $null }
    }

    Say ''
    Say 'These installs will be undone, in this order:'
    foreach ($m in $undo) { Say "  $(Format-Stamp $m.stamp)  $($m.package)" }
    Say "Accounts and characters: $(if ($playersOf) { "as on $(Format-Stamp $playersOf)" } else { 'stay as they are now' })"
    if ((Read-Host "Go back to $(Format-Stamp $target.stamp)? (y/n)") -ne 'y') { Say 'Nothing done.'; return }
    $db = Get-Db $server
    Get-DbLines $db 'SELECT 1' | Out-Null  # stops here, before anything is changed, when MySQL does not answer

    foreach ($m in $undo) {
        Say "Undoing the install of $(Format-Stamp $m.stamp)..." 'Cyan'
        Undo-Install $m $server $clients[$m.client] ($m.stamp -eq $playersOf)
    }
    Say 'Reverted.' 'Green'
}

# Undoes one install. The server folder may have moved since; without a client folder the client is left out.
function Undo-Install($m, $server, $client, $restorePlayers) {
    $dataDir = $m.dataDir
    $sep = [IO.Path]::DirectorySeparatorChar
    if ("$dataDir$sep".StartsWith("$($m.server)$sep", 'OrdinalIgnoreCase')) { $dataDir = $server + $dataDir.Substring($m.server.Length) }
    $roots = @{ server = $server; client = $client; datadir = $dataDir }
    $entries = @($m.entries)
    [array]::Reverse($entries)
    foreach ($e in $entries) {
        switch ($e.kind) {
            'file' {
                if (-not $roots[$e.root]) { continue }
                $dst = Join-Path $roots[$e.root] $e.path
                if ($e.action -eq 'replaced') {
                    New-Item -ItemType Directory -Force (Split-Path $dst) | Out-Null
                    Copy-Item -LiteralPath (Join-Path $m.dir (Join-Path $e.root $e.path)) $dst -Force
                } elseif (Test-Path -LiteralPath $dst) {
                    Remove-Item -LiteralPath $dst -Force
                    if ($e.path -match '^Interface[\\/]AddOns[\\/]') {  # an addon's folders go with their last file
                        $top = Join-Path $roots[$e.root] 'Interface\AddOns'
                        $dir = Split-Path $dst
                        while ($dir.Length -gt $top.Length -and -not (Get-ChildItem -LiteralPath $dir -Force)) {
                            Remove-Item -LiteralPath $dir
                            $dir = Split-Path $dir
                        }
                    }
                }
            }
            'conf' {
                if (-not (Remove-OptionBlock (Join-Path $server $e.path) $e.stamp)) {
                    Say "  $($e.path): its block was not found (left as it is)" 'Yellow'
                }
            }
            'value' {
                if (-not (Restore-ConfValue (Join-Path $server $e.path) $e.line $e.old)) {
                    Say "  $($e.path): '$($e.line)' was changed since (left as it is)" 'Yellow'
                }
            }
            'tables' {
                $db = Get-Db $server
                $q = "USE ``$($e.database)``;`n"
                foreach ($t in @($e.tables)) { if ($t) { $q += "DROP TABLE IF EXISTS ``$t``;`n" } }
                foreach ($u in @($e.updates)) { if ($u) { $q += "DELETE FROM ``updates`` WHERE ``name`` = '$u';`n" } }
                Get-DbLines $db $q | Out-Null
            }
            'players' {
                if ($restorePlayers) {
                    Say 'Restoring accounts and characters...'
                    Restore-Players (Get-Db $server) @($e.databases) $m.dir $m.dir
                }
            }
            'cache' {
                $saved = Join-Path $m.dir $e.backup
                if ($client -and (Test-Path -LiteralPath $saved)) {
                    $cache = Join-Path $client $e.path
                    if (Test-Path -LiteralPath $cache) { Remove-Item -LiteralPath $cache -Recurse -Force }
                    Move-Item -LiteralPath $saved $cache
                }
            }
            'database' {
                Say "Restoring the tables from $($e.dump)..."
                $db = Get-Db $server
                Invoke-Db $db $db.Mysql @('--default-character-set=utf8mb4', $e.database) (Join-Path $m.dir $e.dump) $null
            }
        }
    }
    $path = Join-Path $m.dir 'manifest.json'
    $raw = Get-Content -LiteralPath $path -Raw | ConvertFrom-Json
    $raw.reverted = $true
    $raw | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $path -Encoding UTF8
}

# ======================================================================== menu
try {
    Say 'CoA classes for From The Ashes' 'Cyan'
    Say '  [1] Install'
    Say '  [2] Revert: go back to an earlier backup'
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
