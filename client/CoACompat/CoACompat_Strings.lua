-- CoA talent window compatibility layer: interface strings and constants.
--
-- CoA's client has these in its own string tables. These are English stand-ins written for FTA; the
-- packaging step may put CoA's own texts in front of this file. Every line keeps a value that is
-- already set.

local function S(name, text)
    if _G[name] == nil then
        _G[name] = text
    end
end

-- The window.
S("COA_CA_TITLE", "Talents")
S("CHARACTER_ADVANCEMENT", "Character Advancement")
S("CHARACTER_ADVANCEMENT_TOOLTIP", "Talents and specializations")
S("COA_CA_AVAILABLE_SPECIALIZATIONS", "Available Specializations")
S("ACTIVATE_TALENTS", "Activate")
S("VIEW_TALENTS", "View Talents")
S("SPECIALIZATION_LABEL", "Specialization")
S("SPECIALIZATION_PURGE", "Reset Specialization")
S("TALENT_PURGE", "Reset Talents")
S("TALENT_PURGE_MARK_OF_ASCENSION_COST", "%s")
S("TALENT_PURGE_MARK_OF_ASCENSION_COA_COST_PER_LEVEL", "%s")
S("HERO_ARCHITECT", "Builds")
S("HERO_ARCHITECT_TOOLTIP", "Shared builds")
S("TALENTS_IMPORT_HERO_ARCHITECT", "Builds")
S("BUILD_CREATOR_NO_BUILDS", "No builds available.")
S("BUILD_CREATOR_ROLE_S", "Role: %s")
S("BUILD_RATING_S", "Rating: %s")
S("BUILD_URL_COPIED_TO_CLIPBOARD", "Build link ready to copy.")
S("TALENT_FRAME_DISCARD_CHANGES_BUTTON_TOOLTIP", "Discard unsaved changes")
S("TALENT_FRAME_GATE_TOOLTIP_FORMAT", "Spend %d more points to unlock this row.")
S("TALENT_FRAME_RESET_BUTTON_DROPDOWN_TITLE", "Reset")
S("TALENT_FRAME_RESET_BUTTON_DROPDOWN_LEFT", "Reset class talents")
S("TALENT_FRAME_RESET_BUTTON_DROPDOWN_RIGHT", "Reset specialization talents")
S("TALENT_FRAME_RESET_BUTTON_DROPDOWN_ALL", "Reset all talents")
S("TALENT_SPEND_MORE_POINTS", "Spend more points in this tree to unlock this talent.")
S("TOOLTIP_TALENT_RANK", "Rank %d/%d")
S("TOOLTIP_TALENT_LEARN", "Click to learn")
S("TOOLTIP_TALENT_UNLEARN", "Right-click to unlearn")
S("CA_UNABLE_TO_SAVE_PENDING_BUILD", "Unable to save changes")
S("CA_CONFIRM_COST", "Cost: %s")
S("CA_CONFIRM_UNLEARN_DEACTIVATE_BUILD", "This also deactivates your active build.")
S("CA_LEARN_MULTIPLE_PET_SPELLS", "You can only learn one of these.")
S("ERR_LEARN_TALENT_S", "You have learned a new talent: %s.")
S("ERR_UPGRADE_TALENT_S", "Your talent has been upgraded: %s.")
S("ERR_CHANGE_SPEC_MOVING", "You can't change specialization while moving.")
S("CA_FORCE_LEGACY", "Use the old window")

-- Search filters.
S("CA_FILTER_CAN_ADD", "Can add")
S("CA_FILTER_CAN_LEARN", "Can learn")
S("CA_FILTER_CAN_REMOVE", "Can remove")
S("CA_FILTER_CAN_UNLEARN", "Can unlearn")
S("CA_FILTER_CLASS_GENERAL", "General")
S("CA_FILTER_CLASS_REBORN_GENERAL", "General")
S("CA_FILTER_KNOWN", "Known")
S("CA_FILTER_KNOWN_IN_BUILD", "In build")
S("CA_FILTER_TYPE_ABILITY", "Abilities")
S("CA_FILTER_TYPE_TALENT", "Talents")
S("CA_FILTER_TYPE_TRAIT", "Traits")
S("CA_FILTER_UNKNOWN", "Unknown")
S("CA_FILTER_UNKNOWN_IN_BUILD", "Not in build")

