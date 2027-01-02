-- CoA talent window compatibility layer: the Dungeon Finder roles of a CoA class. The client only knows the roles of
-- the stock classes; a CoA class has those of its specialization. The server applies the same rule
-- (src/shared/AscensionDungeonRoles.h).

local Compat = CoACompat
local CA = C_CharacterAdvancement
local FIRST_COA_CLASS = 12

local TANK = { [9] = true, [17] = true, [21] = true, [22] = true, [48] = true, [52] = true, [57] = true, [60] = true,
    [96] = true, [97] = true, [99] = true, [100] = true }
local HEALER = { [6] = true, [31] = true, [37] = true, [40] = true, [43] = true, [51] = true, [98] = true,
    [101] = true }
-- Fleshweaver and Grovekeeper: the two supports that queue as healer too. The other supports are damage.
local HEALER_OR_DAMAGE = { [25] = true, [58] = true }

-- Tank, healer, damage: what a specialization may queue as. Without one: damage.
function Compat.RolesOfSpec(specID)
    if TANK[specID] then
        return true, false, false
    elseif HEALER[specID] then
        return false, true, false
    end
    return false, HEALER_OR_DAMAGE[specID] or false, true
end

-- How a specialization fights, for addons: CASTER, RANGED (shoots) or MELEE. From the bots' table
-- (mod-playerbots-COAFTA, CoaSpecialization.cpp, Profiles).
local CASTER = { [5] = true, [6] = true, [7] = true, [13] = true, [14] = true, [15] = true, [25] = true, [26] = true,
    [31] = true, [32] = true, [33] = true, [34] = true, [35] = true, [36] = true, [37] = true, [38] = true, [39] = true,
    [40] = true, [41] = true, [43] = true, [44] = true, [46] = true, [51] = true, [54] = true, [62] = true, [95] = true,
    [98] = true, [101] = true }
local RANGED = { [1] = true, [4] = true, [10] = true, [11] = true, [28] = true, [29] = true, [49] = true, [50] = true }

function Compat.StyleOfSpec(specID)
    return CASTER[specID] and "CASTER" or RANGED[specID] and "RANGED" or "MELEE"
end

local function IsCoAClass()
    local _, _, classID = UnitClass("player")
    if classID then
        return classID >= FIRST_COA_CLASS
    end
    return CA.GetActiveChrSpec() ~= nil
end

local stockAvailableRoles = GetAvailableRoles
function GetAvailableRoles(...)
    if IsCoAClass() then
        return Compat.RolesOfSpec(CA.GetActiveChrSpec())
    end
    return stockAvailableRoles(...)
end

