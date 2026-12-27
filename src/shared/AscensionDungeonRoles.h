#ifndef ASCENSION_DUNGEON_ROLES_H
#define ASCENSION_DUNGEON_ROLES_H

#include "Define.h"

class Player;

// The Dungeon Finder roles of each specialization, as on CoA. Melee, ranged, caster and support specializations
// all queue as damage; two supports, Fleshweaver and Grovekeeper, may queue as healer too. The client has the
// same table in client/CoACompat/CoACompat_Roles.lua.
namespace AscensionDungeonRoles
{
    // The values of lfg::LfgRoles.
    constexpr uint8 Tank = 0x02;
    constexpr uint8 Healer = 0x04;
    constexpr uint8 Damage = 0x08;
    constexpr uint8 Any = Tank | Healer | Damage;

    constexpr uint8 For(uint32 specializationId)
    {
        switch (specializationId)
        {
            case 9:   // Felsworn, Tyrant
            case 17:  // Knight of Xoroth, Defiance
            case 21:  // Guardian, Vanguard
            case 22:  // Templar, Oathkeeper
            case 48:  // Sun Cleric, Seraphim
            case 52:  // Venomancer, Fortitude
            case 57:  // Reaper, Domination
            case 60:  // Primalist, Mountain King
            case 96:  // Cultist, Dreadnought
            case 97:  // Witch Hunter, Black Knight
            case 99:  // Bloodmage, Eternal
            case 100: // Starcaller, Moon Guard
                return Tank;
            case 6:   // Witch Doctor, Brewing
            case 31:  // Chronomancer, Time
            case 37:  // Pyromancer, Flameweaving
            case 40:  // Cultist, Heretic
            case 43:  // Starcaller, Moon Priest
            case 51:  // Tinker, Invention
            case 98:  // Sun Cleric, Blessings
            case 101: // Venomancer, Vizier
                return Healer;
            case 25:  // Bloodmage, Fleshweaver
            case 58:  // Primalist, Grovekeeper
                return Healer | Damage;
            default:
                return Damage;
        }
    }

    // The roles a player of this specialization queues with after choosing `chosen` (other bits, the leader's, are
    // kept). A choice the specialization can't play becomes all it can: the stock client only knows its own classes.
    constexpr uint8 Allowed(uint32 specializationId, uint8 chosen)
    {
        uint8 const allowed = For(specializationId);
        uint8 const kept = chosen & allowed;
        return uint8((chosen & ~Any) | (kept ? kept : allowed));
    }

    // The roles the player chose in the Dungeon Finder window, as its client reported them; 0 when it did not.
    uint8 Chosen(Player const* player);

    static_assert(Allowed(20, Damage | Healer | Tank | 1) == (Damage | 1)); // a damage support
    static_assert(Allowed(25, Healer) == Healer && Allowed(58, Tank) == (Healer | Damage));
    static_assert(Allowed(98, Damage) == Healer && Allowed(0, Tank) == Damage);
}

#endif
