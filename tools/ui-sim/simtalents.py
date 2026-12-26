"""Opens CoA's talent window in the simulator, with FTA's real interface files and a built patch.

    python simtalents.py <FTA client folder> <patch.mpq or unpacked folder> <cache folder>
                         [--class NECROMANCER] [--level 60] [--known id:rank,...] [--spells <folder with Spell.dbc>]
                         [--learned id,...] [--script file.lua] [--dump out.txt] [--child-first]

It reads the client's own interface files (copied once into <cache folder>, which stays on this computer), lays
the patch over them, loads FrameXML.toc in order, logs in a character of the class, plays the server's side of
the talent messages, presses the talent key and reports: every Lua error with its traceback, the load messages
(as in the client's FrameXML.log), C functions the simulator does not know, textures no archive has, and
what the window draws. Scripts can also call SimAura(spell, stacks), SimLearn(spell, ...), SimLevelUp(level),
SimFire(event, ...) and SimPrint(...). With --art the class resource displays are checked too. Exit code 1 when there were errors.
"""

import argparse
import mmap
import os
import re
import struct
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
for extra in (HERE, os.path.join(HERE, "..", "ui-port"), os.path.join(HERE, "..", "dbc-merge")):
    sys.path.insert(0, extra)
import uideps  # noqa: E402
from artpatch import open_archives  # noqa: E402
from minilua import LuaError, Table, in_big_stack  # noqa: E402
from mpqlib import MpqReader  # noqa: E402
from uisim import UI  # noqa: E402


def norm(path):
    return path.replace("/", "\\").upper()


def cached_interface(client, cache):
    """FTA's interface files, as the client sees them: {NORMALIZED PATH: file on disk}."""
    index = os.path.join(cache, "index.tsv")
    if not os.path.exists(index):
        os.makedirs(cache, exist_ok=True)
        rows = []
        files = uideps.interface_files(os.path.join(client, "Data"), skip=("patch-o.mpq",))
        for i, (path, entry) in enumerate(sorted(files.items())):
            data = uideps.read(entry)
            data = data.encode("latin-1") if isinstance(data, str) else data
            name = "%05d.bin" % i
            with open(os.path.join(cache, name), "wb") as fh:
                fh.write(data)
            rows.append(f"{norm(path)}\t{name}\n")
        with open(index, "w", encoding="latin-1") as fh:
            fh.writelines(rows)
    with open(index, encoding="latin-1") as fh:
        return {a: os.path.join(cache, b) for a, b in (r.rstrip("\n").split("\t") for r in fh)}


def patch_reader(patch):
    if os.path.isdir(patch):
        table = {}
        for base, _, names in os.walk(patch):
            for n in names:
                full = os.path.join(base, n)
                table[norm(os.path.relpath(full, patch))] = full
        return (lambda p: open(table[norm(p)], "rb").read() if norm(p) in table else None), set(table)
    mpq = MpqReader(patch)
    names = {norm(n) for n in mpq.names()}
    return (lambda p: mpq.read(p) if mpq.has(p) else None), names


class Dbc:
    def __init__(self, path):
        self.fh = open(path, "rb")
        self.m = mmap.mmap(self.fh.fileno(), 0, access=mmap.ACCESS_READ)
        self.n, self.fields, self.size, _ = struct.unpack_from("<4I", self.m, 4)
        self.strings = 20 + self.n * self.size
        self.at = {struct.unpack_from("<I", self.m, 20 + i * self.size)[0]: 20 + i * self.size for i in range(self.n)}

    def field(self, ident, col):
        at = self.at.get(ident)
        return None if at is None else struct.unpack_from("<I", self.m, at + col * 4)[0]

    def text(self, ident, col):
        off = self.field(ident, col)
        if off is None:
            return None
        end = self.m.find(b"\0", self.strings + off)
        return self.m[self.strings + off:end].decode("latin-1")


