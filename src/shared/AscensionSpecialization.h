#ifndef ASCENSION_SPECIALIZATION_H
#define ASCENSION_SPECIALIZATION_H

#include "Define.h"

#include <functional>
#include <string>
#include <vector>

class Player;

namespace AscensionCoATalentState
{
struct KnownEntry;
}

uint32 GetAscensionActiveSpecialization(Player const* player);

bool SwitchAscensionSpecialization(Player* player, uint32 specializationId);

using AscensionSpecializationSwitchGuard =
    std::function<std::string(Player* player, uint32 activeSpecializationId, uint32 requestedSpecializationId)>;

void AddAscensionSpecializationSwitchGuard(AscensionSpecializationSwitchGuard guard);

void AddAscensionSpecializationSlotSwitchGuard(AscensionSpecializationSwitchGuard guard);

std::string AscensionSpecializationSwitchRefusal(Player* player, uint32 activeSpecializationId,
    uint32 requestedSpecializationId);

void ClearAscensionSpecializationSlots(Player* player);

uint32 ForgetAscensionClassTalents(Player* player);

// Runs `changes` (any number of SetAscensionTalentRank calls) with one check of the whole progression after the last of
// them, in place of one after each.
void BatchAscensionTalents(Player* player, std::function<void()> const& changes);

uint32 GetAscensionTalentRank(Player const* player, uint32 entryId);

bool RestoreAscensionSpecializationSignature(Player* player);

std::vector<AscensionCoATalentState::KnownEntry> GetAscensionKnownTalentEntries(Player const* player);

bool SetAscensionTalentRank(Player* player, uint32 entryId, uint32 rank);

// After SetAscensionTalentRank on a player's own character: stores the build, and shows it in the talent window.
void CommitAscensionTalents(Player* player);

uint32 SynchronizeAscensionTalentReplacements(Player* player);

bool IsAscensionCustomClassId(uint8 classId);

struct AscensionClassAbility
{
    uint32 SpellId;
    uint32 FirstSpellId;
    uint16 SpecId;
    uint8 RequiredLevel;
};

std::vector<AscensionClassAbility> GetAscensionClassAbilities(uint8 classId);

#endif
