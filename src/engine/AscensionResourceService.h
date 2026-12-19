#ifndef MOD_COA_ASCENSION_RESOURCE_SERVICE_H
#define MOD_COA_ASCENSION_RESOURCE_SERVICE_H

#include "Define.h"
#include "SharedDefines.h"

class ChatHandler;
class Player;
class Spell;
class SpellInfo;
class Unit;

// Entry points of the class resource service (AscensionResourceService.cpp).
void AscensionResourcesValidate();
void AscensionResourcesOnLogin(Player* player);
void AscensionResourcesOnUpdate(Player* player, uint32 diff);
void AscensionResourcesOnLogout(Player* player);
bool AscensionResourcesCanPrepare(Spell* spell);
void AscensionResourcesCheckCast(Spell* spell, SpellCastResult& result);
void AscensionResourcesOnCast(Spell* spell);
void AscensionResourcesOnHit(Spell* spell, Unit* target, uint8 missInfo, uint32 damage, bool critical);
void AscensionResourcesOnBlock(Player* player);
void AscensionResourcesOnPeriodicTick(Unit* target, Unit* attacker, uint32 damage, SpellInfo const* spellInfo);
void AscensionResourcesSendStatus(ChatHandler* handler);

#endif
