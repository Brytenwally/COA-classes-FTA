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
  from its .conf.dist.
- Two options are changed in place: NpcBot.Enable = 0 in worldserver.conf
  (NPCBots off, as playerbots take their role) and
  Playerbots.Updates.EnableDatabases = 0 in playerbots.conf (the installer has
  applied that SQL already).
- Client folder: Data\patch-J.mpq, patch-K.mpq, patch-L.mpq, patch-N.mpq,
  patch-O.mpq, and Wow-CoA.exe (made from your own Wow.exe). The client's Cache
  folder is moved into the backup (the game makes a new one).

Backup and revert
-----------------
Everything it replaces is copied first to
  <server folder>\CoA-classes-backup\<date_time>\
with manifest.json, the list of what was done. To undo, run install.bat again
and choose 2 (Revert): files are put back, the files it added are deleted, the
config blocks are removed and the database tables are restored from the dump.
The playerbots database stays (a server without playerbots ignores it); if there
was one before, playerbots.sql in the backup folder is a copy of it.
If you installed more than once, revert the newest install first.

Characters of the new classes made while the classes were installed stay in the
characters database after a revert; delete them in game first if you want.
