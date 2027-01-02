"""Fixes FTA's addons for the CoA classes: writes corrected copies, never touches the originals.

    python fix_addons.py <client's Interface\\AddOns folder> <output folder>

* DBM-Core: for a class without a role entry its main file stops with an error, and DBM doesn't work at all. A CoA class
  gets an entry that answers from its current specialization (CoACompat_Roles.lua in patch-O).
* SpellChargeCooldowns: redraws action buttons in combat with ActionButton_Update, which shows the button: the client
  blocks that (ADDON_ACTION_BLOCKED, hundreds per fight). In combat it now redraws without showing.
replaces.json in the output names the original of each file (SHA-1): install.bat replaces only that version.
Every text must be found exactly once, and the addons must not have the fixes yet: after an FTA update that changes them it stops, and needs another look.
"""
import hashlib
import json
import os
import sys

COA_ROLE = '''	-- CoA classes (mod-coa-classes): one entry for all of them, whose answers follow the current specialization.
	local COA_ROLE_ID = 90000
	setmetatable(fallbackClassToRole, {__index = function() return COA_ROLE_ID end})
	local function CoASpecRoles()
		local compat, advancement = _G["CoACompat"], _G["C_CharacterAdvancement"]
		local spec = advancement and advancement.GetActiveChrSpec and advancement.GetActiveChrSpec()
		if not spec or not compat or not compat.RolesOfSpec then
			return false, false, true, "MELEE"
		end
		local tank, healer, damage = compat.RolesOfSpec(spec)
		return tank, healer, damage, compat.StyleOfSpec and compat.StyleOfSpec(spec) or "MELEE"
	end
	local coaFlags = {
		["Tank"] = function(tank) return tank end,
		["Healer"] = function(_, healer) return healer end,
		["Dps"] = function(_, _, damage) return damage end,
		["Melee"] = function(_, _, _, style) return style == "MELEE" end,
		["MeleeDps"] = function(_, _, damage, style) return damage and style == "MELEE" end,
		["Physical"] = function(tank, _, _, style) return tank or style == "RANGED" or style == "MELEE" end,
		["Ranged"] = function(_, _, _, style) return style ~= "MELEE" end,
		["RangedDps"] = function(_, _, damage, style) return damage and style ~= "MELEE" end,
		["SpellCaster"] = function(_, healer, _, style) return healer or style == "CASTER" end,
		["CasterDps"] = function(_, _, damage, style) return damage and style == "CASTER" end,
	}
	local coaRole = setmetatable({}, {__index = function(_, flag)
		local answer = coaFlags[flag]
		return answer and answer(CoASpecRoles()) or nil
	end})
	local rebuildSpecTable = DBMExtraGlobal.rebuildSpecTable
	function DBMExtraGlobal:rebuildSpecTable()
		rebuildSpecTable(self)
		private.specRoleTable[COA_ROLE_ID] = coaRole
	end
	private.specRoleTable[COA_ROLE_ID] = coaRole

	function DBM:SetCurrentSpecInfo()
'''

FIXES = {
    "DBM-Core/DBM-Core.lua": [
        ("	function DBM:SetCurrentSpecInfo()\n", COA_ROLE),
        ('''		return LGTRoleTable[LGT:GetUnitRole(unit)] or "NONE"
''', '''		if not specsTable[class] and UnitIsUnit(unit, "player") and _G["CoACompat"] and _G["CoACompat"].RolesOfSpec then
			local spec = _G["C_CharacterAdvancement"] and _G["C_CharacterAdvancement"].GetActiveChrSpec()
			if spec then
				local tank, healer, damage = _G["CoACompat"].RolesOfSpec(spec)
				return tank and "TANK" or healer and not damage and "HEALER" or "DAMAGER"
			end
		end
		return LGTRoleTable[LGT:GetUnitRole(unit)] or "NONE"
'''),
    ],
    "SpellChargeCooldowns/SpellChargeCooldowns.lua": [
        ('''                ActionButton_Update(button)
                PaintStock(button)
''', '''                if InCombatLockdown() then
                    -- ActionButton_Update also shows the button, which the client blocks in combat.
                    ActionButton_UpdateState(button)
                    ActionButton_UpdateUsable(button)
                    ActionButton_UpdateCooldown(button)
                    ActionButton_UpdateCount(button)
                else
                    ActionButton_Update(button)
                end
                PaintStock(button)
'''),
    ],
}


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source, out = sys.argv[1:]
    done, originals = [], {}
    for name, changes in FIXES.items():
        with open(os.path.join(source, name), encoding="latin-1", newline="") as fh:
            raw = fh.read()
        text = raw.replace("\r\n", "\n")
        for old, new in changes:
            if new in text:
                sys.exit(f"{name} is fixed already: give the original addons.\nNothing written.")
            if text.count(old) != 1:
                sys.exit(f"{name}: expected once, found {text.count(old)} times: {old.strip()[:70]}\nNothing written.")
            text = text.replace(old, new)
        originals[name] = hashlib.sha1(raw.encode("latin-1")).hexdigest()
        done.append((name, text.replace("\n", "\r\n") if "\r\n" in raw else text))
    for name, text in done:
        path = os.path.join(out, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="latin-1", newline="") as fh:
            fh.write(text)
        print("written:", path)
    with open(os.path.join(out, "replaces.json"), "w", encoding="ascii", newline="\n") as fh:
        json.dump(originals, fh, indent=1)


if __name__ == "__main__":
    main()