-- Reasons the layer and the server give. Formatted with (entry name, rank, detail).
S("CA_LEARN_WRONG_CLASS", "%s is not a talent of your class.")
S("CA_LEARN_WRONG_SPEC", "%s belongs to another specialization.")
S("CA_LEARN_BAD_ABILITY", "%s can't be learned.")
S("CA_LEARN_MAX_RANK", "%s is at its highest rank.")
S("CA_LEARN_LOW_LEVEL", "You are not high enough level to learn %s.")
S("CA_LEARN_MISSING_REQUIREMENT", "%s needs another talent first.")
S("CA_LEARN_MISSING_CONNECTED_ENTRIES", "%s needs a linked talent above it first.")
S("CA_LEARN_MISSING_AE", "Not enough class points.")
S("CA_LEARN_MISSING_TE", "Not enough specialization points.")
S("CA_LEARN_NOT_ENOUGH_INVESTED_AE", "Spend more class points to learn %s.")
S("CA_LEARN_NOT_ENOUGH_INVESTED_TE", "Spend more specialization points to learn %s.")
S("CA_LEARN_GROUP", "Only one of these choices can be learned.")
S("CA_UNLEARN_NOT_KNOWN", "%s is not learned.")
S("CA_UNLEARN_CANNOT_BE_UNLEARNED", "%s can't be unlearned.")
S("CA_UNLEARN_REQUIRED", "Another talent needs %s.")
S("CA_UNLEARN_MISSING_CONNECTED_ENTRIES", "A talent below %s needs it.")
S("CA_UNLEARN_INVESTMENT", "Other talents need the points spent on %s.")
S("CA_UPDATE_ENTRIES_OK", "Talents saved.")
S("CA_UPDATE_ENTRIES_NO_CHANGES", "There are no changes to save.")
S("CA_UPDATE_ENTRIES_UNKNOWN", "The server refused the talents.")
S("COA_COMPAT_NO_GLYPHS", "Your class doesn't use glyphs.")
S("COA_COMPAT_CANNOT_AFFORD", "Unlearning these talents costs %s. You don't have enough.")
S("CA_UPDATE_ENTRIES_BAD_UPDATE_COSTS", "You can't afford to unlearn the talents this removes.")
S("CA_UPDATE_ENTRIES_BAD_ENTRY", "%s can't be learned.")
S("CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "%s (rank %s) can't be learned yet. %s")
S("CA_PURGE_TALENTS_OK", "Talents reset.")
S("CA_PURGE_TALENTS_NO_KNOWN_TALENTS", "You have no talents to reset.")
S("CA_PURGE_TALENTS_NO_PURGE_ITEM", "You can't pay for the reset.")
S("CA_INSPECT_TARGET_NOT_FOUND", "Target not found.")
S("CA_INSPECT_NOT_IN_WORLD", "Target is not in the world.")
S("CA_INSPECT_TARGET_NOT_IN_RANGE", "Target is out of range.")

-- Roles, armor, stats (CoA's SharedConstants reads these).
S("TANK_SHORT", "Tank")
S("HEALER_SHORT", "Healer")
S("MELEE_DAMAGER", "Melee Damage")
S("MELEE_DAMAGER_SHORT", "Melee")
S("RANGED_DAMAGER", "Ranged Damage")
S("RANGED_DAMAGER_SHORT", "Ranged")
S("CASTER_DAMAGER", "Spell Damage")
S("CASTER_DAMAGER_SHORT", "Caster")
S("SUPPORT", "Support")
S("SUPPORT_SHORT", "Support")
S("ARMOR_TYPE_CLOTH", "Cloth")
S("ARMOR_TYPE_LEATHER", "Leather")
S("ARMOR_TYPE_MAIL", "Mail")
S("ARMOR_TYPE_PLATE", "Plate")
S("PRIMARY_STAT6_NAME", "Primary Stat")
S("FIRST_NUMBER_CAP_NO_SPACE", "K")
S("SECOND_NUMBER_CAP_NO_SPACE", "M")
S("THIRD_NUMBER_CAP_NO_SPACE", "B")
S("FOURTH_NUMBER_CAP_NO_SPACE", "T")

-- Time formats (CoA's TimeUtil).
S("HOURS_MINUTES_SECONDS", "%.2d:%.2d:%.2d")
S("HOURS_MINUTES_SECONDS_MILLISECONDS", "%.2d:%.2d:%.2d.%.3d")
S("MINUTES_SECONDS", "%.2d:%.2d")
S("MINUTES_SECONDS_MILLISECONDS", "%.2d:%.2d.%.3d")

-- Other systems' labels reached through shared files.
S("RETRIEVING_DATA", "Retrieving data")
S("GOT_IT", "Got it")
S("DONT_SHOW_AGAIN", "Don't show again")
S("FEATURE_UNAVAILABLE_AT_THIS_TIME", "This feature is not available.")
S("ENABLE_COLORBLIND_MODE", "Colorblind mode")
S("SPELL_READY_TO_RANK_UP", "Ready to rank up")
S("VIEW_ASCENSION_DB", "View in database")
S("COLLECTIONS", "Collections")
S("MYSTIC_ENCHANT", "Mystic Enchant")
S("MYSTIC_ENCHANT_TOOLTIP", "")
S("MYSTIC_ENCHANTING_ALTAR_UNLOCK", "")
S("VANITY", "Vanity")
S("VANITY_TOOLTIP", "")
S("WARDROBE", "Wardrobe")
S("WARDROBE_TOOLTIP", "")
S("UNLOCK_SKILL_CARDS_TITLE", "")
S("BOOSTER_TAB_SUBTEXT", "")
S("ENCHANT_SPECIALIZATION", "")
S("MSG_REQUESTED_INVITE", "%s requests an invite.")
S("MSG_SUGGESTED_INVITE", "%s suggests inviting %s.")
S("LFD_REQUIRED_LEVEL", "Requires level %d")
S("HAS_RAID_CHECKPOINT", "")
S("INSTANCE_UNAVAILABLE_DIFFICULTY_NOT_RELEASED", "")
S("MUST_HAVE_S_PVE_POWER_OR_HIGHER", "")
S("MUST_OBTAIN_ILVL_S_OR_HIGHER", "")

-- CoA's error window (ErrorHandler).
S("ERROR_HANDLER", "Errors")
S("ERROR_HANDLER_CALL_BLOCKED", "Blocked call: %s")
S("ERROR_HANDLER_CALL_PROTECTED", "Protected call: %s")
S("ERROR_HANDLER_CURRENT", "Error %d of %d")
S("ERROR_HANDLER_NEW_ERROR", "New error")
S("ERROR_HANDLER_NO_ERRORS", "No errors")
S("ERROR_HANDLER_PREVIOUS", "Previous")
S("ERROR_HANDLER_STOPPED", "Stopped")
S("ERROR_HANDLER_TOOLTIP_HINT", "")

-- Constants from CoA's Constants.lua that the window reads.
if COA_AUTO_SHOW_TALENTS_LEVEL == nil then
    COA_AUTO_SHOW_TALENTS_LEVEL = 10
end

-- The specialization slot spells: the server's CoASpecSlots::SWAP_SPELLS, in slot order.
if SPEC_SWAP_SPELLS == nil then
    SPEC_SWAP_SPELLS = {
        979993, 979994, 979995, 979996, 979997, 979986, 979987, 979988, 84874, 84876,
        84878, 84880, 84882, 84884, 84886, 84888, 84890, 84892, 84894, 84896,
    }
end
if IS_SPEC_SWAP_SPELL == nil then
    IS_SPEC_SWAP_SPELL = {}
    for index, spellID in ipairs(SPEC_SWAP_SPELLS) do
        IS_SPEC_SWAP_SPELL[spellID] = index
    end
end