STOCK_VALUES = {
    # Functions stock FrameXML uses while loading and at login, with the values of a new character.
    "GetLocale": ["enUS"], "GetBuildInfo": ["3.3.5", "12340", "Jun 24 2010", 30300], "GetRealmName": ["AzerothCore"],
    "GetCVarBool": [None], "GetCVarDefault": ["0"], "GetCurrentResolution": [1], "GetAccountExpansionLevel": [2],
    "GetExpansionLevel": [2], "GetNumPartyMembers": [0], "GetNumRaidMembers": [0], "GetRealNumPartyMembers": [0],
    "GetRealNumRaidMembers": [0], "GetNumAddOns": [0], "GetNumSpellTabs": [1], "GetNumSkillLines": [0],
    "GetNumFactions": [0], "GetNumQuestLogEntries": [0, 0], "GetNumFriends": [0, 0], "GetNumIgnores": [0], "GetNumMutes": [0],
    "GetNumGuildMembers": [0, 0], "GetNumMacros": [0, 0], "GetNumTrackingTypes": [0], "GetNumLanguages": [1],
    "GetNumTalentGroups": [1], "GetActiveTalentGroup": [1], "GetNumTalentTabs": [0], "GetNumTalents": [0],
    "GetUnspentTalentPoints": [0], "GetNumStationeries": [0], "GetInboxNumItems": [0, 0], "GetNumBattlefields": [0],
    "GetNumWorldStateUI": [0], "GetNumShapeshiftForms": [0], "GetNumCompanions": [0], "GetNumEquipmentSets": [0],
    "GetNumFrames": [0], "GetMoney": [12345], "GetNumBindings": [0], "GetNumChannelMembers": [0], "GetNumDisplayChannels": [0],
    "GetNumVoiceSessions": [0], "GetNumPackages": [0], "GetGameTime": [12, 0], "GetXPExhaustion": [None], "GetRestState": [2, "Normal", 1],
    "GetComboPoints": [0], "GetInventorySlotInfo": [1, "Interface\\PaperDoll\\UI-PaperDoll-Slot-Head", None],
    "GetInventoryItemQuality": [None], "GetContainerNumSlots": [16], "GetContainerNumFreeSlots": [16, 0], "GetActionBarPage": [1],
    "GetBonusBarOffset": [0], "GetActionBarToggles": [None, None, None, None], "GetPVPTimer": [0], "GetPVPDesired": [None],
    "GetNumMapOverlays": [0], "GetNumMapLandmarks": [0], "GetMapInfo": ["Kalimdor", 1002, 668], "GetCurrentMapContinent": [1],
    "GetCurrentMapZone": [0], "GetCurrentMapDungeonLevel": [0], "GetNumDungeonMapLevels": [0], "GetZoneText": ["Teldrassil"],
    "GetSubZoneText": [""], "GetRealZoneText": ["Teldrassil"], "GetMinimapZoneText": ["Teldrassil"], "GetZonePVPInfo": ["friendly", None, None],
    "UnitName": ["Tester", None], "UnitExists": [1], "UnitHealth": [100], "UnitHealthMax": [100], "UnitMana": [100], "UnitManaMax": [100],
    "UnitPower": [100], "UnitPowerMax": [100], "UnitPowerType": [0, "MANA"], "UnitXP": [0], "UnitXPMax": [400], "UnitSex": [3],
    "UnitFactionGroup": ["Alliance", "Alliance"], "UnitGUID": ["0x00000000000002FD"], "UnitIsPlayer": [1], "UnitIsConnected": [1],
    "UnitLevel": [60], "UnitStat": [10, 10, 0, 0], "UnitArmor": [0, 0, 0, 0, 0], "UnitDamage": [1, 2, 1, 2, 0, 0, 1], "UnitAttackSpeed": [2, None],
    "UnitAttackPower": [0, 0, 0], "UnitRangedDamage": [2, 1, 2, 0, 0, 1], "UnitRangedAttackPower": [0, 0, 0], "UnitResistance": [0, 0, 0, 0],
    "UnitDefense": [0, 0], "UnitAttackBothHands": [0, 0, 0, 0], "UnitRangedAttack": [0, 0], "UnitCharacterPoints": [0, 0],
    "GetSpellCooldown": [0, 0, 1], "GetActionCooldown": [0, 0, 1], "GetTotemInfo": [None, "", 0, 0, ""], "GetNumBuybackItems": [0],
    "GetMultiCastTotemSpells": [None], "GetNumTitles": [0], "GetCurrentTitle": [0], "GetCurrencyListSize": [0],
    "GetArenaCurrency": [0], "GetHonorCurrency": [0], "GetArenaTeam": [None], "GetNumSockets": [0], "GetGuildInfo": [None],
    "GetGlyphSocketInfo": [None], "GetNumGlyphSockets": [6], "GetGMTicket": [None], "GetTrackingTexture": [None], "GetLootMethod": ["group"],
    "GetLootThreshold": [2], "GetRaidDifficulty": [1], "GetDungeonDifficulty": [1], "GetInstanceInfo": ["Kalimdor", "none", 0, "", 0, 0, None],
    "IsInInstance": [None, "none"], "GetChatWindowInfo": ["General", 14, 0, 0, 0, 0.25, 1, 1, 1, None], "GetChatWindowMessages": [], "GetChatWindowChannels": [],
    "GetChatWindowSavedDimensions": [None], "GetChatWindowSavedPosition": [None], "GetChatTypeIndex": [1], "GetDefaultLanguage": ["Common"],
    "GetLanguageByIndex": ["Common"], "EnumerateServerChannels": [], "GetChannelList": [], "GetRefreshRates": [60], "GetScreenResolutions": ["1365x768"],
    "GetVideoCaps": [1, 1, 1, 1, 1, 1, 1], "GetGamma": [1.0], "GetMultisampleFormats": [24, 24, 1], "GetCurrentMultisampleFormat": [1],
    "GetBattlefieldStatus": ["none"], "GetWintergraspWaitTime": [None], "GetPetHappiness": [None], "GetStablePetInfo": [None], "GetNumStableSlots": [0],
    "GetLFGQueueStats": [None], "GetLFGMode": [None], "GetLFGRoles": [None, None, None, None], "GetLFGInfoServer": [None], "GetPartyAssignment": [None],
    "GetNumWhoResults": [0, 0], "GetNumSavedInstances": [0], "GetMirrorTimerInfo": ["UNKNOWN", 0, 0, 0, 0, ""], "GetTutorialsEnabled": [None],
    "GetPossessInfo": [None], "GetBindingKey": [None], "GetCurrentBindingSet": [1], "GetNumArenaTeamMembers": [0, 0], "GetCoinTextureString": [""],
    "GetTotalAchievementPoints": [0], "GetNumRandomDungeons": [0], "GetDamageBonusStat": [1], "GetAutoCompleteResults": [], "GetHolidayBGHonorCurrencyBonuses": [0, 0, 0, 0],
    "GetMaxCombatRatingBonus": [0], "GetCombatRating": [0], "GetCombatRatingBonus": [0], "GetWatchedFactionInfo": [None], "GetKnownSlotFromHighestRankSlot": [None],
    "GetShapeshiftForm": [0], "GetEquipmentSetInfo": [None], "GetSelectedFaction": [0], "GetSelectedSkill": [0], "GetSelectedFriend": [0],
    "GetSelectedIgnore": [0], "GetSelectedMute": [0], "GetGuildRosterMOTD": [""], "GetGuildRosterSelection": [0], "GetQuestLogSelection": [0],
    "GetExistingSocketInfo": [None], "GetCurrentKeyBoardFocus": [None], "GetMaxPlayerLevel": [80], "GetNetStats": [0, 0, 10],
    "GetNumTrackedAchievements": [0], "GetNumQuestWatches": [0], "GetNumAutoQuestPopUps": [0], "GetBagName": ["Backpack"], "KBSetup_GetLanguageCount": [0],
    "CalendarGetDate": [3, 12, 22, 2026], "CalendarGetNumPendingInvites": [0], "GetInventoryAlertStatus": [0], "GetInventoryItemID": [None],
}


