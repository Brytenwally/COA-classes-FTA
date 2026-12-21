/*
 * Stand-ins for parts of CoA's AscensionCompat.cpp that are not ported:
 *   - AscensionCollectionService: vanity appearances and form incarnations;
 *   - AscensionDisplayPatchService: client DBC rows streamed at login (needs CoA's client extension).
 *
 * AscensionClassService itself is ported in CoAClassService.cpp.
 */

#include "AscensionIncarnation.h"
#include "AscensionPrimalistSpiritBeast.h"
#include "AscensionStarcaller.h"
#include "AscensionWitchHunterCompletion.h"
#include "Player.h"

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
