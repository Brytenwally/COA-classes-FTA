"""Adapts the addon CompactRaidFrame (retail-style raid frames for 3.3.5) to the CoA classes and our client patch.

    python adapt.py <unmodified CompactRaidFrame folder> <new folder, must not exist>

Source: https://github.com/RomanSpector/CompactRaidFrame, commit 2081b167 (version 1.2.2). It has no licence file: the
adapted addon is not in this repository, only this script. Every replacement checks that it finds its text, so another
version stops here instead of being half changed. The result's folder must be named CompactRaidFrame (its art paths,
DragonUI and SquidBots use the name). Test: simraidframes.py.
"""
import glob as _glob,os,re,shutil,sys
if len(sys.argv)!=3: sys.exit(__doc__)
SRC,OUT=sys.argv[1:]
if os.path.exists(OUT): sys.exit(OUT+' exists already')
shutil.copytree(SRC,OUT,ignore=shutil.ignore_patterns('.git*'))
R=OUT.rstrip('/\\')+'/'
class glob:
    glob=staticmethod(lambda *a,**k:sorted(p.replace('\\','/') for p in _glob.glob(*a,**k)))
def rd(p): return open(R+p,'rb').read().decode('utf-8-sig')
def wr(p,s): open(R+p,'wb').write(s.encode('utf-8'))
def sub(p,a,b,n=1):
    s=rd(p); c=s.count(a); assert c==n,(p,a[:60],c); wr(p,s.replace(a,b))
def cut(p,a,b):   # from a up to (not including) b; b None = end
    s=rd(p); i=s.index(a); j=len(s) if b is None else s.index(b,i); wr(p,s[:i]+s[j:])
nl=lambda s:s.replace('\r\n','\n')
for p in glob.glob('**/*.lua',root_dir=R,recursive=True)+glob.glob('**/*.xml',root_dir=R,recursive=True)+['CompactRaidFrame.toc']:
    if p.startswith('Libs/') and 'LibCUFAuras' not in p: continue
    wr(p,nl(rd(p)))

wr('Env.lua','''-- CoA: a private place for this addon's helpers. It brings its own Mixin, C_Timer, CreateColor, IsInRaid, Enum, ...;
-- the CoA talent window (patch-O) has functions of the same names that work differently, and replacing them breaks it.
-- Every file of the addon starts with setfenv(1, CompactRaidFrameEnv): what it defines stays in here, except the names
-- other addons and the XML files use (the raid frames' own).
local _G = _G;
local EXPORTED = { "^Compact", "^DefaultCompact", "^CUF_", "^CRF", "RaidProfile", "CUFProfiles", "^FlowContainer_",
    "^RaidOptionsFrame_UpdatePartyFrames$" };

local function IsExported(name)
    if ( type(name) ~= "string" ) then
        return false;
    end
    for i = 1, #EXPORTED do
        if ( name:find(EXPORTED[i]) ) then
            return true;
        end
    end
    return false;
end

local env = setmetatable({}, {
    __index = _G,
    __newindex = function(self, name, value)
        if ( IsExported(name) ) then
            _G[name] = value;
        else
            rawset(self, name, value);
        end
    end,
});
CompactRaidFrameEnv = env;

-- Tables the addon would otherwise share with the client and write into: its own, which still read the client's.
for _, name in ipairs({ "C_Map", "C_PvP", "C_PartyInfo", "C_IncomingSummon", "C_Texture", "Enum", "SOUNDKIT",
    "LOSS_OF_CONTROL_STORAGE", "ATLAS_INFO_STORAGE" }) do
    local shared = _G[name];
    rawset(env, name, setmetatable({}, { __index = type(shared) == "table" and shared or nil }));
end
''')