class Session:
    def __init__(self, args):
        self.args = args
        started = time.time()
        fta = cached_interface(args.client, args.cache)
        patch, self.patch_names = patch_reader(args.patch)
        exe = open(os.path.join(args.client, "Wow.exe"), "rb").read()
        names = {s.decode("latin-1") for s in re.findall(rb"[\x20-\x7e]{2,80}", exe)}

        def read(path):
            data = patch(path)
            if data is None:
                p = fta.get(norm(path))
                data = open(p, "rb").read() if p else None
            return None if data is None else data.decode("latin-1")
        self.read = read
        self.ui = UI(read, names, parent_first=not args.child_first)
        self.g = self.ui.lua.G.d
        self.names = names
        self.setup()
        self.say(f"ready in {time.time() - started:.1f}s")

    @staticmethod
    def say(text):
        print(text, flush=True)

    # the client's functions with this character's values
    def setup(self):
        ui, g, a = self.ui, self.g, self.args
        for name, values in STOCK_VALUES.items():
            g[name] = lambda *_, _v=values: list(_v)
        cvars = {}

        def getcvar(name=None):
            return cvars.get(str(name).lower(), "0")

        def setcvar(name=None, value=None, *_):
            cvars[str(name).lower()] = ui.lua.tostring(value) if value is not None else "0"
        cvars.update({"useuiscale": "0", "uiscale": "1", "gxresolution": "1365x768", "synchronizesettings": "1", "lastcharacterindex": "0",
                      "scriptprofile": "0", "scripterrors": "0"})
        g["GetCVar"], g["SetCVar"], g["RegisterCVar"] = getcvar, setcvar, lambda n=None, v="0", *_: cvars.setdefault(str(n).lower(), v or "0")
        g["GetCVarBool"] = lambda n=None: 1 if getcvar(n) not in ("0", "") else None
        g["GetCVarInfo"] = lambda n=None: [getcvar(n), "0", 0, 1, 1, None] if str(n).lower() in cvars else None
        g["UnitName"] = lambda u=None: ["Tester", None] if u == "player" else None
        for f in ("UnitExists", "UnitIsPlayer", "UnitGUID"):
            v = STOCK_VALUES[f]
            g[f] = lambda u=None, _v=v: list(_v) if u == "player" else None
        g["UnitIsUnit"] = lambda x=None, y=None: 1 if x == y else None
        g["UnitLevel"] = lambda u=None: self.args.level
        g["UnitClass"] = lambda u=None: [a.klass.capitalize(), a.klass] if u == "player" else None
        if "UnitClassBase" in self.names:
            g["UnitClassBase"] = g["UnitClass"]
        g["UnitRace"] = lambda u=None: ["Night Elf", "NightElf"]
        g["LoadAddOn"] = lambda n=None: self.load_addon(n)
        g["IsAddOnLoaded"] = lambda n=None: 1 if str(n).lower() in self.addons else None
        self.addons = set()
        g["GetInventorySlotInfo"] = lambda n=None: [1, "Interface\\PaperDoll\\UI-PaperDoll-Slot-Head", None]
        g["GetSpellTabInfo"] = lambda i=1: ["General", "Interface\\Icons\\INV_Misc_Book_09", 0, 0, 0, 0]
        localized = {}

        def fill(t=None, female=None):
            for token, name in localized.items():
                t.set(token, name)
        g["FillLocalizedClassList"] = fill
        def level_up(level):  # as the client does: the event with the new level, then the unit's own field
            ui.fire("PLAYER_LEVEL_UP", level)
            self.args.level = int(level)
            ui.fire("UNIT_LEVEL", "player")
        g["SimLevelUp"] = level_up
        g["SimFire"] = lambda event, *args: ui.fire(event, *args)
        g["SimPrint"] = lambda *v: print("print:", *(ui.lua.tostring(x) for x in v))

        def portrait(texture=None, file=None, *_):
            ui.widget(texture).texture = file
        g["SetPortraitToTexture"] = portrait
        self.localized = localized
        for token in ("WARRIOR", "PALADIN", "HUNTER", "ROGUE", "PRIEST", "DEATHKNIGHT", "SHAMAN", "MAGE", "WARLOCK", "DRUID",
                      "BARBARIAN", "WITCHDOCTOR", "DEMONHUNTER", "WITCHHUNTER", "STORMBRINGER", "FLESHWARDEN", "GUARDIAN", "MONK",
                      "SONOFARUGAL", "RANGER", "PROPHET", "CHRONOMANCER", "PYROMANCER", "CULTIST", "NECROMANCER", "SUNCLERIC", "TINKER",
                      "REAPER", "WILDWALKER", "STARCALLER", "SPIRITMAGE"):
            localized[token] = token.capitalize()
        g["GetChatWindowInfo"] = lambda i=1: ["General", 14, 0, 0, 0, .25, 1 if i == 1 else None, 1, i if i < 2 else None, None]
        g["ChatFrame_OnHyperlinkShow"] = None
        self.spells = None
        if a.spells:
            self.spells = Dbc(os.path.join(a.spells, "Spell.dbc"))
            self.icons = Dbc(os.path.join(a.spells, "SpellIcon.dbc"))

        def spell_info(ident=None, *_):
            if type(ident) is str:
                m = re.search(r"spell:(\d+)", ident)
                ident = int(m.group(1)) if m else None
            if ident is None:
                return None
            if self.spells is None:
                return [f"Spell {ident}", "", "Interface\\Icons\\Spell_Nature_Lightning", 0, None, 0, 0, 0, 0]
            s = self.spells
            name = s.text(ident, 136)
            if not name:
                return None
            return [name, s.text(ident, 153) or "", self.icons.text(s.field(ident, 133), 1), s.field(ident, 42) or 0, None, 0, 1500, 0, 30]
        g["GetSpellInfo"] = spell_info
        g["GetSpellLink"] = lambda i=None, *_: f"|cff71d5ff|Hspell:{i}|h[{(spell_info(i) or ['?'])[0]}]|h|r"
        g["GetSpellTexture"] = lambda i=None, *_: (spell_info(i) or [None] * 3)[2]
        learned = [int(x) for x in a.learned.split(",") if x]
        g["IsSpellKnown"] = lambda i=None, *_: i in learned
        g["GetSpellName"] = lambda i=1, *_: spell_info(learned[int(i) - 1])[:2] if 1 <= i <= len(learned) else None
        g["SimLearn"] = lambda *ids: (learned.__setitem__(slice(None), [int(x) for x in ids]), ui.fire("SPELLS_CHANGED"))[2:]
        auras = {}  # spell id -> stacks; Spell.dbc says which are debuffs and which the client hides

        def unit_aura(harmful):
            def get(unit=None, index=1, *_):
                rows = [i for i in auras if unit == "player" and not self.spells.field(i, 4) & 0x80
                        and bool(self.spells.field(i, 4) & 0x4000000) == harmful]
                if not 1 <= index <= len(rows):
                    return None
                i = rows[int(index) - 1]
                name, rank, icon = spell_info(i)[:3]
                return [name, rank, icon, auras[i], None, 30, ui.now + 20, "player", None, None, i]
            return get
        g["UnitBuff"], g["UnitDebuff"] = unit_aura(False), unit_aura(True)
        g["UnitAura"] = lambda u=None, i=1, f="HELPFUL", *_: unit_aura("HARMFUL" in str(f).upper())(u, i)

        def set_aura(spell, stacks=0):
            auras.pop(int(spell), None)
            if stacks:
                auras[int(spell)] = int(stacks)
            ui.fire("UNIT_AURA", "player")
        g["SimAura"] = set_aura

        def link_lines(kind, ident):
            if kind == "spell" and self.spells:
                info = spell_info(ident)
                if not info:
                    return []
                lines = [(info[0], info[1])] if info[1] else [(info[0],)]
                desc = self.spells.text(ident, 170)
                return lines + ([(desc,)] if desc else [])
            return [(f"{kind} {ident}",), (f"Description of {kind} {ident}.",)]
        ui.link_lines = link_lines

    def load_addon(self, name):
        ui = self.ui
        toc = self.read(f"Interface\\AddOns\\{name}\\{name}.toc")
        if toc is None:
            return [None, "MISSING"]
        if name.lower() in self.addons:
            return 1
        self.addons.add(name.lower())
        self.load_toc(toc, f"Interface\\AddOns\\{name}")
        ui.fire("ADDON_LOADED", name)
        return 1

    def load_toc(self, toc, base):
        for line in toc.replace("\r", "").split("\n"):
            line = line.strip().lstrip("\xef\xbb\xbf")
            if line and not line.startswith("#"):
                self.ui.load_file(line, base)

    def boot(self):
        ui, started = self.ui, time.time()
        world = ui.new("WorldFrame", "WorldFrame")
        world.width, world.height = ui.W, ui.H
        ui.screen = world
        toc = self.read("Interface\\FrameXML\\FrameXML.toc")
        self.load_toc(toc, "Interface\\FrameXML")
        self.say(f"FrameXML loaded in {time.time() - started:.1f}s: {len(ui.widgets)} objects, {len(ui.errors)} errors")
        for event in ("VARIABLES_LOADED", "SPELLS_CHANGED", "PLAYER_LOGIN", "PLAYER_ENTERING_WORLD", "PLAYER_ALIVE"):
            ui.fire(event)
        ui.tick(times=3)

    # ---------------------------------------------------------------- the server's side of the talents
    def deliver(self, op, body):
        hexed, size = body.hex(), 200
        parts = [hexed[i:i + size] for i in range(0, len(hexed), size)] or [""]
        for i, part in enumerate(parts):
            self.ui.fire("CHAT_MSG_ADDON", "COA1", f"{op}\t{i + 1}\t{len(parts)}\t{part}", "WHISPER", "Tester")

    def send_state(self, known, slot=0, slots=20):
        self.deliver("A", struct.pack("<II", slot, slots))
        self.deliver("K", struct.pack("<I", len(known)) + b"".join(struct.pack("<IIIBII", e, r, 0, 0, 0, 0) for e, r in known))

    def required(self, entry_id):
        entries = self.ui.lua.G.get("COA_TALENT_DATA").get("Entries")
        entry = entries.get(entry_id)
        ids = entry.get("RequiredIDs") if entry else None
        return {v for v in (ids.get(i) for i in (1, 2, 3)) if v} if ids else set()

    def with_free_entries(self, build):
        """The build with the free entries it grants, as the server's SlotKnownEntries adds them."""
        entries = {k: v for k, v in self.ui.lua.G.get("COA_TALENT_DATA").get("Entries").d.items()}
        known = {e: r for e, r in build if r}
        ids = list(known) + [e for e, _ in self.known]
        spec = next((entries[e].get("SpecID") for e in ids if e in entries and entries[e].get("SpecID")), 0)
        class_id = next((entries[e].get("ClassID") for e in ids if e in entries), None)
        free = [(k, v) for k, v in entries.items() if v.get("ClassID") == class_id and v.get("SpecID") in (0, spec)
                and not v.get("AECost") and not v.get("TECost") and not v.get("Group")
                and v.get("RequiredLevel") <= self.args.level]
        changed = True
        while changed:
            changed = False
            for k, _ in free:
                if k not in known and not self.required(k) - set(known):
                    known[k], changed = 1, True
        return list(known.items())

    def answer(self):
        """Answers the messages the window sent: q = state, u = upload (checked like the
        server: an entry needs the entries it requires)."""
        sent, self.ui.sent = self.ui.sent, []
        for prefix, msg, _, _ in sent:
            if prefix != "COA1":
                continue
            fields = msg.split("\t")
            if fields[0] == "q":
                self.send_state(self.known)
            elif fields[0] == "u":
                self.upload = (self.upload if fields[1] != "1" else "") + fields[3]
                if fields[1] == fields[2]:
                    raw = bytes.fromhex(self.upload)
                    n = struct.unpack_from("<I", raw)[0]
                    build = [struct.unpack_from("<II", raw, 4 + i * 21) for i in range(n)]
                    build = self.with_free_entries(build)
                    refused = next((e for e, _ in build if self.required(e) - {k for k, r in build if r}), None)
                    if refused:
                        self.say(f"* server refused entry {refused}: it requires {sorted(self.required(refused))}")
                        self.deliver("U", b"CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE\0\0" + struct.pack("<II", refused, 1))
                        continue
                    self.known = build
                    self.deliver("U", b"CA_UPDATE_ENTRIES_OK\0\0" + struct.pack("<II", 0, 0))
                    self.send_state(self.known)
        return sent

    # ---------------------------------------------------------------- reports
    def report_errors(self, since=0, top=60):
        seen, other = {}, 0
        for where, msg, tb in self.ui.errors[since:]:
            if not self.args.all and "CoA" not in where + msg + tb:
                other += 1  # stock interface code meeting the mock's empty answers
                continue
            seen.setdefault(msg, [0, where, tb])[0] += 1
        if other:
            self.say(f"({other} errors in stock interface files, from the mock's answers; --all shows them)")
        for msg, (count, where, tb) in list(seen.items())[:top]:
            self.say(f"* {count}x {msg}\n    in {where}")
            for line in tb.split("\n")[:self.args.trace]:
                if line:
                    self.say("   " + line)
        return len(seen)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("client")
    p.add_argument("patch")
    p.add_argument("cache")
    p.add_argument("--class", dest="klass", default="NECROMANCER")
    p.add_argument("--level", type=int, default=60)
    p.add_argument("--known", default="")
    p.add_argument("--learned", default="", help="spell ids in the spell book")
    p.add_argument("--spells")
    p.add_argument("--script", action="append", default=[])
    p.add_argument("--dump")
    p.add_argument("--trace", type=int, default=6)
    p.add_argument("--all", action="store_true", help="also show errors that do not involve the patch")
    p.add_argument("--child-first", action="store_true")
    p.add_argument("--art", action="store_true", help="check every texture against the client's archives")
    args = p.parse_args()

    def run():
        s = Session(args)
        ui, g = s.ui, s.g
        s.known = [tuple(int(x) for x in k.split(":")) for k in args.known.split(",") if k]
        s.upload = ""
        s.boot()
        s.say("\n=== errors while loading and logging in")
        n = s.report_errors()
        s.say("\n=== load messages")
        for line in dict.fromkeys(ui.log):
            s.say("  " + line[:200])
        s.known = s.with_free_entries(s.known)  # the server grants these at login
        s.answer()
        ui.tick(times=3)
        mark = len(ui.errors)
        try:
            ui.lua.callv(g.get("ToggleTalentFrame"), [], "ToggleTalentFrame")
        except LuaError as e:
            ui.fail(e, "ToggleTalentFrame")
        ui.tick(times=5)
        s.answer()
        ui.tick(times=20)
        s.say("\n=== errors opening the window")
        n += s.report_errors(mark)
        for path in args.script:
            mark = len(ui.errors)
            ui.run_lua(open(path, encoding="latin-1").read(), os.path.basename(path))
            ui.tick(times=5)
            s.answer()
            ui.tick(times=20)
            s.say(f"\n=== errors in {path}")
            n += s.report_errors(mark)
            for line in ui.log:
                if line.startswith("print: "):
                    s.say(line)
        frame = g.get("CoATalentFrame")
        lines = ui.dump(frame.w) if isinstance(frame, Table) and frame.w.visible() else ["the window is not visible"]
        if args.dump:
            with open(args.dump, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        s.say(f"\n=== the window: {len(lines)} lines" + (f" in {args.dump}" if args.dump else ""))
        if not args.dump:
            s.say("\n".join(lines[:150]))
        if ui.unknown_api:
            s.say("\n=== C functions answered with nil: " + ", ".join(f"{k} x{v}" for k, v in sorted(ui.unknown_api.items())))
        s.say("widget methods not in Wow.exe: " + ", ".join(sorted(ui.dropped)))
        if args.art:
            check_art(s, frame)
        return 1 if n else 0
    sys.exit(in_big_stack(run))


def check_art(s, frame):
    frames = [frame] + [s.g.get(n) for n in ("CoAResourceSegmentBar", "CoAResourceBar", "CoAResourceOrb", "CoAMultiCastActionBarFrame",
                                             "SpellActivationOverlayFrameOld")]
    used, todo = set(), [f.w for f in frames if isinstance(f, Table)]
    while todo:
        w = todo.pop()
        todo.extend(w.children)
        used.update(r.texture for r in w.regions if r.kind == "Texture" and isinstance(r.texture, str) and r.texture)
    archives = [rd for _, rd in open_archives(os.path.join(s.args.client, "Data"))]
    missing = []
    for t in sorted(used):
        path = re.sub(r"(?i)\.(blp|tga)$", "", t.replace("/", "\\")) + ".blp"
        tga = path[:-4] + ".tga"
        if not any(norm(x) in s.patch_names or any(a.has(x) for a in archives) for x in (path, tga)):
            missing.append(t)
    s.say(f"\n=== art: {len(used)} textures set in the window, {len(missing)} not in any archive")
    for t in missing:
        s.say("  " + t)


if __name__ == "__main__":
    main()
