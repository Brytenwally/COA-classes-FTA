"""Runs the adapted CompactRaidFrame in the interface simulator: login, party, combat, raid of 10, groups, options.

    python simraidframes.py <stock interface files> <addon folder> <CLASS TOKEN> <specialization id>

Stock files: git clone https://github.com/wowgaming/3.3.5-interface-files. Errors in Interface\\FrameXML come from the
stand-in answers; none may name Interface\\AddOns\\CompactRaidFrame (PRIEST: IsEquippedItem is missing in the
simulator). BLOCKED must be empty. REPLACED must not list Mixin, C_Timer, SetAtlas, ...: those belong to patch-O. About 10 s a class.
"""
import sys,os,re,glob,time,argparse
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..','ui-sim'))
import simtalents as st
from minilua import LuaError,Table,in_big_stack
from uisim import UI
stock,addon,klass,spec=sys.argv[1:4]+[int(sys.argv[4])]; coa=klass not in('PRIEST','MAGE','WARRIOR')
files={}
for p in glob.glob(stock+'/**/*',recursive=True):
    if os.path.isfile(p): files[st.norm('Interface/FrameXML/'+os.path.relpath(p,stock))]=p
for p in glob.glob(addon+'/**/*',recursive=True):
    if os.path.isfile(p): files[st.norm('Interface/AddOns/CompactRaidFrame/'+os.path.relpath(p,addon))]=p
def read(path):
    p=files.get(st.norm(path)); return open(p,'rb').read().decode('latin-1') if p else None
allsrc=''.join(open(p,encoding='latin-1').read() for k,p in files.items() if 'FRAMEXML' in k and p.endswith(('.lua','.xml')))
defined=set(re.findall(r'function\s+(\w+)',allsrc))|set(re.findall(r'(?m)^\s*(\w+)\s*=',allsrc))
names=(set(re.findall(r'\b([A-Za-z]\w+)\s*\(',allsrc))-defined)
import uisim
alladd=''.join(open(p,encoding='latin-1').read() for p in files.values() if p.endswith(('.lua','.xml')))
names|=set(re.findall(r'"([A-Z][A-Z_]{6,})"',alladd))|set(re.findall(r':([A-Z][A-Z_]{6,})\(',alladd))|{'ADDON_LOADED'}
for v in uisim.PLAIN.values(): names|=set(v.split())
names|={a.split('_',2)[2] for a in dir(UI) if a.startswith('m_')}
names|=set(st.STOCK_VALUES)|set('GetMapZones UnitIsTapped UnitPlayerControlled UnitDetailedThreatSituation UnitThreatSituation GetCompanionInfo UnitInRaid UnitIsRaidOfficer GetPlayerMapPosition UnitAura UnitIsVisible CanInspect IsLoggedIn GetAddOnMetadata debugprofilestop'.split())
class S(st.Session):
    def __init__(s,a):
        s.args=a; s.read=read; s.patch_names=set(files); s.ui=UI(read,names); s.g=s.ui.lua.G.d; s.names=names; s.setup()