wr('CoA.lua','''setfenv(1, CompactRaidFrameEnv);
-- Conquest of Azeroth classes (12 and up): what the addon only knows for the stock classes.

-- Buffs. The addon has a list per stock class of the buffs worth showing. For a CoA class: the buffs you cast that run
-- out. The long ones (over two minutes) only out of combat, or they take the few places of the heals over time.
-- On your own frame only buffs you have also cast on somebody else: the others are your procs and stances.
local FIRST_COA_CLASS = 12;
local LONG_BUFF = 120;
local _, _, classID = UnitClass("player");
local STOCK = { WARRIOR = true, PALADIN = true, HUNTER = true, ROGUE = true, PRIEST = true, DEATHKNIGHT = true,
    SHAMAN = true, MAGE = true, WARLOCK = true, DRUID = true };

function CoA_IsClassToken(token)
    return token ~= nil and not STOCK[token];
end

local isCoA;
if ( type(classID) == "number" ) then
    isCoA = classID >= FIRST_COA_CLASS;
else
    isCoA = CoA_IsClassToken(select(2, UnitClass("player")));
end

function CoA_IsPlayerCoA()
    return isCoA;
end

local function SharedBuffs()
    if ( type(_G.CompactRaidFrameCoADB) ~= "table" ) then
        _G.CompactRaidFrameCoADB = {};
    end
    local db = _G.CompactRaidFrameCoADB;
    db.sharedBuffs = db.sharedBuffs or {};
    return db.sharedBuffs;
end

local function IsMine(caster)
    return caster == "player" or caster == "pet" or caster == "vehicle";
end

-- Called for every buff of a group member; remembers the ones you can give to others.
function CoA_CanApplyBuff(unit, spellID, duration, caster)
    if ( not isCoA or not IsMine(caster) or not spellID or not duration or duration <= 0 ) then
        return false;
    end
    local shared = SharedBuffs();
    if ( not UnitIsUnit(unit, "player") ) then
        if ( not shared[spellID] and UnitIsPlayer(unit) ) then
            shared[spellID] = true;
        end
    elseif ( not shared[spellID] ) then
        return false;
    end
    return duration <= LONG_BUFF or not UnitAffectingCombat("player");
end

-- The short ones first.
function CoA_BuffPriority(duration)
    return duration <= LONG_BUFF and 2 or 1;
end

-- In no 3.3.5 client; the addon's tooltips call it.
function GameTooltip_SetTitle(tooltip, text)
    tooltip:SetText(text, 1, 1, 1);
end

-- Roles. Your own comes from your specialization (the table of the Dungeon Finder). Nobody can ask the server for
-- the specialization of somebody else: theirs is the Dungeon Finder role, or none.
function CoA_PlayerRole()
    local compat, advancement = _G.CoACompat, _G.C_CharacterAdvancement;
    if not ( isCoA and compat and compat.RolesOfSpec and advancement and advancement.GetActiveChrSpec ) then
        return;
    end
    local spec = advancement.GetActiveChrSpec();
    if ( not spec or spec == 0 ) then
        return;
    end
    local tank, healer, damage = compat.RolesOfSpec(spec);
    if ( healer and damage and _G.GetLFGRoles ) then
        local _, _, asHealer, asDamage = _G.GetLFGRoles(); -- both are possible: the one ticked
        healer = asHealer and not asDamage;
    end
    return tank and "TANK" or healer and "HEALER" or "DAMAGER";
end
''')

# --- every file of the addon in the private environment
for p in glob.glob('**/*.lua',root_dir=R,recursive=True):
    if p in('Env.lua','CoA.lua') or p.startswith('Locales/') or (p.startswith('Libs/') and 'LibCUFAuras' not in p): continue
    s=rd(p); wr(p,'setfenv(1, CompactRaidFrameEnv);'+('' if s.startswith('\n') else '\n')+s)
sub('CompactRaidFrame.toc','\nembeds.xml','\nEnv.lua\nembeds.xml')
sub('CompactRaidFrame.toc','Dependence\\load.xml','CoA.lua\nDependence\\load.xml')
sub('CompactRaidFrame.toc','## SavedVariables: CompactRaidFrameDB','## SavedVariables: CompactRaidFrameDB, CompactRaidFrameCoADB')
sub('CompactRaidFrame.toc','## Version: 1.2.2','## Version: 1.2.2-CoA2')
sub('CompactRaidFrame.toc','## Title: Compact Raid Frames','## Title: Compact Raid Frames |cff1784d1(CoA)|r')

# --- locales: never replace a text the client has
for p in glob.glob('Locales/*.lua',root_dir=R):
    s=rd(p)
    s='local _G = _G;\nsetfenv(1, setmetatable({}, { __index = _G, __newindex = function(_, k, v) if ( _G[k] == nil or CompactRaidFrameTexts[k] ) then _G[k] = v; CompactRaidFrameTexts[k] = true; end end }));\n'+s
    if p.endswith('enUS.lua'): s='CompactRaidFrameTexts = {};\n'+s
    wr(p,s)

