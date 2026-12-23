-- CoA talent window compatibility layer: C_CharacterAdvancement and C_ClassInfo.
--
-- Data: COA_TALENT_DATA (written by tools/ui-port/talentdata.py from the merged DBCs).
-- State: the known entries, the active specialization slot and the reset credits the server sends; the
-- pending build (the player's unsaved changes) lives here. Saving uploads the whole build; the server
-- (src/engine/CoAClassService.cpp) checks it again and answers with the new known entries.
-- The checks below follow the server's: budgets, ranks, levels, required entries, tab investment.

local Compat = CoACompat
local CA = C_CharacterAdvancement
local Data = COA_TALENT_DATA or { Entries = {}, ClassTypes = {}, TabTypes = {}, Specs = {}, Essence = {} }
Compat.Data = Data

local FLAG_DEPRECATED = 0x1
local FLAG_CANNOT_BE_UNLEARNED = 0x4
local FLAG_DISABLED = 0x8
local FLAG_DEPRECATED = 0x1
local FLAG_HIDDEN = 0x800

local function HasFlag(entry, flag)
    return entry.Flags and bit.band(entry.Flags, flag) ~= 0
end

------------------------------------------------------------------------------------------------------
-- Indexes over the data.
------------------------------------------------------------------------------------------------------

local bySpell = {}       -- spell id -> entry
local byClass = {}       -- ChrClasses id -> array of entries, by ID
local classByToken = {}  -- class token -> class type row
local classByName = {}   -- CoA class name (upper) -> class type row
local specsByClass = {}  -- class token -> array of specs, by SortOrder
local specByID = {}
local identityOf = {}    -- entry id -> spec (the entry that marks the spec as chosen)

local function BuildIndexes()
    for _, row in pairs(Data.ClassTypes) do
        if row.Token then
            classByToken[row.Token] = row
        end
        if row.Name then
            classByName[row.Name:upper()] = row
        end
    end
    local ids = {}
    for id in pairs(Data.Entries) do
        ids[#ids + 1] = id
    end
    table.sort(ids)
    for _, id in ipairs(ids) do
        local entry = Data.Entries[id]
        local list = byClass[entry.ClassID]
        if not list then
            list = {}
            byClass[entry.ClassID] = list
        end
        list[#list + 1] = entry
        for _, spellID in ipairs(entry.Spells or {}) do
            if spellID ~= 0 and not bySpell[spellID] then
                bySpell[spellID] = entry
            end
        end
    end
    for _, spec in pairs(Data.Specs) do
        specByID[spec.ID] = spec
        local list = specsByClass[spec.Class]
        if not list then
            list = {}
            specsByClass[spec.Class] = list
        end
        list[#list + 1] = spec
        if spec.PassiveID and spec.PassiveID ~= 0 then
            identityOf[spec.PassiveID] = spec
        end
    end
    for _, list in pairs(specsByClass) do
        table.sort(list, function(a, b)
            if (a.SortOrder or 0) ~= (b.SortOrder or 0) then
                return (a.SortOrder or 0) < (b.SortOrder or 0)
            end
            return a.ID < b.ID
        end)
    end
end
BuildIndexes()

local function Entry(id)
    return id and Data.Entries[id]
end

local function MaxRank(entry)
    return entry.Spells and #entry.Spells or 0
end

local function IsPaid(entry)
    return (entry.AECost or 0) > 0 or (entry.TECost or 0) > 0
end

local function IsSelectableFree(entry)
    return not IsPaid(entry) and (entry.Group or 0) ~= 0
end

local function IsUsable(entry)
    return not HasFlag(entry, FLAG_DISABLED) and not HasFlag(entry, FLAG_DEPRECATED)
end

------------------------------------------------------------------------------------------------------
-- The player.
------------------------------------------------------------------------------------------------------

local function PlayerClassRow()
    local _, token = UnitClass("player")
    return token and classByToken[token]
end

local function PlayerClassID()
    local row = PlayerClassRow()
    return row and row.ClassID
end

local function PlayerLevel()
    return UnitLevel("player") or 1
end

local function ClassEntries()
    return byClass[PlayerClassID() or -1] or {}
end

-- The server's budget: the essence row with the highest level at or below the player's.
local function Budget(level)
    local rows = Data.Essence[PlayerClassID() or -1]
    if not rows then
        return 0, 0
    end
    local best
    for rowLevel in pairs(rows) do
        if rowLevel <= level and (not best or rowLevel > best) then
            best = rowLevel
        end
    end
    if not best then
        return 0, 0
    end
    return rows[best][1] or 0, rows[best][2] or 0
end

------------------------------------------------------------------------------------------------------
-- State from the server, and the pending build.
------------------------------------------------------------------------------------------------------

local state = {
    known = {},        -- entry id -> rank
    loaded = false,
    slot = 0,          -- active specialization slot, 0-based as the server sends it
    slotCount = 1,
    credits = {},      -- credit type -> count
    pending = {},      -- entry id -> rank, only where it differs from known
    filter = nil,      -- entry id -> true while a search is active
}
Compat.State = state

local function KnownRank(id)
    return state.known[id] or 0
end

local function PendingRank(id)
    local rank = state.pending[id]
    if rank == nil then
        return KnownRank(id)
    end
    return rank
end

local function SetPending(id, rank)
    if rank == KnownRank(id) then
        state.pending[id] = nil
    else
        state.pending[id] = rank
    end
end

local function HasPending()
    return next(state.pending) ~= nil
end

local function FirePendingUpdated()
    Compat.Fire("CHARACTER_ADVANCEMENT_PENDING_BUILD_UPDATED")
end

-- A new level brings points and unlocks talents: redraw the window. UnitLevel may still be the old one at
-- PLAYER_LEVEL_UP; UNIT_LEVEL follows once it is the new one.
local levelWatcher = CreateFrame("Frame")
levelWatcher:RegisterEvent("PLAYER_LEVEL_UP")
levelWatcher:RegisterEvent("UNIT_LEVEL")
levelWatcher:SetScript("OnEvent", function(_, event, unit)
    if event == "PLAYER_LEVEL_UP" or unit == "player" then
        FirePendingUpdated()
    end
end)

-- Points spent, as the server counts them: AE for class-tree entries, TE for spec entries, per rank,
-- each rank spell counted once.
local function Spent(rankOf)
    local ae, te = 0, 0
    local charged = {}
    for _, entry in ipairs(ClassEntries()) do
        if IsPaid(entry) then
            local ranks = math.min(rankOf(entry.ID), MaxRank(entry))
            for index = 1, ranks do
                local spellID = entry.Spells[index]
                if not charged[spellID] then
                    charged[spellID] = true
                    if (entry.SpecID or 0) ~= 0 then
                        te = te + (entry.TECost or 0)
                    else
                        ae = ae + (entry.AECost or 0)
                    end
                end
            end
        end
    end
    return ae, te
end

-- The chosen specialization: the spec whose identity entry is known; failing that, the spec of a known
-- paid spec entry.
local function ChrSpecOf(rankOf)
    local row = PlayerClassRow()
    if not row then
        return nil
    end
    for _, spec in ipairs(specsByClass[row.Token] or {}) do
        if spec.PassiveID and rankOf(spec.PassiveID) > 0 then
            return spec.ID
        end
    end
    for _, entry in ipairs(ClassEntries()) do
        if (entry.SpecID or 0) ~= 0 and IsPaid(entry) and rankOf(entry.ID) > 0 then
            return entry.SpecID
        end
    end
    return nil
end

local function ActiveChrSpec()
    return ChrSpecOf(KnownRank)
end

local function InSameTree(entry, other)
    local classTree = (entry.SpecID or 0) == 0
    if ((other.SpecID or 0) == 0) ~= classTree then
        return false
    end
    return classTree or other.SpecID == entry.SpecID
end

-- Points invested in the entry's tree by entries gated lower than it (the server's TabInvestmentShortfall).
local function Invested(entry, rankOf)
    local classTree = (entry.SpecID or 0) == 0
    local threshold = classTree and (entry.RequiredAEInvestment or 0) or (entry.RequiredTEInvestment or 0)
    local total = 0
    for _, other in ipairs(ClassEntries()) do
        local rank = rankOf(other.ID)
        if rank > 0 and InSameTree(entry, other) then
            local otherThreshold = classTree and (other.RequiredAEInvestment or 0) or (other.RequiredTEInvestment or 0)
            if threshold == 0 or otherThreshold < threshold then
                total = total + (classTree and (other.AECost or 0) or (other.TECost or 0)) * rank
            end
        end
    end
    return total, threshold
end

local function MeetsInvestment(entry, rankOf)
    local total, threshold = Invested(entry, rankOf)
    return threshold == 0 or threshold <= total
end

local function MeetsRequirements(entry, rankOf)
    for _, requiredID in ipairs(entry.RequiredIDs or {}) do
        if requiredID ~= 0 and rankOf(requiredID) == 0 then
            return false, requiredID
        end
    end
    return true
end

-- Free automatic entries (the top of 19 spec trees is one) count when their own conditions are met: the server
-- grants those by itself.
local function IsLinkLearned(id, rankOf)
    if rankOf(id) > 0 then
        return true
    end
    local entry = Entry(id)
    return entry ~= nil and not IsPaid(entry) and not IsSelectableFree(entry) and #(entry.RequiredIDs or {}) > 0
        and PlayerLevel() >= (entry.RequiredLevel or 0) and MeetsRequirements(entry, rankOf)
end

-- ConnectedNodes are the entries above this one, where the arrows come from. One learned is enough: many entries
-- link to both halves of a choice, of which only one can be learned. The top row has none.
local function MeetsConnections(entry, rankOf)
    local linked = false
    for _, id in ipairs(entry.ConnectedNodes or {}) do
        local other = Entry(id)
        if other and IsUsable(other) then
            if IsLinkLearned(id, rankOf) then
                return true
            end
            linked = true
        end
    end
    return not linked
end

-- Entries of one group are the halves of a choice: only one can be learned.
local function OtherHalves(entry)
    local others = {}
    if (entry.Group or 0) ~= 0 then
        for _, other in ipairs(ClassEntries()) do
            if other.ID ~= entry.ID and other.Group == entry.Group then
                others[#others + 1] = other
            end
        end
    end
    return others
end

-- The first of the entry's other halves with a rank.
local function LearnedHalf(entry, rankOf)
    for _, other in ipairs(OtherHalves(entry)) do
        if rankOf(other.ID) > 0 then
            return other
        end
    end
end

-- Learning one half of a choice replaces the other. Whether the talents that need the other half can do without it.
local function CanReplaceHalf(entry, half, after)
    if HasFlag(half, FLAG_CANNOT_BE_UNLEARNED) and KnownRank(half.ID) > 0 then
        return false
    end
    for _, other in ipairs(ClassEntries()) do
        if other.ID ~= entry.ID and after(other.ID) > 0 then
            if (MeetsRequirements(other, PendingRank) and not MeetsRequirements(other, after))
                    or (MeetsConnections(other, PendingRank) and not MeetsConnections(other, after))
                    or (IsPaid(other) and MeetsInvestment(other, PendingRank) and not MeetsInvestment(other, after)) then
                return false
            end
        end
    end
    return true
end

local function CanAdd(id, numRanks)
    numRanks = numRanks or 1
    local entry = Entry(id)
    if not entry or entry.ClassID ~= PlayerClassID() then
        return false, "CA_LEARN_WRONG_CLASS"
    end
    if not IsUsable(entry) or not (IsPaid(entry) or IsSelectableFree(entry)) then
        return false, "CA_LEARN_BAD_ABILITY"
    end
    local rank = PendingRank(id)
    if rank + numRanks > MaxRank(entry) then
        return false, "CA_LEARN_MAX_RANK"
    end
    if PlayerLevel() < (entry.RequiredLevel or 0) then
        return false, "CA_LEARN_LOW_LEVEL"
    end
    if (entry.SpecID or 0) ~= 0 and entry.SpecID ~= ActiveChrSpec() then
        return false, "CA_LEARN_WRONG_SPEC"
    end
    local half = LearnedHalf(entry, PendingRank)
    local current = PendingRank
    if half then
        current = function(otherID)
            local other = Entry(otherID)
            if otherID ~= id and other and other.Group == entry.Group and other.ClassID == entry.ClassID then
                return 0
            end
            return PendingRank(otherID)
        end
    end
    if not MeetsRequirements(entry, current) then
        return false, "CA_LEARN_MISSING_REQUIREMENT"
    end
    if not MeetsConnections(entry, current) then
        return false, "CA_LEARN_MISSING_CONNECTED_ENTRIES"
    end
    if not MeetsInvestment(entry, current) then
        return false, (entry.SpecID or 0) == 0 and "CA_LEARN_NOT_ENOUGH_INVESTED_AE" or "CA_LEARN_NOT_ENOUGH_INVESTED_TE"
    end
    if IsPaid(entry) then
        local budgetAE, budgetTE = Budget(PlayerLevel())
        local spentAE, spentTE = Spent(current)
        if (entry.SpecID or 0) ~= 0 then
            if spentTE + (entry.TECost or 0) * numRanks > budgetTE then
                return false, "CA_LEARN_MISSING_TE"
            end
        elseif spentAE + (entry.AECost or 0) * numRanks > budgetAE then
            return false, "CA_LEARN_MISSING_AE"
        end
    end
    if half and not CanReplaceHalf(entry, half, function(otherID)
        return otherID == id and rank + numRanks or current(otherID)
    end) then
        return false, "CA_LEARN_GROUP"
    end
    return true
end

-- Whether a lower pending rank keeps the rest of the build valid.
local function CanRemove(id)
    local entry = Entry(id)
    if not entry or entry.ClassID ~= PlayerClassID() then
        return false, "CA_LEARN_WRONG_CLASS"
    end
    local rank = PendingRank(id)
    if rank == 0 or not (IsPaid(entry) or IsSelectableFree(entry)) then
        return false, "CA_UNLEARN_NOT_KNOWN"
    end
    if HasFlag(entry, FLAG_CANNOT_BE_UNLEARNED) and KnownRank(id) >= rank then
        return false, "CA_UNLEARN_CANNOT_BE_UNLEARNED"
    end
    local function After(otherID)
        if otherID == id then
            return rank - 1
        end
        return PendingRank(otherID)
    end
    for _, other in ipairs(ClassEntries()) do
        if other.ID ~= id and PendingRank(other.ID) > 0 then
            if rank == 1 and not MeetsRequirements(other, After) then
                return false, "CA_UNLEARN_REQUIRED"
            end
            if rank == 1 and not MeetsConnections(other, After) and MeetsConnections(other, PendingRank) then
                return false, "CA_UNLEARN_MISSING_CONNECTED_ENTRIES"
            end
            if IsPaid(other) and InSameTree(entry, other) and not MeetsInvestment(other, After)
                    and MeetsInvestment(other, PendingRank) then
                return false, "CA_UNLEARN_INVESTMENT"
            end
        end
    end
    return true
end

-- A specialization comes with a paid talent of the class tree, the first of its example spells (the server's
-- CHR_SPECS_SIGNATURE_SPELL): the server only grants the identity entry together with it.
local function SignatureOf(spec)
    if not spec then
        return nil
    end
    local spellID = spec.ExampleSpells and spec.ExampleSpells[1]
    local row = spellID and classByToken[spec.Class]
    for _, entry in ipairs(row and byClass[row.ClassID] or {}) do
        for _, rankSpell in ipairs(entry.Spells or {}) do
            if rankSpell == spellID then
                return entry
            end
        end
    end
end

-- What the server charges for the known entries a build leaves out (its UnlearnPriceAt and PayForRemovals): per
-- entry marks when the player holds enough of them, else money. Free: entries flagged so, automatic entries,
-- every spec's signature talent, and everything up to level 10. Returns marks, money, affordable.
local FLAG_FREE_UNLEARN = 0x2000
local MARK_OF_ASCENSION = 375250
local CREDIT_TALENT_RESET, CREDIT_ABILITY_UNLEARN = 2, 3

local function RemovalCost(rankOf)
    local level = PlayerLevel()
    if level <= 10 then
        return 0, 0, true
    end
    local signatures = {}
    for _, spec in pairs(specByID) do
        local signature = SignatureOf(spec)
        if signature then
            signatures[signature.ID] = true
        end
    end
    local tier = level <= 19 and 32 or level <= 29 and 71 or level <= 49 and 521 or level <= 59 and 1107 or 2221
    local repeats = (state.credits[CREDIT_TALENT_RESET] or 0) + (state.credits[CREDIT_ABILITY_UNLEARN] or 0)
    local moneyEach = math.floor(tier * level * 0.25 + repeats * 4.16666666666667 * level * 0.25)
    local marksEach = level * 4
    local marksHeld = GetItemCount and GetItemCount(MARK_OF_ASCENSION) or 0
    local marks, money = 0, 0
    for _, entry in ipairs(ClassEntries()) do
        if KnownRank(entry.ID) > 0 and rankOf(entry.ID) == 0 and (IsPaid(entry) or IsSelectableFree(entry))
                and not signatures[entry.ID] and not HasFlag(entry, FLAG_FREE_UNLEARN) then
            if marksHeld - marks >= marksEach then
                marks = marks + marksEach
            else
                money = money + moneyEach
            end
        end
    end
    return marks, money, money <= GetMoney()
end

local function CostText(marks, money)
    local text = money > 0 and GetCoinTextureString(money) or nil
    if marks > 0 then
        text = (text and text .. " + " or "") .. marks .. " Marks of Ascension"
    end
    return text
end

local function CannotAfford(marks, money)
    return _G.COA_COMPAT_CANNOT_AFFORD:format(CostText(marks, money))
end

-- The build to upload: every paid or free-choice entry with a rank, from the pending view.
local function UploadList(rankOf, filter)
    local list = {}
    for _, entry in ipairs(ClassEntries()) do
        local rank = rankOf(entry.ID)
        if rank > 0 and (IsPaid(entry) or IsSelectableFree(entry)) and (not filter or filter(entry)) then
            list[#list + 1] = { EntryID = entry.ID, Rank = math.min(rank, MaxRank(entry)) }
        end
    end
    return list
end

local function CheckBuild(rankOf)
    local budgetAE, budgetTE = Budget(PlayerLevel())
    local spentAE, spentTE = Spent(rankOf)
    if spentAE > budgetAE then
        return false, "CA_LEARN_MISSING_AE"
    end
    if spentTE > budgetTE then
        return false, "CA_LEARN_MISSING_TE"
    end
    for _, entry in ipairs(ClassEntries()) do
        local rank = rankOf(entry.ID)
        -- Builds saved before links were checked, and class talents under the old spec's signature talent after a
        -- spec change, may lack a link: they stay, but a change may not cut one.
        if rank > 0 and not MeetsConnections(entry, rankOf)
                and (rank > KnownRank(entry.ID) or MeetsConnections(entry, KnownRank)) then
            return false, "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_MISSING_CONNECTED_ENTRIES", entry.ID, rank
        end
        if rank > KnownRank(entry.ID) then
            if LearnedHalf(entry, rankOf) then
                return false, "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_GROUP", entry.ID, rank
            end
            if PlayerLevel() < (entry.RequiredLevel or 0) then
                return false, "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_LOW_LEVEL", entry.ID, rank
            end
            if not MeetsRequirements(entry, rankOf) then
                return false, "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_MISSING_REQUIREMENT", entry.ID, rank
            end
            if not MeetsInvestment(entry, rankOf) then
                return false, "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE",
                    (entry.SpecID or 0) == 0 and "CA_LEARN_NOT_ENOUGH_INVESTED_AE" or "CA_LEARN_NOT_ENOUGH_INVESTED_TE",
                    entry.ID, rank
            end
        end
    end
    return true
end

local function ApplyPending()
    if not HasPending() then
        return false
    end
    state.applying = true
    return Compat.SendKnownEntries(UploadList(PendingRank))
end

------------------------------------------------------------------------------------------------------
-- Server messages.
------------------------------------------------------------------------------------------------------

Compat.OnMessage("A", function(reader)
    local slot = reader:U32()
    local count = reader:U32()
    local changed = slot ~= state.slot
    state.slot, state.slotCount = slot, count
    if changed then
        Compat.Fire("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED", slot + 1)
    end
end)

Compat.OnMessage("C", function(reader)
    local creditType = reader:U8()
    state.credits[creditType] = reader:U32()
end)

local function ReadKnownList(reader)
    local count = reader:U32()
    local known = {}
    for _ = 1, count do
        local id = reader:U32()
        local rank = reader:U32()
        reader:U32() -- learned spell rank
        reader:U8()  -- locked
        reader:U32() -- learn order
        reader:U32()
        if rank > 0 then
            known[id] = rank
        end
    end
    return known
end

Compat.OnMessage("K", function(reader)
    local previousSpec = ActiveChrSpec()
    state.known = ReadKnownList(reader)
    state.loaded = true
    -- Pending changes the server now knows are no longer pending.
    for id, rank in pairs(state.pending) do
        if KnownRank(id) == rank then
            state.pending[id] = nil
        end
    end
    Compat.Fire("ASCENSION_KNOWN_ENTRIES_UPDATED")
    if ActiveChrSpec() ~= previousSpec then
        wipe(state.pending)
        Compat.Fire("ASCENSION_CA_SPECIALIZATION_ACTIVE_ID_CHANGED", state.slot + 1)
    end
    FirePendingUpdated()
end)

Compat.OnMessage("U", function(reader)
    local result = reader:CString()
    local learn = reader:CString()
    local entryID = reader:U32()
    local rank = reader:U32()
    local success = result == "CA_UPDATE_ENTRIES_OK"
    if state.applying then
        state.applying = false
        if success then
            wipe(state.pending)
        end
    end
    if not success and UIErrorsFrame then
        local entry = Entry(entryID)
        local name = entry and entry.Name or entryID
        local reason = learn ~= "" and _G[learn]
        local message = reason and reason:format(name, rank, "") or (_G[result] or result):format(name, rank, "")
        message = message:gsub("|n", " "):gsub("%s*[^%s.%]]+:%s*$", "")  -- no empty "Reason:" at the end
        UIErrorsFrame:AddMessage(message, 1, 0.1, 0.1)
    end
    Compat.Fire("CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT", success, result, learn, entryID, rank)
    FirePendingUpdated()
end)

Compat.OnMessage("P", function(reader)
    local result = reader:CString()
    Compat.Fire("CHARACTER_ADVANCEMENT_PURGE_TALENTS_RESULT", result == "CA_PURGE_TALENTS_OK", result)
end)

Compat.OnMessage("I", function(reader)
    local result = reader:CString()
    if result ~= "CA_INSPECT_OK" then
        Compat.Fire("INSPECT_CHARACTER_ADVANCEMENT_RESULT", false, result)
        return
    end
    local guid = reader:U64Hex()
    local slot = reader:U32()
    local specs = {}
    for index = 1, reader:U32() do
        specs[index] = ReadKnownList(reader)
    end
    Compat.inspect = { guid = guid, slot = slot, specs = specs }
    Compat.Fire("INSPECT_CHARACTER_ADVANCEMENT_RESULT", true, result, guid)
end)

------------------------------------------------------------------------------------------------------
-- Entries.
------------------------------------------------------------------------------------------------------

local function Copy(value)
    if type(value) ~= "table" then
        return value
    end
    local out = {}
    for key, item in pairs(value) do
        out[key] = Copy(item)
    end
    return out
end
Compat.Copy = Copy

-- CoA's data file changes the tables it gets (class names to tokens, node types to numbers): hand out
-- copies, so lookups keep CoA's original values.
function CA.GetAllEntries()
    local list = {}
    local ids = {}
    for id in pairs(Data.Entries) do
        ids[#ids + 1] = id
    end
    table.sort(ids)
    for _, id in ipairs(ids) do
        local copy = Copy(Data.Entries[id])
        copy.ConnectedNodes = copy.ConnectedNodes or {}
        list[#list + 1] = copy
    end
    return list
end

local entryCopies = {}
local function EntryCopy(entry)
    if not entry then
        return nil
    end
    local copy = entryCopies[entry.ID]
    if not copy then
        copy = Copy(entry)
        copy.ConnectedNodes = copy.ConnectedNodes or {}  -- the window walks it; talentdata.py leaves out empty lists
        entryCopies[entry.ID] = copy
    end
    return copy
end

function CA.GetEntryByInternalID(id)
    return EntryCopy(Entry(id))
end

function CA.GetEntryBySpellID(spellID)
    return EntryCopy(bySpell[spellID])
end

function CA.GetInternalID(spellID)
    local entry = bySpell[spellID]
    return entry and entry.ID
end

local function TabMatches(entry, class, tab)
    if class and class ~= entry.Class and tostring(class):upper() ~= (entry.Class or ""):upper() then
        local row = classByToken[class]
        if not row or row.ClassID ~= entry.ClassID then
            return false
        end
    end
    return not tab or tostring(tab):upper() == (entry.Tab or ""):upper()
end

-- The entries of a class, or of one of its trees ("Class" or a spec's tab).
function CA.GetEntriesByClass(class, tab, includeHidden)
    local row = class and (classByToken[class] or classByName[tostring(class):upper()])
    local list = {}
    for _, entry in ipairs(row and byClass[row.ClassID] or {}) do
        if TabMatches(entry, nil, tab)
            and (includeHidden or not HasFlag(entry, FLAG_DEPRECATED + FLAG_DISABLED + FLAG_HIDDEN)) then
            list[#list + 1] = EntryCopy(entry)
        end
    end
    return list
end

function CA.GetClassInfo(spellID)
    local entry = bySpell[spellID]
    if not entry then
        return nil
    end
    return entry.Class, entry.Tab
end

local function TypeOf(id)
    local entry = Entry(id)
    return entry and entry.Type
end

function CA.IsTalentID(id)
    local entryType = TypeOf(id)
    return entryType == "Talent" or entryType == "TalentAbility"
end

function CA.IsAbilityID(id)
    return TypeOf(id) == "Ability"
end

function CA.IsTalentAbilityID(id)
    return TypeOf(id) == "TalentAbility"
end

function CA.IsTalentSpellID(spellID)
    local entry = bySpell[spellID]
    return entry ~= nil and CA.IsTalentID(entry.ID)
end

function CA.GetAbilityEssenceCost(spellID)
    local entry = bySpell[spellID]
    return entry and entry.AECost or 0
end

function CA.GetTalentEssenceCost(spellID)
    local entry = bySpell[spellID]
    return entry and entry.TECost or 0
end

------------------------------------------------------------------------------------------------------
-- Known state.
------------------------------------------------------------------------------------------------------

function CA.IsKnownID(id)
    return KnownRank(id) > 0
end

function CA.GetTalentRankByID(id)
    local entry = Entry(id)
    if not entry then
        return nil
    end
    return KnownRank(id), MaxRank(entry)
end

function CA.GetTalentRankBySpellID(spellID)
    local entry = bySpell[spellID]
    if not entry then
        return nil
    end
    return KnownRank(entry.ID), MaxRank(entry)
end

function CA.GetLearnedAE()
    return (Spent(KnownRank))
end

function CA.GetLearnedTE(class, spec)
    local _, te = Spent(KnownRank)
    return te
end

function CA.GetGlobalAEInvestment()
    return (Spent(KnownRank))
end

function CA.GetGlobalTEInvestment()
    local _, te = Spent(KnownRank)
    return te
end

local function TabInvestment(rankOf, class, tab, field)
    local total = 0
    for _, entry in ipairs(ClassEntries()) do
        if TabMatches(entry, class, tab) then
            total = total + (entry[field] or 0) * rankOf(entry.ID)
        end
    end
    return total
end

function CA.GetTabTEInvestment(class, tab)
    return TabInvestment(KnownRank, class, tab, "TECost")
end

function CA.GetClassPointInvestment(class, tab)
    return TabInvestment(KnownRank, class, tab or "Class", "AECost")
end

function CA.GetRemainingAE()
    local budget = Budget(PlayerLevel())
    return math.max(0, budget - (Spent(KnownRank)))
end

function CA.GetRemainingTE()
    local _, budget = Budget(PlayerLevel())
    local _, te = Spent(KnownRank)
    return math.max(0, budget - te)
end

function CA.CanLearnID(id)
    return CanAdd(id, 1)
end

function CA.CanUnlearnID(id)
    return CanRemove(id)
end

------------------------------------------------------------------------------------------------------
-- The pending build.
------------------------------------------------------------------------------------------------------

function CA.IsPending()
    return HasPending()
end

function CA.IsPendingBuildAvailable()
    return state.loaded
end

function CA.GetPendingRankByEntryID(id)
    local entry = Entry(id)
    if not entry then
        return 0, 0
    end
    return PendingRank(id), MaxRank(entry)
end

function CA.CanAddByEntryID(id, numRanks)
    return CanAdd(id, numRanks)
end

function CA.MeetsInvestmentForAddByEntryID(id)
    local entry = Entry(id)
    return entry ~= nil and MeetsInvestment(entry, PendingRank)
end

function CA.AddByEntryID(id, numRanks)
    local ok = CanAdd(id, numRanks)
    if not ok then
        return false
    end
    for _, other in ipairs(OtherHalves(Entry(id))) do
        SetPending(other.ID, 0)
    end
    SetPending(id, PendingRank(id) + (numRanks or 1))
    FirePendingUpdated()
    return true
end

function CA.CanRemoveByEntryID(id)
    return CanRemove(id)
end

function CA.RemoveByEntryID(id)
    if not CanRemove(id) then
        return false
    end
    SetPending(id, PendingRank(id) - 1)
    FirePendingUpdated()
    return true
end

function CA.GetPendingGlobalAEInvestment()
    return (Spent(PendingRank))
end

function CA.GetPendingGlobalTEInvestment()
    local _, te = Spent(PendingRank)
    return te
end

function CA.GetPendingTabAEInvestment(class, tab)
    return TabInvestment(PendingRank, class, tab, "AECost")
end

function CA.GetPendingTabTEInvestment(class, tab)
    return TabInvestment(PendingRank, class, tab, "TECost")
end

function CA.GetPendingClassPointInvestment(class, tab)
    return TabInvestment(PendingRank, class, tab or "Class", "AECost")
end

function CA.GetPendingRemainingAE()
    local budget = Budget(PlayerLevel())
    return math.max(0, budget - (Spent(PendingRank)))
end

function CA.GetPendingRemainingTE()
    local _, budget = Budget(PlayerLevel())
    local _, te = Spent(PendingRank)
    return math.max(0, budget - te)
end

-- Returns canApply, reason, traversalError, entryID, entryRank, marksCost, goldCost, tokenType, tokenCost.
function CA.CanApplyPendingBuild()
    if not HasPending() then
        return false, "CA_UPDATE_ENTRIES_NO_CHANGES"
    end
    local ok, reason, traversalError, entryID, entryRank = CheckBuild(PendingRank)
    if not ok then
        return false, reason, traversalError, entryID, entryRank, 0, 0
    end
    local marks, money, affordable = RemovalCost(PendingRank)
    if not affordable then
        return false, CannotAfford(marks, money), nil, nil, nil, marks, money
    end
    return true, nil, nil, nil, nil, marks, money
end

function CA.ApplyPendingBuild()
    if not CA.CanApplyPendingBuild() then
        return false
    end
    return ApplyPending()
end

function CA.CancelPendingBuild()
    wipe(state.pending)
    FirePendingUpdated()
end

-- Unlearns, in the pending build, every entry the player may remove. onlyAllowed: keep what cannot be
-- unlearned (Const.CharacterAdvancement.OnlyClearAllowed). The active spec's signature talent always stays: the
-- server refuses a build without it.
local function ClearWhere(match, onlyAllowed)
    local signature = SignatureOf(specByID[ActiveChrSpec() or 0])
    for _, entry in ipairs(ClassEntries()) do
        if match(entry) and entry ~= signature and (IsPaid(entry) or IsSelectableFree(entry)) and PendingRank(entry.ID) > 0 then
            if not (onlyAllowed and HasFlag(entry, FLAG_CANNOT_BE_UNLEARNED)) then
                SetPending(entry.ID, 0)
            end
        end
    end
    FirePendingUpdated()
end

function CA.ClearPendingBuild(onlyAllowed)
    ClearWhere(function()
        return true
    end, onlyAllowed)
end

function CA.ClearPendingBuildByTab(class, tab, onlyAllowed)
    ClearWhere(function(entry)
        return TabMatches(entry, class, tab)
    end, onlyAllowed)
end

-- Learning one entry outright (outside the pending build): the pending build plus that rank.
function CA.LearnID(id)
    if not CanAdd(id, 1) then
        return false
    end
    SetPending(id, PendingRank(id) + 1)
    return ApplyPending()
end

function CA.UnlearnID(id)
    if not CanRemove(id) then
        return false
    end
    SetPending(id, 0)
    return ApplyPending()
end

function CA.ShouldConfirmLearnID()
    return false, {}
end

function CA.ShouldConfirmUnlearnID()
    return false, {}
end

function CA.ShouldConfirmUnlearnAllTalents()
    return false, {}
end

function CA.ShouldConfirmUnlearnAllSpells()
    return false, {}
end

function CA.UnlearnAllTalents()
    wipe(state.pending)
    Compat.Send("r")
    return true
end

-- Abilities are granted by level on FTA (CoAClasses.AutoProgression); there is nothing to unlearn.
function CA.UnlearnAllSpells()
    return false
end

------------------------------------------------------------------------------------------------------
-- Specializations.
------------------------------------------------------------------------------------------------------

function CA.GetActiveChrSpec()
    return ActiveChrSpec()
end

-- The active specialization slot (1-based in CoA's interface).
function CA.GetActiveSpecID()
    return state.slot + 1
end

function CA.CanSwitchActiveChrSpec(specID)
    local spec = specByID[specID]
    local row = PlayerClassRow()
    if not spec or not row or spec.Class ~= row.Token then
        return false
    end
    if spec.ID == ActiveChrSpec() or InCombatLockdown() then
        return false
    end
    local identity = Entry(spec.PassiveID)
    return not identity or PlayerLevel() >= (identity.RequiredLevel or 0)
end

-- Switching the specialization is an upload of the class tree without the old spec's talent, the new spec's
-- identity entry and its talent (the server's SpecializationSwitch); the server restores the build stored
-- for that spec.
function CA.SwitchActiveChrSpec(specID)
    if not CA.CanSwitchActiveChrSpec(specID) then
        return false
    end
    local spec = specByID[specID]
    wipe(state.pending)
    local departed = SignatureOf(specByID[ActiveChrSpec() or 0])
    local signature = SignatureOf(spec)
    local list = UploadList(KnownRank, function(entry)
        return (entry.SpecID or 0) == 0 and entry ~= departed and entry ~= signature
    end)
    if spec.PassiveID and Entry(spec.PassiveID) then
        list[#list + 1] = { EntryID = spec.PassiveID, Rank = 1 }
        if signature and signature.ID ~= spec.PassiveID then
            list[#list + 1] = { EntryID = signature.ID, Rank = math.max(1, KnownRank(signature.ID)) }
        end
    end
    local function Send()
        state.applying = true
        return Compat.SendKnownEntries(list)
    end
    local ranks = {}
    for _, item in ipairs(list) do
        ranks[item.EntryID] = item.Rank
    end
    local marks, money, affordable = RemovalCost(function(id)
        return ranks[id] or 0
    end)
    if not affordable then
        UIErrorsFrame:AddMessage(CannotAfford(marks, money), 1, 0.1, 0.1)
        FirePendingUpdated()
        return false
    end
    if marks > 0 or money > 0 then
        StaticPopup_Show("COA_COMPAT_SWITCH_SPEC", spec.Name, CostText(marks, money), Send)
        return true
    end
    return Send()
end

-- Dialogs of CoA's client: its Save button asks with the first when saving costs something.
if StaticPopupDialogs then
    local function Dialog(name, dialog)
        if StaticPopupDialogs[name] == nil then
            dialog.button1, dialog.button2 = ACCEPT, CANCEL
            dialog.timeout, dialog.whileDead, dialog.hideOnEscape = 0, 1, 1
            dialog.OnShow = function(self)
                self:Raise() -- over the talent window, which is in the same strata
            end
            StaticPopupDialogs[name] = dialog
        end
    end
    Dialog("CONFIRM_APPLY_PENDING_BUILD", {
        text = "Saving unlearns talents and costs %s. Continue?",
        OnAccept = function()
            CA.ApplyPendingBuild()
        end,
    })
    Dialog("COA_COMPAT_SWITCH_SPEC", {
        text = "Changing your specialization to %s unlearns your specialization talents and costs %s. Continue?",
        OnAccept = function(self, send)
            send()
        end,
        OnCancel = FirePendingUpdated, -- the window waits for the new spec: show the old one again
    })
end

------------------------------------------------------------------------------------------------------
-- Search, connections, spell pickup.
------------------------------------------------------------------------------------------------------

function CA.SetFilteredEntries(search, tags)
    search = search and strtrim(search) or ""
    if search == "" then
        state.filter = nil
        return
    end
    local needle = search:lower()
    local filter = {}
    for _, entry in ipairs(ClassEntries()) do
        local name = (entry.Name or ""):lower()
        local description = (entry.Description or ""):lower()
        if name:find(needle, 1, true) or description:find(needle, 1, true) then
            filter[entry.ID] = true
        end
    end
    state.filter = filter
end

function CA.IsFiltered(id)
    return state.filter ~= nil and state.filter[id] == true
end

-- Whether the arrow from an entry above to this one is lit: that entry, or the other half of its choice, is learned.
function CA.IsConnectionAllowed(aboveID, id)
    local above, entry = Entry(aboveID), Entry(id)
    if not above or not entry then
        return false
    end
    for _, linkedID in ipairs(entry.ConnectedNodes or {}) do
        local linked = Entry(linkedID)
        if linked and IsLinkLearned(linkedID, PendingRank)
                and (linkedID == above.ID or (linked.Group or 0) ~= 0 and linked.Group == above.Group) then
            return true
        end
    end
    return false
end

function CA.PickupSpell(id)
    local entry = Entry(id)
    if not entry or KnownRank(id) == 0 then
        return
    end
    local spellID = entry.Spells[math.min(KnownRank(id), MaxRank(entry))]
    local name = spellID and GetSpellInfo(spellID)
    if name then
        PickupSpell(name)
    end
end

------------------------------------------------------------------------------------------------------
-- Not on FTA: stored loadouts (the server keeps one build per spec), build import/export, swaps, tags.
------------------------------------------------------------------------------------------------------

function CA.ActivateLoadout() end
function CA.SetLoadoutName() end
function CA.SetLoadoutSortOrder() end
function CA.ImportPendingBuildID() return false end
function CA.ExportBuild() return nil end
function CA.GetEntriesAvailableForSwapInClass() return {} end
function CA.CanSwapEntriesByID() return false end
function CA.SwapEntriesByID() return false end
function CA.GetRootSpellTagTypes() return {} end
function CA.GetSpellTagTypes() return {} end
function CA.GetSpellTagTypeDisplayInfo() return nil end

------------------------------------------------------------------------------------------------------
-- C_ClassInfo: specs by class token and spec token.
------------------------------------------------------------------------------------------------------

local function SpecInfo(spec)
    if not spec then
        return nil
    end
    local info = Copy(spec)
    info.PrimaryStats = info.PrimaryStats or {}
    info.PrimaryResources = info.PrimaryResources or {}
    info.SecondaryResources = info.SecondaryResources or {}
    info.ExampleSpells = info.ExampleSpells or {}
    return info
end

function C_ClassInfo.GetAllSpecs(class)
    local list = {}
    for _, spec in ipairs(specsByClass[class] or {}) do
        list[#list + 1] = spec.Spec
    end
    return list
end

function C_ClassInfo.GetSpecInfo(class, specToken)
    for _, spec in ipairs(specsByClass[class] or {}) do
        if spec.Spec == specToken then
            return SpecInfo(spec)
        end
    end
    return nil
end

function C_ClassInfo.GetSpecInfoByID(specID)
    return SpecInfo(specByID[specID])
end

function C_ClassInfo.GetClassBySpecName(specToken)
    for class, list in pairs(specsByClass) do
        for _, spec in ipairs(list) do
            if spec.Spec == specToken then
                return class
            end
        end
    end
    return nil
end

-- For tests and other files of the layer.
Compat.Internal = {
    Budget = Budget,
    Spent = Spent,
    KnownRank = KnownRank,
    PendingRank = PendingRank,
    UploadList = UploadList,
}
