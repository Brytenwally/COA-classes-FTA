// Connects the core's script hooks to the CoA class mechanics.
// Ported from the class parts of CoA's AscensionCompat scripts (azerothcore-wotlk-coa src/server/coa).

#include "CoAClassMechanics.h"
#include "CoAClassesConfig.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "Spell.h"
#include "SpellAuras.h"

class CoAClassWorldScript : public WorldScript
{
public:
    CoAClassWorldScript() : WorldScript("CoAClassWorldScript", { WORLDHOOK_ON_AFTER_CONFIG_LOAD }) { }

    void OnAfterConfigLoad(bool /*reload*/) override
    {
        CoAClassesConfig::Load();
    }
};

class CoAClassGlobalScript : public GlobalScript
{
public:
    CoAClassGlobalScript() : GlobalScript("CoAClassGlobalScript", { GLOBALHOOK_ON_LOAD_SPELL_CUSTOM_ATTR }) { }

    void OnLoadSpellCustomAttr(SpellInfo* spellInfo) override
    {
        if (CoAClassesConfig::Enabled())
            ApplyCoAClassSpellChanges(spellInfo);
    }
};

class CoAClassAllSpellScript : public AllSpellScript
{
public:
    CoAClassAllSpellScript()
        : AllSpellScript("CoAClassAllSpellScript", { ALLSPELLHOOK_ON_CAST, ALLSPELLHOOK_ON_BEFORE_EFFECTS }) { }

    void OnSpellCast(Spell* spell, Unit* /*caster*/, SpellInfo const* /*spellInfo*/, bool /*skipCheck*/) override
    {
        if (CoAClassesConfig::Enabled())
            HandleCoAClassCast(spell);
    }

    void OnSpellBeforeEffects(Spell* spell, Unit* /*caster*/, SpellInfo const* /*spellInfo*/) override
    {
        if (CoAClassesConfig::Enabled())
            PrepareCoAClassEffects(spell);
    }
};

class CoAClassUnitScript : public UnitScript
{
public:
    CoAClassUnitScript() : UnitScript("CoAClassUnitScript", true, { UNITHOOK_ON_AURA_APPLY, UNITHOOK_ON_AURA_REMOVE }) { }

    void OnAuraApply(Unit* unit, Aura* aura) override
    {
        if (CoAClassesConfig::Enabled() && unit && unit->IsPlayer() && aura)
            HandleCoAClassAura(unit->ToPlayer(), aura->GetId(), true);
    }

    void OnAuraRemove(Unit* unit, AuraApplication* aurApp, AuraRemoveMode /*mode*/) override
    {
        if (CoAClassesConfig::Enabled() && unit && unit->IsPlayer() && aurApp && aurApp->GetBase())
            HandleCoAClassAura(unit->ToPlayer(), aurApp->GetBase()->GetId(), false);
    }
};

void AddCoAClassCoreScripts()
{
    new CoAClassWorldScript();
    new CoAClassGlobalScript();
    new CoAClassAllSpellScript();
    new CoAClassUnitScript();
}