# --- XML: helpers out of the private place, own names for templates the client or patch-O may have
E='CompactRaidFrameEnv.'
T={t:'CRF_'+t for t in('BackdropTemplate','DialogBorderNoCenterTemplate','DialogBorderDarkTemplate','UIMenuButtonStretchTemplate','UIPanelInfoButton','HorizontalSliderTemplate')}
for p in glob.glob('**/*.xml',root_dir=R,recursive=True):
    if p.startswith('Libs/'): continue
    s=rd(p)
    s=re.sub(r'(?<![\w.])(Mixin\(|NineSlicePanelMixin\b|BackdropTemplateMixin\b|UIMenuButtonStretchMixin\b|SOUNDKIT\.|C_PartyInfo\.|UnitIsGroupLeader\(|UnitIsGroupAssistant\(|IsEveryoneAssistant\(|SetEveryoneIsAssistant\()',lambda m:E+m[1],s)
    s=s.replace('_G["BACKDROP_SLIDER_8_8"]',E+'BACKDROP_SLIDER_8_8')
    for a,b in T.items():
        s=re.sub(r'((?:name|inherits)="(?:[^"]*[, ])?)'+a+r'(?=[",])',lambda m:m[1]+b,s)
    wr(p,s)
# 3.3.5 has no GameTooltip_SetTitle
for p in glob.glob('**/*.xml',root_dir=R,recursive=True):
    if p.startswith('Libs/'): continue
    s=rd(p); wr(p,re.sub(r'(?<![\w.])GameTooltip_SetTitle\(',E+'GameTooltip_SetTitle(',s))
# unused (the client keeps its own UIPanelButtonTemplate) and names functions 3.3.5 doesn't have
cut('Templates/SharedUIPanelTemplates.xml','  <Button name="UIPanelButtonTemplate"','  <Frame name="CRF_DialogBorderNoCenterTemplate"')
sub('Templates/load.xml','  <Include file="SecureUIPanelTemplates.xml" />\n','')

# --- widget methods: add what is missing, replace nothing; SetAtlas is the addon's own function
p='Dependence/SharedExtendedMethods.lua'; s=rd(p)
s,n=re.subn(r'(?m)^function (Frame|Button|Slider|Texture|StatusBar|FontString|ScrollFrame|CheckButton)\.__index:(\w+)\(([^)]*)\)(.*?)end$',
  lambda m:'' if 'Atlas' in m[2] else f'{m[1]}.__index.{m[2]} = {m[1]}.__index.{m[2]} or function(self{", "+m[3].strip() if m[3].strip() else ""}){m[4]}end',s)
assert n>35,n
s=s.replace('local function Method_SetAtlas(self','function CRF_SetAtlas(self')
s=s.replace('local function Method_GetAtlas(self)\n    return self.atlasName\nend\n','')
s=s.replace('    self.atlasName = atlasName;\n','')
wr(p,s)
s=rd('CompactUnitFrame.lua'); s,n=re.subn(r'frame\.centerStatusIcon\.texture:SetAtlas\(',"CRF_SetAtlas(frame.centerStatusIcon.texture, ",s); assert n==3; wr('CompactUnitFrame.lua',s)
sub('Dependence/NineSlice.lua','piece:SetAtlas(atlasName, true)','CRF_SetAtlas(piece, atlasName, true)')

# --- own timer: private, and a timer set from a callback is no longer lost
s=rd('Dependence/C_TimerAugment.lua')
i=s.index('if ( C_Timer ) then return end'); j=s.index('--Creates and starts a ticker')
s=s[:i]+'''local TickerPrototype = {};
local TickerMetatable = { __index = TickerPrototype, __metatable = true };

-- CoA: the addon's own, whatever C_Timer the client has (rawset: not the client's).
local schedule = {};
local timerFrame = CreateFrame("Frame");
timerFrame:Hide();
timerFrame:SetScript("OnUpdate", function(self)
    local now = GetTime();
    local due = {};
    for i = #schedule, 1, -1 do
        if ( schedule[i].timestamp <= now ) then
            tinsert(due, 1, tremove(schedule, i));
        end
    end
    if ( #schedule == 0 ) then
        self:Hide();
    end
    for i = 1, #due do
        securecall(due[i].callback);
    end
end);

rawset(CompactRaidFrameEnv, "C_Timer", {});

C_Timer.After = function(duration, callback)
    tinsert(schedule, { timestamp = GetTime() + duration, callback = callback });
    timerFrame:Show();
end

'''+s[j:]
wr('Dependence/C_TimerAugment.lua',s)

# --- advertising
s=rd('CUFProfiles/CUFProfilesAPI.lua'); i=s.index('	if ( not ROMANSPECTOR_DISCORD )'); j=s.index('	CompactUnitFrameProfiles_OnEvent(CompactUnitFrameProfiles, "COMPACT_UNIT_FRAME_PROFILES_LOADED")')
wr('CUFProfiles/CUFProfilesAPI.lua',s[:i]+s[j:])
s=rd('Dependence/API.lua'); i=s.index('------------------------------------------------------------------------------------\nStaticPopupDialogs["CUF_CLICK_LINK_CLICKURL"]'); wr('Dependence/API.lua',s[:i].rstrip()+'\n')