-- The roles the player chose. The client keeps the choice itself, but drops what it thinks the class can't be; for a
-- class it doesn't know that is arbitrary (a Felsworn may only be a tank, a Sun Cleric only damage). So the choice is
-- kept here, and the client gets any role it takes: it only has to queue with one. The server turns a role the
-- specialization can't play into those it can, and knows the real choice from the message "l" (servers since 2026-12-27).
-- Some classes get no role at all from the client (Bloodmage), and it refuses to queue ("You must select at least one
-- role"): their requests go to the server as the messages "j" and "c", past the client's own functions.
local chosen
local LEADER_BIT, TANK_BIT, HEALER_BIT, DAMAGE_BIT = 1, 2, 4, 8
local stockGetRoles, stockSetRoles = GetLFGRoles, SetLFGRoles

local function Choice()
    if chosen then
        return chosen
    end
    local canTank, canHeal, canDamage = Compat.RolesOfSpec(CA.GetActiveChrSpec())
    local leader, tank, healer, damage = stockGetRoles()
    local choice = { leader = leader, tank = tank and canTank, healer = healer and canHeal, damage = damage and canDamage }
    if not (choice.tank or choice.healer or choice.damage) then
        choice.tank, choice.healer, choice.damage = canTank, canHeal, canDamage
    end
    return choice
end

local function ClientHasRole()
    local _, tank, healer, damage = stockGetRoles()
    return tank or healer or damage
end

local function Bits(choice)
    return (choice.leader and LEADER_BIT or 0) + (choice.tank and TANK_BIT or 0) + (choice.healer and HEALER_BIT or 0)
        + (choice.damage and DAMAGE_BIT or 0)
end

local function Push()
    local leader = chosen.leader
    local bits = Bits(chosen)
    stockSetRoles(leader, chosen.tank, chosen.healer, chosen.damage)
    if chosen.tank or chosen.healer or chosen.damage then
        if not ClientHasRole() then
            stockSetRoles(leader, true, true, true)
        end
    end
    if chosen.sent ~= bits then
        chosen.sent = bits
        Compat.Send("l\t" .. bits)
    end
    if LFG_UpdateRoleCheckboxes then
        LFG_UpdateRoleCheckboxes()
    end
end

function GetLFGRoles(...)
    if not IsCoAClass() then
        return stockGetRoles(...)
    end
    local choice = Choice()
    return choice.leader and true or false, choice.tank and true or false, choice.healer and true or false,
        choice.damage and true or false
end

function SetLFGRoles(leader, tank, healer, damage, ...)
    if not IsCoAClass() then
        return stockSetRoles(leader, tank, healer, damage, ...)
    end
    local canTank, canHeal, canDamage = Compat.RolesOfSpec(CA.GetActiveChrSpec())
    chosen = { leader = leader, tank = tank and canTank, healer = healer and canHeal, damage = damage and canDamage,
        sent = chosen and chosen.sent }
    Push()
end

-- Seen refusing to queue in game: always past the client, whatever roles it reports.
local REFUSED_CLASS = { [20] = true } -- Bloodmage

-- The roles to send past the client: nil when it can do it itself, or when none is chosen (it says so).
local function RolesPastClient()
    if not IsCoAClass() then
        return nil
    end
    local _, _, classID = UnitClass("player")
    if ClientHasRole() and not REFUSED_CLASS[classID] then
        return nil
    end
    local choice = Choice()
    return (choice.tank or choice.healer or choice.damage) and Bits(choice) or nil
end

local MAX_DUNGEONS = 40 -- an addon message has 255 characters
local dungeons = {}
hooksecurefunc("ClearAllLFGDungeons", function()
    dungeons = {}
end)
hooksecurefunc("SetLFGDungeon", function(dungeonID)
    if tonumber(dungeonID) and #dungeons < MAX_DUNGEONS then
        dungeons[#dungeons + 1] = tostring(dungeonID)
    end
end)

local stockJoin, stockRoleCheck = JoinLFG, CompleteLFGRoleCheck
function JoinLFG(...)
    local roles = RolesPastClient()
    if not roles or #dungeons == 0 then
        return stockJoin(...)
    end
    Compat.Send("j\t" .. roles .. "\t" .. table.concat(dungeons, ","))
end

function CompleteLFGRoleCheck(accept, ...)
    local roles = accept and RolesPastClient()
    if not roles then
        return stockRoleCheck(accept, ...)
    end
    Compat.Send("c\t" .. roles)
    return true
end

-- After a change of specialization, and when the window opens: the role buttons, and the ticked roles. Those the
-- specialization can't play go; with none left, all it can play are ticked.
local function Refresh()
    if not CA.GetActiveChrSpec() or not IsCoAClass() then
        return
    end
    if GetLFGMode and GetLFGMode() then
        if LFG_UpdateRolesChangeable then
            LFG_UpdateRolesChangeable()
        end
        return -- queued or in a dungeon: the roles stay
    end
    if LFG_UpdateAvailableRoles then
        LFG_UpdateAvailableRoles()
    end
    local canTank, canHeal, canDamage = Compat.RolesOfSpec(CA.GetActiveChrSpec())
    local choice = Choice()
    local tank, healer, damage = choice.tank and canTank, choice.healer and canHeal, choice.damage and canDamage
    if not (tank or healer or damage) then
        tank, healer, damage = canTank, canHeal, canDamage
    end
    SetLFGRoles(choice.leader, tank, healer, damage)
end
Compat.RefreshDungeonRoles = Refresh

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("PLAYER_LOGIN")
watcher:RegisterEvent("ASCENSION_KNOWN_ENTRIES_UPDATED")
watcher:RegisterEvent("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED")
watcher:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" and LFDParentFrame then
        LFDParentFrame:HookScript("OnShow", Refresh)
    end
    Refresh()
end)