def run():
    a=argparse.Namespace(client='',patch='',cache='',level=70,klass=klass,spells=None,learned='',child_first=False,all=True,trace=7)
    s=S(a); ui,g=s.ui,s.g; L=ui.lua
    group={'player':('Tester',klass)}
    members=[('Alda','NECROMANCER'),('Bren','SUNCLERIC'),('Cato','PRIEST'),('Dima','TINKER'),('Edda','REAPER'),('Fynn','MONK'),('Gaia','WARRIOR'),('Hald','PROPHET'),('Ivor','CULTIST')]
    state={'raid':0,'party':0,'combat':None}
    def who(u):
        if u=='player': return group['player']
        m=re.fullmatch(r'(party|raid)(\d+)',str(u) if u else '')
        if not m: return None
        k,i=m[1],int(m[2])
        if k=='party': return members[i-1] if i<=state['party'] else None
        if state['raid'] and i<=state['raid']: return group['player'] if i==1 else members[i-2]
    guid=lambda u:'0x%016X'%(0x300+([m[0] for m in members]+['Tester']).index(who(u)[0])) if who(u) else None
    ids={k:12+i for i,k in enumerate('BARBARIAN WITCHDOCTOR DEMONHUNTER WITCHHUNTER STORMBRINGER FLESHWARDEN GUARDIAN MONK SONOFARUGAL RANGER CHRONOMANCER NECROMANCER PYROMANCER CULTIST STARCALLER SUNCLERIC TINKER PROPHET REAPER WILDWALKER SPIRITMAGE'.split())}
    g['UnitName']=lambda u=None:[who(u)[0],None] if who(u) else None
    g['UnitClass']=lambda u=None:[who(u)[1].capitalize(),who(u)[1],ids.get(who(u)[1],1)] if who(u) else None
    for f in('UnitExists','UnitIsPlayer','UnitIsConnected','UnitIsFriend','UnitInRange','UnitIsVisible'): g[f]=lambda u=None,v=None,*_,_f=f:1 if who(v if _f=='UnitIsFriend' else u) else None
    g['UnitGUID']=lambda u=None:guid(u)
    g['UnitIsUnit']=lambda x=None,y=None:1 if who(x) and who(x)==who(y) else None
    g['UnitHealth']=lambda u=None:80 if who(u) else 0
    g['UnitAffectingCombat']=lambda u=None:state['combat']
    g['GetNumPartyMembers']=lambda *_:state['party']; g['GetRealNumPartyMembers']=g['GetNumPartyMembers']
    g['GetNumRaidMembers']=lambda *_:state['raid']; g['GetRealNumRaidMembers']=g['GetNumRaidMembers']
    g['UnitInParty']=lambda u=None:1 if who(u) else None
    g['UnitInRaid']=lambda u=None:int(u[4:])-1 if u and state['raid'] and str(u).startswith('raid') and who(u) else (0 if u=='player' and state['raid'] else None)
    def roster(i=1,*_):
        m=who('raid%d'%i) if state['raid'] else None
        return [m[0],2 if i==1 else 0,(int(i)-1)//5+1,70,m[1].capitalize(),m[1],'Teldrassil',1,None,None,None] if m else None
    g['GetRaidRosterInfo']=roster
    g['IsPartyLeader']=lambda *_:1; g['IsRaidLeader']=lambda *_:1; g['UnitGroupRolesAssigned']=lambda u=None:[None,None,None]
    g['UnitPowerType']=lambda u=None:[0,'MANA']; g['UnitPlayerControlled']=lambda u=None:1; g['UnitIsTapped']=lambda u=None:None
    for f in('UnitInVehicle','UnitHasVehicleUI','UnitIsDead','UnitIsGhost','UnitIsDeadOrGhost','UnitThreatSituation','InCombatLockdown','UnitIsCharmed','UnitIsEnemy','UnitCanAttack','CanInspect','IsActiveBattlefieldArena','GetReadyCheckStatus','UnitIsRaidOfficer','GetPartyAssignment','UnitDetailedThreatSituation'): g[f]=lambda *_:None
    g['GetPartyLeaderIndex']=lambda *_:0; g['GetPlayerMapPosition']=lambda *_:[.5,.5]; g['GetMapZones']=lambda *_:['Teldrassil']
    g['UnitSelectionColor']=lambda *_:[0,1,0,1]; g['IsLoggedIn']=lambda *_:state.get('in')
    if coa: g['GetTalentInfo']=lambda *_:None
    auras={}
    def allf(*_):
        t=Table()
        i=0
        for w in ui.widgets:
            o=getattr(w,'t',None) or getattr(w,'table',None)
            if o is not None and 'healthBar' in o.d: i+=1; t.set(i,o)
        return t
    g['ALLF']=allf
    def aura(u=None,i=1,f='HELPFUL',*_):
        m=who(u); l=auras.get((m[0] if m else None,'HARMFUL' if 'HARMFUL' in str(f) else 'HELPFUL'),[])
        if isinstance(i,str): i=next((k+1 for k,x in enumerate(l) if x[0]==i),0)
        if not 1<=i<=len(l): return None
        n,sid,dur,cast=l[int(i)-1]; return [n,'','Interface\\Icons\\'+n,0,'Magic' if 'HARM' in str(f) else None,dur,ui.now+dur if dur else 0,cast,None,None,sid]
    g['UnitAura']=aura; g['UnitBuff']=lambda u=None,i=1,f='',*_:aura(u,i,'HELPFUL'); g['UnitDebuff']=lambda u=None,i=1,f='',*_:aura(u,i,'HARMFUL')
    s.boot(); base=len(ui.errors); print('stock+login errors (ignored):',base)
    if coa:   # stand-ins for patch-O's functions of the same names, and its class colours
        cols='\n'.join('RAID_CLASS_COLORS["%s"]={r=%.2f,g=.5,b=.25}'%(k,i/30) for k,i in ids.items())
        ui.run_lua(cols+'''
        for _,n in ipairs{"Mixin","CreateFromMixins","CreateColor","IsInRaid","IsInGroup","GetNumGroupMembers","GetNumSubgroupMembers","Clamp","Round","Lerp","GetTexCoordsForRole","UnitIsGroupLeader","CreateAtlasMarkup","WrapTextInColorCode"} do
          _G[n]=function() error("patch-O's "..n.." was called by the addon") end end
        for _,n in ipairs{"C_Timer","Enum","SOUNDKIT","C_Texture","C_PvP","C_Map","ColorMixin","NineSliceUtil","PixelUtil","AuraUtil","BackdropTemplateMixin","ATLAS_INFO_STORAGE"} do _G[n]={own=n} end
        local t=getmetatable(CreateFrame("Frame"):CreateTexture()).__index
        t.SetAtlas=function() error("patch-O SetAtlas") end; t.SetShown=function(s,v) if v then s:Show() else s:Hide() end end
        CoACompat={RolesOfSpec=function(id) if id==98 then return false,true,false elseif id==25 then return false,true,true elseif id==9 then return true,false,false end return false,false,true end}
        C_CharacterAdvancement={GetActiveChrSpec=function() return %d end}'''.replace('%d',str(spec)),'patchO')
        g['GetLFGRoles']=lambda *_:[None,None,1,None]
    ui.run_lua('BEFORE={} for k,v in pairs(_G) do BEFORE[k]=v end TEX=getmetatable(CreateFrame("Frame"):CreateTexture()).__index BT={} for k,v in pairs(TEX) do BT[k]=v end','snap')
    t=time.time(); mark=len(ui.errors); nlog=len(ui.log)
    s.load_addon('CompactRaidFrame'); print('addon loaded %.1fs'%(time.time()-t))
    # the client's combat rule: these calls on a secure frame, its parents or anchors are blocked
    blocked={}
    secure=re.compile(r'Compact(RaidFrame\d+|RaidGroup\d+(Member\d+)?|PartyFrame(Member\d+)?|RaidFrameManager|RaidFrameContainer)$|CompactRaidFrameManagerContainerResizeFrame$')
    def guard(name,f):
        def call(t=None,*v):
            w=ui.widget(t)
            fr=L.stack[-1].proto if L.stack else None  # the client's own secure state driver may
            if state['combat'] and w and w.name and secure.match(w.name) and not (fr and 'FrameXML\\Secure' in fr.chunk): blocked[w.name+':'+name]=blocked.get(w.name+':'+name,0)+1; return None
            return f(t,*v)
        return call
    for tab,_ in ui.methods.values():
        for n in 'Show Hide SetPoint ClearAllPoints SetAllPoints SetAttribute SetParent SetWidth SetHeight SetSize SetScale SetFrameLevel SetFrameStrata EnableMouse RegisterForClicks'.split():
            if n in tab.d: tab.d[n]=guard(n,tab.d[n])
    g['InCombatLockdown']=lambda *_:state['combat']
    def errs(tag):
        nonlocal mark
        e=ui.errors[mark:]; mark=len(ui.errors); seen=set(); print('==',tag,len(e),'errors')
        for w,m,tb in e:
            if m in seen: continue
            seen.add(m); print('  *',m[:220],'| in',w); print('     ','\n      '.join(tb.split('\n')[:5]))
    def fire(*e):
        print('fire',e,round(time.time()-t,1),flush=True); ui.fire(*e); ui.tick(times=1)
    for l in dict.fromkeys(ui.log[nlog:]): print('  log:',l[:170])
    errs('load')
    state['in']=1
    for e in('VARIABLES_LOADED','PLAYER_LOGIN','PLAYER_ENTERING_WORLD','PLAYER_ALIVE','COMPANION_UPDATE'): fire(e,'MOUNT') if e[0]=='C' else fire(e)
    errs('login')
    ui.run_lua('SimPrint("prof",GetNumRaidProfiles(),HasLoadedCUFProfiles(),GetActiveRaidProfile(),CompactUnitFrameProfiles.variablesLoaded,DEFAULT_CUF_PROFILE_NAME,CompactUnitFrameProfiles.selectedProfile, CompactRaidFrame.db)','p')
    ui.run_lua('''local c=0 for k,v in pairs(BEFORE) do if _G[k]~=v and k~="BEFORE" then SimPrint("REPLACED",k) end end
      for k,v in pairs(BT) do if TEX[k]~=v then SimPrint("REPLACED method",k) end end''','cmp'); errs('compare')
    state['party']=4
    auras[('Alda','HELPFUL')]=[('Renew',900001,12,'player'),('Fort',900002,1800,'player'),('Other',900003,12,'party2')]
    auras[('Tester','HELPFUL')]=[('Proc',900004,10,'player'),('Renew',900001,12,'player')]
    auras[('Bren','HARMFUL')]=[('Poly',118,10,'target'),('Dot',900009,10,'target')]
    ui.run_lua('CUF_CVar:SetValue("useCompactPartyFrames","1"); SetRaidProfileOption(GetActiveRaidProfile(),"useClassColors",true); SetRaidProfileOption(GetActiveRaidProfile(),"displayPowerBar",true); CompactUnitFrameProfiles_ApplyCurrentSettings()','opt')
    for e in('PARTY_MEMBERS_CHANGED','PARTY_LEADER_CHANGED','RAID_ROSTER_UPDATE'): fire(e)
    def show(tag):
        for u in('player','party1','party2','party3','party4')+tuple('raid%d'%i for i in range(1,11)): 
            if who(u): ui.fire('UNIT_AURA',u)
        ui.tick(times=1)
        errs(tag)
        ui.run_lua('''local n=0
        for _,f in ipairs(ALLF()) do if f.healthBar and f.unit and f.optionTable and f:IsVisible() then n=n+1
          local b="" for _,x in ipairs(f.buffFrames or {}) do if x:IsShown() then b=b.." "..tostring(x.icon:GetTexture()):gsub(".*\\\\\\\\","") end end
          local d="" for _,x in ipairs(f.debuffFrames or {}) do if x:IsShown() then d=d.." "..tostring(x.icon:GetTexture()):gsub(".*\\\\\\\\","") end end
          SimPrint(f:GetName() or "?",f.unit,f.name and f.name:GetText(),string.format("%.2f %.2f %.2f",f.healthBar:GetStatusBarColor()),"role",CompactRaidFrameEnv and CompactRaidFrameEnv.UnitGroupRoles(f.unit) or UnitGroupRoles(f.unit),"buffs"..b,"debuffs"..d) end end SimPrint(n,"frames")''','list'); errs('list')
    print('--- PARTY'); show('party')
    state['combat']=1; fire('PLAYER_REGEN_DISABLED'); print('--- PARTY in combat'); show('combat'); state['combat']=None; fire('PLAYER_REGEN_ENABLED')
    # somebody joins and leaves during the fight
    def fight(tag):
        state['combat']=1; fire('PLAYER_REGEN_DISABLED')
        for n in (state['raid']+1,state['raid']-1,state['raid']+1,state['raid']) if state['raid'] else ():
            state['raid']=n
            for e in('PARTY_MEMBERS_CHANGED','RAID_ROSTER_UPDATE','PARTY_LEADER_CHANGED'): fire(e)
        for e in('PARTY_MEMBERS_CHANGED','RAID_ROSTER_UPDATE','PLAYER_ENTERING_WORLD','UPDATE_ACTIVE_BATTLEFIELD'): fire(e)
        for u in('player','party1','raid2'): fire('UNIT_PET',u); fire('UNIT_FLAGS',u); fire('UNIT_NAME_UPDATE',u)
        print('BLOCKED in combat,',tag+':',dict(blocked)); blocked.clear(); state['combat']=None; fire('PLAYER_REGEN_ENABLED'); errs('fight '+tag)
    fight('party')
    state['raid']=8; state['party']=4
    for e in('PARTY_MEMBERS_CHANGED','RAID_ROSTER_UPDATE'): fire(e)
    print('--- RAID'); show('raid'); fight('raid')
    ui.run_lua('SetRaidProfileOption(GetActiveRaidProfile(),"keepGroupsTogether",true); CompactUnitFrameProfiles_ApplyCurrentSettings(); CompactRaidFrameManager_Toggle(CompactRaidFrameManager)','grp'); ui.tick(times=2); print('--- GROUPS'); show('groups'); fight('groups')
    ui.run_lua('InterfaceOptionsFrame_OpenToCategory(CompactUnitFrameProfiles) CompactUnitFrameProfiles:Show() CompactUnitFrameProfilesNewProfileDialog:Show()','options'); ui.tick(times=2); errs('options')
    ui.run_lua('CompactRaidFrameEnv.C_PartyInfo.DoCountdown(3)','count') if 'CompactRaidFrameEnv' in g else None
    ui.tick(.5,times=10); errs('countdown')
    for e in('PLAYER_TALENT_UPDATE','ACTIVE_TALENT_GROUP_CHANGED','PLAYER_REGEN_DISABLED','ZONE_CHANGED_NEW_AREA','PLAYER_TARGET_CHANGED'): fire(e)
    state['raid']=state['party']=0
    for e in('PARTY_MEMBERS_CHANGED','RAID_ROSTER_UPDATE'): fire(e)
    errs('leave group')
    print('unknown api:',dict(ui.unknown_api))
    print('chat:',[x for x in ui.log if 'yster' in x])
in_big_stack(run)