# --- roles
sub('Dependence/API.lua','''    return LibGTConvertRole[LibGT:GetUnitRole("player")] or "NONE";''','''    return CoA_PlayerRole() or LibGTConvertRole[LibGT:GetUnitRole("player")] or "NONE";''')
sub('Dependence/API.lua','''        if ( damager ) then
            role = "DAMAGER";''','''        if ( damager ) then
            role = "DAMAGER";
        elseif ( CoA_IsClassToken(class) ) then
            role = UnitIsUnit(unit, "player") and CoA_PlayerRole() or nil;''')

# --- buffs
L='Libs/LibCUFAuras-1.0/'
sub(L+'LibCUFAuras-1.0.lua','lib.UNIT_CAN_APPLY_AURAS[select(2, UnitClass("player"))];','lib.UNIT_CAN_APPLY_AURAS[select(2, UnitClass("player"))] or {};')
sub(L+'LibCUFAuras-1.0.lua','''                                ( CanApplyAuras[name] and CanApplyAuras[name].canApplyAura )
''','''                                ( CanApplyAuras[name] and CanApplyAuras[name].canApplyAura )
                                    or ( filterType == "HELPFUL" and CoA_CanApplyBuff(unitID, spellID, duration, unitCaster) )
''')
sub(L+'LibCUFAuras-1.0.lua','''        priorityIndex = GetAuraPriority(spellName, spellID),
''','''        priorityIndex = ( canApplyAura and CoA_IsPlayerCoA() ) and CoA_BuffPriority(duration) or GetAuraPriority(spellName, spellID),
''')
sub(L+'CanApplyAura.lua','''lib.UNIT_CAN_APPLY_AURAS = UNIT_CAN_APPLY_AURAS;
''','''UNIT_CAN_APPLY_AURAS[PLAYER_CLASS] = UNIT_CAN_APPLY_AURAS[PLAYER_CLASS] or {}; -- CoA classes have no list
lib.UNIT_CAN_APPLY_AURAS = UNIT_CAN_APPLY_AURAS;
''')
# a spell the client doesn't have must not stop the file
for f in('CanApplyAura.lua','SpellGetVisibilityInfo.lua'):
    s=rd(L+f)
    s=re.sub(r'(?m)^local GetSpellInfo\s*= GetSpellInfo;\n','',s)
    a='if ( version > 1 ) then return end\n'; assert a in s,f
    s=s.replace(a,a+'\nlocal ClientSpellInfo = GetSpellInfo;\nlocal function GetSpellInfo(spellID)\n    return ClientSpellInfo(spellID) or "#"..tostring(spellID);\nend\n',1)
    wr(L+f,s)

os.remove(R+'Templates/SecureUIPanelTemplates.xml')

# --- combat: the client blocks Show/Hide of the unit frames. Frames of a group get the secure unit watch the single
# frames have already: it shows and hides them in combat too. The addon's own Show/Hide only out of combat.
sub('CompactUnitFrame.lua','''        frame.unitExists = true;
        frame:Show();''','''        frame.unitExists = true;
        if ( not InCombatLockdown() and not frame:IsShown() ) then
            frame:Show();
        end''')
sub('CompactUnitFrame.lua','''        CompactUnitFrame_ClearWidgetSet(frame);
        frame:Hide();''','''        CompactUnitFrame_ClearWidgetSet(frame);
        if ( not InCombatLockdown() and frame:IsShown() ) then
            frame:Hide();
        end''')
sub('CompactRaidGroup.lua','''        CompactUnitFrame_SetUpdateAllEvent(unitFrame, "RAID_ROSTER_UPDATE");
''','''        CompactUnitFrame_SetUpdateAllEvent(unitFrame, "RAID_ROSTER_UPDATE");
        RegisterUnitWatch(unitFrame);
''')
sub('CompactPartyFrame.lua','''    self.title:SetText(PARTY);''','''    for i=1, MEMBERS_PER_RAID_GROUP do
        RegisterUnitWatch(_G[self:GetName().."Member"..i]);
    end

    self.title:SetText(PARTY);''')
# Changing the profile resizes and moves them: after combat (PLAYER_REGEN_ENABLED calls this again).
sub('CUFProfiles/CompactUnitFrameProfiles.lua','''function CompactUnitFrameProfiles_CheckAutoActivation()
''','''function CompactUnitFrameProfiles_CheckAutoActivation()
	if ( InCombatLockdown() ) then
		return;
	end
''')
