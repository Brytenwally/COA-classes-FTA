/*
 * Stand-in for CoA's AscensionBattlegroundCombat.h.
 *
 * On CoA the stat readers scale player stats by battleground bracket rules.
 * FTA has no such rules, so every reader returns the plain player value.
 */

#ifndef MOD_COA_CLASSES_ASCENSION_BATTLEGROUND_COMBAT_H
#define MOD_COA_CLASSES_ASCENSION_BATTLEGROUND_COMBAT_H

#include "Player.h"
#include "SpellInfo.h"

namespace AscensionBattlegroundCombat
{
    // On CoA this marks which spell the stat readers scale for.
    class StatTermScope
    {
    public:
        StatTermScope(Unit const* /*caster*/, Unit const* /*originalCaster*/, Unit const* /*target*/,
            SpellInfo const* /*spell*/, uint8 /*effIndex*/) { }
        StatTermScope(StatTermScope const&) = delete;
        StatTermScope& operator=(StatTermScope const&) = delete;
    };

    class StatTermReader
    {
    public:
        StatTermReader(Player* player, SpellInfo const* /*spell*/, uint8 /*effIndex*/) : _player(player) { }

        float AttackPower(WeaponAttackType attType) const { return _player->GetTotalAttackPowerValue(attType); }
        int32 SpellPower(SpellSchoolMask schoolMask) const { return _player->SpellBaseDamageBonusDone(schoolMask); }
        int32 HealingPower(SpellSchoolMask schoolMask) const { return _player->SpellBaseHealingBonusDone(schoolMask); }
        float Stat(Stats stat) const { return _player->GetStat(stat); }

    private:
        Player* _player;
    };

    inline int32 StatTermSpellPower(Unit const* /*caster*/, SpellInfo const* /*spell*/, uint8 /*effIndex*/, int32 value)
    {
        return value;
    }

    inline int32 StatTermHealingPower(Unit const* /*caster*/, SpellInfo const* /*spell*/, uint8 /*effIndex*/, int32 value)
    {
        return value;
    }

    inline float StatTermAttackPower(Unit const* /*caster*/, SpellInfo const* /*spell*/, uint8 /*effIndex*/,
        WeaponAttackType /*attType*/, float value)
    {
        return value;
    }

    // FTA has no battleground bracket output scaling: these are identity values.
    inline uint8 SharedTopLevel(Unit const* /*self*/, Unit const* /*other*/) { return 0; }

    inline uint32 ScaledOutput(Unit const* /*source*/, Unit const* /*target*/, uint32 amount,
        SpellInfo const* /*spell*/, bool /*healing*/, bool /*absorb*/ = false)
    {
        return amount;
    }

    inline float UnscaledFactor(Unit const* /*source*/, Unit const* /*target*/, SpellInfo const* /*spell*/,
        bool /*healing*/, bool /*absorb*/ = false)
    {
        return 1.0f;
    }

    inline float UnitUnscaledFactor(Unit const* /*unit*/) { return 1.0f; }

    inline int32 StatTermSpellPowerForSpell(Unit const* /*caster*/, SpellInfo const* /*spell*/, int32 value)
    {
        return value;
    }
}

#endif
