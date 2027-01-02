Conquest of Azeroth classes for From The Ashes
==============================================

Adds the 21 CoA classes (Barbarian to Runemaster; not the Hero class)
and playerbots that can play them to an existing From The Ashes repack and its
client.

What you need
-------------
- The From The Ashes repack (server folder with worldserver.exe) and its client
  (folder with Wow.exe, version 3.3.5a 12340).
- MySQL running (the repack's MySQL.bat). authserver, worldserver and the game
  closed.

Install
-------
1. Unzip this package anywhere. If its server folder has no worldserver.exe and
   authserver.exe, copy them there first.
2. Run install.bat, choose 1 (Install), and give the server and client folders.
   You can drag a folder onto the window to paste its path.
   If MySQL does not let the server make the playerbots database yet, the
   installer asks you to stop MySQL, fixes that, and asks you to start it again.
   The first install of the playerbots database takes a few minutes.
3. Start authserver and worldserver as usual.
4. Play with Wow-CoA.exe in the client folder. The original Wow.exe stays as it
   was, but it cannot show more than 10 classes.

Optional: 10 Man World
----------------------
The installer asks whether to turn this on; just pressing Enter leaves it off.
It lets a raid of up to 10 use the Dungeon Finder and queue for the Random
Battleground, and makes the creatures in the open world and in dungeons much
tougher, also for people who play alone or in a small group.
- Its settings are in configs\modules\mod-10-man-world.conf. For the raid
  features without the tougher creatures, set there
  TenManWorld.CreatureModifiers.Enable = 0.
- For the Random Battleground the raid leader clicks "Join Battle"; "Join as
  Group" may say that the group is too large.
- To turn it on later, copy mod-10-man-world.conf.dist from the package's
  server\configs\modules folder to the server's configs\modules folder and
  restart the server. To turn it off, delete it and the .conf from there.
- If it is on already, installing again leaves it on, with your settings.

What it changes
---------------
- World database: the classes' rows (character creation, class trainers,
  spells, pets, starter gear). The tables it touches are dumped first.
- Playerbots: the database acore_playerbots is made and filled, and a few
  playerbots tables are added to the world and characters databases.
- Server folder: worldserver.exe, authserver.exe, their DLLs, the *.conf.dist
  files, and the DBC files in the DataDir's dbc folder.
- Your *.conf files are never replaced. Options the new server has and a .conf
  lacks are added at its end, between "# BEGIN CoA classes installer" and
  "# END CoA classes installer" lines, with their default values. A module
  .conf that does not exist yet (mod_coa_classes.conf, playerbots.conf) is made
  from its .conf.dist. The 10 Man World files are only added if you want it.
- Some options are changed in place, also when you had set them yourself:
  - worldserver.conf: NpcBot.Enable = 0 (NPCBots off, as playerbots take their
    role), MaxPlayerLevel = 70 (FTA's highest level) and Quests.IgnoreRaid = 1
    (ordinary quests also count in a raid group) and
    Battleground.PremadeGroupWaitForMatch = 5000 (a full group gets a match against
    bots at once instead of waiting 30 minutes for a full group of the other side).
  - individualProgression.conf: IndividualProgression.BotAccountsMaxLevel = 70.
  - playerbots.conf: Playerbots.Updates.EnableDatabases = 0 (the installer has
    applied that SQL already), 75 random bots at once, the bot pool with 2000
    offline bots and about 280 arena teams, and the bots' level, gear, battleground
    and arena options for level 70.
  The server makes the pool's bots after its first start: that start takes
  longer, and all bots are ready after a little over an hour. For fewer bots
  lower AiPlayerbot.BotPool.Size; 0 turns the pool off.
  Revert puts your old values back.
- Client folder: Data\patch-J.mpq, patch-K.mpq, patch-L.mpq, patch-N.mpq,
  patch-O.mpq, and Wow-CoA.exe (made from your own Wow.exe). The client's Cache
  folder is moved into the backup (the game makes a new one).
- The SquidBots addon (Interface\AddOns\SquidBotsLite), to give orders to your
  bots in game. If the client has a newer version, that one stays. It is made by
  the CoA Bots team and is free software (see the LICENSE file in its folder).
- The raid frames addon (Interface\AddOns\CompactRaidFrame): newer party and raid
  frames, adapted to the CoA classes.
- Corrected files for two addons that come with FTA, if yours are the version they
  were made for: DBM-Core (it did not load for CoA classes) and SpellChargeCooldowns
  (blocked actions in combat). Another version is left alone.

One client for two servers
--------------------------
The client is large, so you may want to use one with both a server that has the
CoA classes and one that has not:
- clean-client.bat takes the patches, Wow-CoA.exe, the Cache folder and, if you
  want, the SquidBots and raid frames addons and their settings out of the client.
  The corrected DBM and SpellChargeCooldowns files stay; they do no harm. It shows
  what it will delete and asks first. The servers are not touched.
- To play the CoA classes again, run install.bat again.

Backup and revert
-----------------
Everything it replaces is copied first to
  <server folder>\CoA-classes-backup\<date_time>\
with manifest.json, the list of what was done. To undo, run install.bat again
and choose 2 (Revert): files are put back, the files it added are deleted, the
config blocks are removed and the database tables are restored from the dump.

Revert lists every backup in that folder, also those of older versions of this
installer, and asks which one to go back to. If you installed more than once,
it undoes all installs back to the one you choose, newest first. An install
whose backup files are missing is shown with [-]: it and older ones can't be
chosen. Keep the whole CoA-classes-backup folder.

Accounts and characters are backed up too, and Revert asks what to do with them:
- y puts them back as they were at that time. Everything made or played since
  then is gone, bots included. A copy of it is kept in the backup folder
  (before-revert-<date_time>), and Revert offers it as "only accounts and
  characters" as long as it fits what is installed.
- n leaves them as they are now. Characters of the new classes then stay in the
  database, but they don't work without the CoA classes.
Installs made before 27 December 2026 saved no accounts and characters. Going
back to before one of those, Revert offers the oldest copy it has.
