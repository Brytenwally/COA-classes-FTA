/*
 * Stand-ins for parts of CoA's AscensionCompat.cpp that are not ported:
 *   - AscensionClassService: talents, specializations, class spell learning (tied to CoA's client protocol);
 *   - AscensionCollectionService: vanity appearances and form incarnations;
 *   - AscensionDisplayPatchService: client DBC rows streamed at login (needs CoA's client extension).
 *
 * TODO: replace these once the talent system and client data path for FTA are decided.
 */

#include "AscensionIncarnation.h"
#include "AscensionPrimalistSpiritBeast.h"
#include "AscensionPrimalistWeapons.h"
#include "AscensionSpecialization.h"
#include "AscensionStarcaller.h"
#include "AscensionWitchHunterCompletion.h"
#include "Player.h"

// CoA: talent replacement spells for the active specialization. No specialization system yet.
uint32 SynchronizeAscensionTalentReplacements(Player* /*player*/)
{
    return 0;
}

// CoA also requires the Primalist beast specialization (59). FTA has no specializations yet,
// so only the class, level and learned spell are checked.
bool IsAscensionPrimalistTameEligible(Player const* player)
{
    return player && player->getClass() == CLASS_WILDWALKER && player->GetLevel() >= 10 && player->HasSpell(92148);
}

bool IsAscensionPrimalistWeaponsEligible(Player const* player, bool /*allowUnconfirmed*/)
{
    return player && player->getClass() == CLASS_WILDWALKER && player->GetLevel() >= 20 && player->HasSpell(537218);
}

// CoA streams Starcaller mana costs to its client as patched Spell rows. Nothing to send on FTA.
void AscensionStarcaller::SendClientCosts(Player* /*player*/, uint32 /*maxMana*/) { }
void AscensionStarcaller::SendClientCost(Player* /*player*/, uint32 /*spellId*/) { }

// Vanity appearance for the Shadowhound: 0 keeps the default display.
uint32 AscensionWitchHunter::GetShadowhoundDisplay(Player* /*player*/)
{
    return 0;
}

// Form incarnations are a CoA collection feature.
bool AscensionIncarnation::HasActiveFormIncarnation(Player* /*player*/)
{
    return false;
}
