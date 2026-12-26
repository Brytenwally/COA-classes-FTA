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

-- After a change of specialization: the role buttons, and the ticked roles the new one can't play.
local function Refresh()
    local spec = CA.GetActiveChrSpec()
    if not spec or not IsCoAClass() then
        return
    end
    if LFG_UpdateAvailableRoles then
        LFG_UpdateAvailableRoles()
    end
    if not GetLFGMode or GetLFGMode() then
        return -- queued or in a dungeon: the roles stay
    end
    local canTank, canHeal, canDamage = Compat.RolesOfSpec(spec)
    local leader, tank, healer, damage = GetLFGRoles()
    local newTank, newHealer, newDamage = tank and canTank, healer and canHeal, damage and canDamage
    if not (newTank or newHealer or newDamage) then
        newTank, newHealer, newDamage = canTank, canHeal, canDamage
    end
    if (not newTank) ~= (not tank) or (not newHealer) ~= (not healer) or (not newDamage) ~= (not damage) then
        SetLFGRoles(leader, newTank, newHealer, newDamage)
    end
    if LFG_UpdateRoleCheckboxes then
        LFG_UpdateRoleCheckboxes()
    end
end
Compat.RefreshDungeonRoles = Refresh

local watcher = CreateFrame("Frame")
watcher:RegisterEvent("ASCENSION_KNOWN_ENTRIES_UPDATED")
watcher:RegisterEvent("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED")
watcher:SetScript("OnEvent", Refresh)
