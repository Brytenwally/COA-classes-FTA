/*
 * This file is part of mod-coa-classes. It is CoA's AscensionClassService
 * (azerothcore-wotlk-coa src/server/coa/AscensionCompat.cpp), brought over
 * as one unit: class spells by level, talents, specializations and their
 * stored builds. CoA-only systems (Wildcard, Freepick, vanity) are cut and
 * CoA's custom packets go over addon messages instead.
 */

#include "AscensionClassTuning.h"
#include "AscensionCoATalentData.h"
#include "AscensionFelsworn.h"
#include "AscensionPooledVitality.h"
#include "AscensionPrimalistWeapons.h"
#include "AscensionRacialAbilities.h"
#include "AscensionRunemasterEchoes.h"
#include "AscensionStarcaller.h"
#include "AscensionCoATalentState.h"
#include "AscensionCustomClassData.h"
#include "AscensionDungeonRoles.h"
#include "AscensionSpecialization.h"
#include "AscensionSpellProgressionData.h"
#include "AscensionStarterData.h"
#include "AscensionTalentReplacementData.h"
#include "AscensionTaughtAbilityData.h"
#include "Chat.h"
#include "CoAClassesConfig.h"
#include "DBCStores.h"
#include "Log.h"
#include "ObjectAccessor.h"
#include "ObjectMgr.h"
#include "Pet.h"
#include "Player.h"
#include "ScriptMgr.h"
#include "SpellScript.h"
#include "SpellScriptLoader.h"
#include "Spell.h"
#include "SpellMgr.h"
#include "StringFormat.h"
#include "Trainer.h"
#include "Tokenize.h"
#include "WorldPacket.h"
#include "WorldSession.h"
#include <algorithm>
#include <array>
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <optional>
#include <set>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

// Defined in AscensionResourceService.cpp.
bool IsAscensionCustomClass(Player const* player);

namespace
{
constexpr char ASCENSION_ACTIVE_SPEC_SETTING[] = "core.ascension_active_spec";
constexpr char ASCENSION_TALENT_BUILD_SETTING_PREFIX[] = "core.ascension_build.";
constexpr char ASCENSION_PURCHASED_RANKS_SETTING[] = "core.ascension_purchased_ranks";
constexpr char ASCENSION_RESET_CREDITS_SETTING[] = "core.ascension_reset_credits";

std::vector<uint32> GetAscensionRacialSpells(Player const* player)
{
    std::vector<uint32> spells;
    for (auto const& skill : AscensionRacialAbilities::Skills)
        if (skill.RaceId == player->getRace())
            for (SkillLineAbilityEntry const* ability : GetSkillLineAbilitiesBySkillLine(skill.SkillId))
                if (AscensionRacialAbilities::CanLearn(*ability, player->getRace(), player->getClass()))
                    spells.push_back(ability->Spell);

    std::sort(spells.begin(), spells.end());
    spells.erase(std::unique(spells.begin(), spells.end()), spells.end());
    return spells;
}

bool IsForeignRacialSpell(Player const* player, uint32 spellId)
{
    auto const bounds = sSpellMgr->GetSkillLineAbilityMapBounds(spellId);
    if (bounds.first == bounds.second)
        return false;

    bool racial = false;
    for (auto itr = bounds.first; itr != bounds.second; ++itr)
    {
        uint8 race = AscensionRacialAbilities::GetRace(itr->second->SkillLine);
        if (!race)
            return false;
        racial = true;
        if (race == player->getRace() &&
            AscensionRacialAbilities::CanLearn(*itr->second, player->getRace(), player->getClass()))
            return false;
    }
    return racial;
}

struct FelswornRiftGrant
{
    uint32 SpellId;
    uint8 RequiredLevel;
};

constexpr std::array<FelswornRiftGrant, 4> FelswornHordeCapitalRifts =
{{
    {535598, 26},
    {535599, 30},
    {535600, 36},
    {535602, 40}
}};

constexpr uint32 BLOODMAGE_FLESHWEAVER_SPEC = 25;
constexpr uint32 SPELL_TALENT_LEARNING_CUE = 47292;

namespace ResilientConstitution
{
constexpr uint32 LegacyAura = 552011;
}

// CoA keeps up to 20 specialization slots, each switched to by its own spell.
namespace CoASpecSlots
{
constexpr std::size_t COUNT = 20;
constexpr std::array<uint32, COUNT> SWAP_SPELLS = { 979993, 979994, 979995, 979996, 979997, 979986, 979987,
    979988, 84874, 84876, 84878, 84880, 84882, 84884, 84886, 84888, 84890, 84892, 84894, 84896 };
}

// From CoA's AscensionFreepickRules: the points spent on entries whose own
// investment threshold is below the given minimum.
uint32 InvestedBelowThreshold(std::vector<std::pair<uint32, uint32>> const& costAndThreshold, uint32 minimum)
{
    uint32 total = 0;
    for (auto const& [cost, threshold] : costAndThreshold)
        if (!minimum || threshold < minimum)
            total += cost;
    return total;
}

// CoA's core batches action bar updates and keeps buttons of spells not yet
// known; FTA's core has neither, so these stand in for those Player members.
namespace CoAActionBars
{
struct BatchScope
{
    explicit BatchScope(Player*) { }
};

inline uint32 SavedSpell(Player const*, uint32 spellId)
{
    return spellId;
}

// The rank of a spell chain the player knows, highest first.
inline uint32 ResolveActive(Player const* player, uint32 spellId)
{
    if (!spellId || player->HasSpell(spellId))
        return spellId;
    uint32 best = spellId;
    for (uint32 rank = sSpellMgr->GetFirstSpellInChain(spellId); rank; rank = sSpellMgr->GetNextSpellInChain(rank))
        if (player->HasSpell(rank))
            best = rank;
    return best;
}

inline std::set<uint32> Capture(Player* player)
{
    std::set<uint32> spells;
    for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
        if (ActionButton const* action = player->GetActionButton(button);
            action && action->GetType() == ACTION_BUTTON_SPELL && player->HasSpell(action->GetAction()))
            spells.insert(action->GetAction());
    return spells;
}

inline void Reconcile(Player* player, std::set<uint32> const& before)
{
    bool changed = false;
    for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
    {
        ActionButton const* action = player->GetActionButton(button);
        if (!action || action->GetType() != ACTION_BUTTON_SPELL ||
            !before.contains(action->GetAction()) || player->HasSpell(action->GetAction()))
            continue;
        uint32 const resolved = ResolveActive(player, action->GetAction());
        if (resolved && resolved != action->GetAction() && player->HasSpell(resolved))
        {
            player->addActionButton(button, resolved, ACTION_BUTTON_SPELL);
            changed = true;
            continue;
        }
        player->removeActionButton(button);
        changed = true;
    }
    if (changed)
        player->SendActionButtons(1);
}
}

// CoA sends the talent state in its own packets, read by its client DLL. The
// FTA client gets the same bodies as addon whispers instead:
// "COA1\t<op>\t<part>\t<parts>\t<hex>", at most 200 hex digits a part.
enum CoATalentMessage : uint16
{
    SMSG_CHARACTER_ADVANCEMENT_ACTIVE_SPEC = 'A',
    SMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES = 'K',
    SMSG_CHARACTER_ADVANCEMENT_CREDITS = 'C',
    SMSG_INSPECT_CHARACTER_ADVANCEMENT_RESULT = 'I',
    SMSG_CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT = 'U',
    SMSG_CHARACTER_ADVANCEMENT_PURGE_TALENTS_RESULT = 'P'
};

namespace CoATalentTransport
{
constexpr char PREFIX[] = "COA1";
constexpr std::size_t PART_HEX = 200;

void Send(Player* player, WorldPacket const& packet)
{
    WorldSession* session = player ? player->GetSession() : nullptr;
    if (!session || session->IsHeadless())
        return;

    static char const digits[] = "0123456789abcdef";
    std::string hex;
    hex.reserve(packet.size() * 2);
    for (std::size_t index = 0; index < packet.size(); ++index)
    {
        uint8 const byte = packet.contents()[index];
        hex += digits[byte >> 4];
        hex += digits[byte & 0xF];
    }

    std::size_t const parts = std::max<std::size_t>(1, (hex.size() + PART_HEX - 1) / PART_HEX);
    for (std::size_t part = 0; part < parts; ++part)
    {
        std::string const message = Acore::StringFormat("{}\t{}\t{}\t{}\t{}", PREFIX, char(packet.GetOpcode()),
            part + 1, parts, hex.substr(part * PART_HEX, PART_HEX));
        WorldPacket data;
        ChatHandler::BuildChatPacket(data, CHAT_MSG_WHISPER, LANG_ADDON, player, player, message);
        session->SendPacket(&data);
    }
}
}
bool ReceivesClientRequests(Player const *player) {
  return !player->GetSession()->IsHeadless();
}


struct SpellTaughtBySpell
{
    uint32 SpellId;
    uint32 TeacherSpellId;
};

constexpr std::array<SpellTaughtBySpell, 1> SpellsTaughtByKnownSpells =
{{
    {801294, 804492}
}};

bool CanGrantAscensionRacialSpell(Player const* player, uint32 spellId)
{
    if (!AscensionFelsworn::CanLearnRift(player, spellId) || !AscensionStarcaller::CanLearnMount(player, spellId))
        return false;
    bool racial = false;
    auto const bounds = sSpellMgr->GetSkillLineAbilityMapBounds(spellId);
    for (auto itr = bounds.first; itr != bounds.second; ++itr)
        if (AscensionRacialAbilities::GetRace(itr->second->SkillLine))
        {
            racial = true;
            if (AscensionRacialAbilities::CanLearn(*itr->second, player->getRace(), player->getClass()))
                return true;
        }
    return !racial;
}

std::vector<AscensionSpecializationSwitchGuard>& SpecializationSwitchGuards()
{
    static std::vector<AscensionSpecializationSwitchGuard> guards;
    return guards;
}

std::vector<AscensionSpecializationSwitchGuard>& SpecializationSlotSwitchGuards()
{
    static std::vector<AscensionSpecializationSwitchGuard> guards;
    return guards;
}

std::string SpecializationSwitchRefusal(Player* player, uint32 activeSpecializationId,
                                        uint32 requestedSpecializationId)
{
    for (AscensionSpecializationSwitchGuard const& guard : SpecializationSwitchGuards())
        if (std::string refusal = guard(player, activeSpecializationId, requestedSpecializationId);
            !refusal.empty())
            return refusal;
    return {};
}

struct UpdateEntriesRefusal
{
    char const* Result = "CA_UPDATE_ENTRIES_UNKNOWN";
    char const* Learn = "";
    uint32 Entry = 0;
    uint32 Rank = 0;
    std::string Detail;
    bool Announce = false;
};

UpdateEntriesRefusal SpecializationSwitchRefused(uint32 specializationId, std::string reason)
{
    if (!reason.empty())
        return { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_MODE_RESTRICTED", 0, 0, std::move(reason), true };
    return { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_WRONG_CLASS", 0, 0,
             Acore::StringFormat("Specialization {} is not valid for your custom class.", specializationId) };
}
class AscensionClassService {
public:
    struct ClassProgressionIndex
    {
        std::vector<AscensionCompatData::CoATalentEntry const*> allTalents;
        std::vector<AscensionCompatData::CoATalentEntry const*> paidTalents;
        std::vector<AscensionCompatData::CoATalentEntry const*> automaticTalents;
        std::vector<AscensionCompatData::CoATalentEntry const*> selectableFreeTalents;
        std::unordered_set<uint32> entrySpells;
        std::unordered_map<uint32, uint32> spellOwnerCount;
        std::vector<AscensionCompatData::ClassSpell const*> classSpells;
        std::vector<AscensionCompatData::ClassSpell const*> legacyClassSpells;
        std::vector<AscensionLiveBaseline::Spell const*> baselineSpells;
        std::unordered_set<uint32> baselineProficiencies;
        std::unordered_set<uint32> unresolvedTrainerSpells;
        std::vector<AscensionProgression::Rank const*> progressionRanks;
        std::vector<AscensionCompatData::TaughtAbility const*> taughtAbilities;
        std::vector<AscensionCompatData::TalentReplacement const*> talentReplacements;
        std::unordered_map<uint32, std::vector<uint32>> talentProficienciesByProficiency;
    };

    struct ProgressionTables
    {
        std::array<ClassProgressionIndex, MAX_CLASSES> byClass{};
        std::unordered_map<uint32, uint32> selectableFreeGroupByEntry;
        std::unordered_set<uint32> sharedPaidEntries;
        std::unordered_set<uint32> taughtParentSpells;
        std::unordered_set<uint32> replacementParentSpells;
        std::unordered_set<uint32> replacementOriginalRoots;
        std::unordered_set<uint32> proficiencySpells;
        std::unordered_set<uint32> talentProficiencySpells;
        std::unordered_map<uint32, uint8> rankRequiredLevelBySpell;
    };

    struct ActiveBatch
    {
        uint32 guid = 0;
        bool runProgression = false;
        bool taughtDirty = false;
        bool replacementsDirty = false;
        bool proficienciesDirty = false;
        bool echoesDirty = false;
        bool fistsDirty = false;
        bool primalistDirty = false;
        bool actionButtonsDirty = false;
    };

    enum class RankGainSource : uint8
    {
        AutomaticProgression,
        BookPurchase,
        OwnedRankRestore,
        DirectLearn
    };

    using RankReplacements = std::vector<std::pair<uint32, uint32>>;

    class RankGainSourceScope
    {
    public:
        RankGainSourceScope(Player const* player, RankGainSource source, RankReplacements* replacements = nullptr)
            : _previous(Slot())
        {
            uint32 const scopedGuid = player->GetGUID().GetCounter();
            bool const restoresOwnedRanks = source == RankGainSource::OwnedRankRestore ||
                (_previous.guid == scopedGuid && _previous.restoresOwnedRanks);
            if (!replacements && _previous.guid == scopedGuid)
                replacements = _previous.replacements;
            Slot() = { scopedGuid, source, restoresOwnedRanks, replacements };
        }
        ~RankGainSourceScope() { Slot() = _previous; }
        RankGainSourceScope(RankGainSourceScope const&) = delete;
        RankGainSourceScope& operator=(RankGainSourceScope const&) = delete;

        static std::optional<RankGainSource> Current(Player const* player)
        {
            ScopedSource const& current = Slot();
            if (!current.guid || current.guid != player->GetGUID().GetCounter())
                return std::nullopt;
            return current.source;
        }

        static bool RestoresOwnedRanks(Player const* player)
        {
            ScopedSource const& current = Slot();
            return current.guid && current.guid == player->GetGUID().GetCounter() && current.restoresOwnedRanks;
        }

        static RankReplacements* Replacements(Player const* player)
        {
            ScopedSource const& current = Slot();
            return current.guid == player->GetGUID().GetCounter() ? current.replacements : nullptr;
        }

    private:
        struct ScopedSource
        {
            uint32 guid = 0;
            RankGainSource source = RankGainSource::DirectLearn;
            bool restoresOwnedRanks = false;
            RankReplacements* replacements = nullptr;
        };

        static ScopedSource& Slot()
        {
            static thread_local ScopedSource slot;
            return slot;
        }

        ScopedSource _previous;
    };

    struct DeferredSwitchCompletion
    {
        bool hasFirstActivationLog = false;
        bool hasBarSpells = false;
        std::set<uint32> barSpellsBefore;
        bool hasSwitchNotice = false;
        uint32 previousSpecialization = 0;
        uint32 removed = 0;
        uint32 restored = 0;
        bool sendInitialActionButtons = false;
    };

    class ProgressionBatchScope
    {
    public:
        ProgressionBatchScope(AscensionClassService& service, Player* player, bool syncProgressionOnExit);
        ~ProgressionBatchScope();
        ProgressionBatchScope(ProgressionBatchScope const&) = delete;
        ProgressionBatchScope& operator=(ProgressionBatchScope const&) = delete;

        void CancelProgressionSync();
        uint32 Flush();

    private:
        AscensionClassService& _service;
        Player* _player = nullptr;
        ActiveBatch _storage;
        ActiveBatch* _batch = nullptr;
        ActiveBatch* _prev = nullptr;
        bool _ownsBatch = false;
        bool _flushed = false;
    };

    static AscensionClassService& Instance()
    {
        static AscensionClassService instance;
        return instance;
    }

    static ProgressionTables const& GetProgressionTables()
    {
        static ProgressionTables const tables = BuildProgressionTables();
        return tables;
    }

    void WarmupProgressionTables() const
    {
        (void)GetProgressionTables();
    }

    static ClassProgressionIndex const* ClassIndex(uint8 classId)
    {
        return classId < MAX_CLASSES ? &GetProgressionTables().byClass[classId] : nullptr;
    }

    ActiveBatch* ActiveBatchFor(Player const* player) const
    {
        if (!player)
            return nullptr;
        ActiveBatch* active = ActiveBatchSlot();
        return active && active->guid == player->GetGUID().GetCounter() ? active : nullptr;
    }

    bool IsBatchActiveFor(Player const* player) const
    {
        return ActiveBatchFor(player) != nullptr;
    }

    // Teaches, for free, every spell the player's class trainer would sell them now. The core's trainer rules decide
    // (level, class and race, previous rank, required spells), then `allowed`.
    static uint32 LearnFromClassTrainer(Player* player, std::function<bool(uint32)> const& allowed)
    {
        // the class's full list: its largest class trainer, as ObjectMgr::GetTrainerFor picks it
        Trainer::Trainer const* own = nullptr;
        for (auto const& [id, candidate] : sObjectMgr->GetTrainers())
            if (candidate.GetTrainerType() == Trainer::Type::Class &&
                candidate.GetTrainerRequirement() == player->getClass() &&
                (!own || candidate.GetSpells().size() > own->GetSpells().size()))
                own = &candidate;
        if (!own)
            return 0;

        uint32 learned = 0;
        std::unordered_set<uint32> tried;
        // A learned rank makes the next one available: repeat until a pass teaches nothing.
        for (bool progress = true; progress;)
        {
            progress = false;
            for (Trainer::Spell const& spell : own->GetSpells())
            {
                if (tried.contains(spell.SpellId) || !CanLearn(spell.SpellId) || !own->CanTeachSpell(player, &spell) ||
                    !allowed(spell.SpellId))
                    continue;

                tried.insert(spell.SpellId);
                if (spell.IsCastable())
                    player->CastSpell(player, spell.SpellId, true);
                else
                    player->learnSpell(spell.SpellId, false);

                // still for sale: the core refused it (a deprecated spell)
                if (own->CanTeachSpell(player, &spell))
                    continue;
                ++learned;
                progress = true;
            }
        }
        return learned;
    }

    // CoAClasses.AutoProgression = 2. The CoA classes go through SynchronizeProgression.
    static void LearnStockClassSpells(Player* player)
    {
        if (CoAClassesConfig::AutoProgressionStockClasses() && !IsAscensionCustomClass(player))
            LearnFromClassTrainer(player, [](uint32) { return true; });
    }

  // The core refuses a spell that crafts an item missing from item_template, and deletes it from every character on
  // each try: asking again at every talent only fills the log and the database queue.
  static bool CanLearn(uint32 spellId)
  {
    SpellInfo const* info = sSpellMgr->GetSpellInfo(spellId);
    return info && SpellMgr::IsSpellValid(info);
  }

  uint32 SynchronizeProgression(Player *player, bool explicitRequest = false) {
    if (!IsAscensionCustomClass(player))
      return 0;

    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return 0;

    ProgressionBatchScope batch(*this, player, false);
    RankGainSourceScope automaticProgressionSource(player, RankGainSource::AutomaticProgression);
    StorePurchasedRanks(player);

    uint32 const activeSpec = GetActiveSpecialization(player);
    AscensionClassTuning::Synchronize(player, activeSpec, CoAClassesConfig::ClassBalance(), true);
    auto const racialSpells = GetAscensionRacialSpells(player);

    std::unordered_set<uint32> allowedBaselineSpells;
    for (AscensionLiveBaseline::Spell const* entry : cls->baselineSpells)
      if (!entry->RaceId || entry->RaceId == player->getRace())
        allowedBaselineSpells.insert(entry->SpellId);

    std::unordered_set<uint32> allowedClassSpells;
    for (AscensionCompatData::ClassSpell const* entry : cls->classSpells)
      if (entry->RequiredLevel <= player->GetLevel())
        allowedClassSpells.insert(entry->SpellId);

    std::unordered_set<uint32> ownedTalentSpells;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->paidTalents)
    {
      if ((activeSpec && entry->SpecId && entry->SpecId != activeSpec) ||
          entry->RequiredLevel > player->GetLevel())
        continue;
      for (uint32 id : entry->SpellIds)
        if (id)
          ownedTalentSpells.insert(id);
    }

    auto currentGrantAllows = [player, activeSpec, cls, &racialSpells, &allowedBaselineSpells,
                               &allowedClassSpells, &ownedTalentSpells](uint32 spellId)
    {
      if (!CanGrantAscensionRacialSpell(player, spellId))
        return false;
      if (std::binary_search(racialSpells.begin(), racialSpells.end(), spellId) ||
          allowedBaselineSpells.contains(spellId) ||
          cls->baselineProficiencies.contains(spellId) ||
          cls->unresolvedTrainerSpells.contains(spellId) ||
          allowedClassSpells.contains(spellId))
        return true;

      uint32 const root = sSpellMgr->GetFirstSpellInChain(spellId);
      if (ownedTalentSpells.contains(spellId) || ownedTalentSpells.contains(root))
        return true;

      bool const taughtByKnownSpell = std::any_of(SpellsTaughtByKnownSpells.begin(),
          SpellsTaughtByKnownSpells.end(),
          [player, spellId](SpellTaughtBySpell const& taught)
          {
            return taught.SpellId == spellId && player->HasSpell(taught.TeacherSpellId);
          });
      if (taughtByKnownSpell)
        return true;

      return player->GetLevel() > 1 && std::any_of(cls->automaticTalents.begin(),
          cls->automaticTalents.end(),
          [player, activeSpec, spellId](AscensionCompatData::CoATalentEntry const* entry)
          {
            return CanGrantAutomaticEntry(player, *entry, activeSpec) &&
                   std::find(entry->SpellIds.begin(), entry->SpellIds.end(), spellId) !=
                       entry->SpellIds.end();
          });
    };

    uint32 removed = 0;
    auto reconcile = [player, &currentGrantAllows, &removed](auto const& entries)
    {
      for (auto const* entry : entries)
        if (player->HasSpell(entry->SpellId) && !currentGrantAllows(entry->SpellId))
        {
          player->removeSpell(entry->SpellId, SPEC_MASK_ALL, false);
          ++removed;
        }
    };
    reconcile(cls->legacyClassSpells);
    reconcile(cls->classSpells);
    if (player->HasSpell(ResilientConstitution::LegacyAura))
    {
      player->removeSpell(ResilientConstitution::LegacyAura, SPEC_MASK_ALL, false);
      player->RemoveAurasDueToSpell(ResilientConstitution::LegacyAura);
      ++removed;
    }
    if (player->getClass() == CLASS_DEMON_HUNTER)
      for (FelswornRiftGrant const& rift : FelswornHordeCapitalRifts)
        if (rift.RequiredLevel > player->GetLevel() && player->HasSpell(rift.SpellId))
        {
          player->removeSpell(rift.SpellId, SPEC_MASK_ALL, false);
          ++removed;
        }
    if (removed)
      LOG_INFO("coa", "Reconciled {} proven class grants for {} against live level {}",
          removed, player->GetName(), uint32(player->GetLevel()));
    std::vector<uint32> foreignRacialSpells;
    for (auto const& knownSpell : player->GetSpellMap())
      if (IsForeignRacialSpell(player, knownSpell.first))
        foreignRacialSpells.push_back(knownSpell.first);
    for (uint32 spellId : foreignRacialSpells)
      player->removeSpell(spellId, SPEC_MASK_ALL, false);
    if (!foreignRacialSpells.empty())
      LOG_INFO("coa", "Removed {} racial abilities that do not belong to race {} for {}",
          uint32(foreignRacialSpells.size()), uint32(player->getRace()), player->GetName());
    uint32 learned = 0;
    bool const botCannotBuyBooksOfAscension = player->GetSession() && player->GetSession()->IsHeadless();
    bool const automaticProgression =
        explicitRequest || CoAClassesConfig::AutoProgression() ||
        botCannotBuyBooksOfAscension;
    for (uint32 spellId : racialSpells)
      if (!player->HasSpell(spellId) && CanLearn(spellId))
      {
        player->learnSpell(spellId, false);
        ++learned;
      }
    for (AscensionLiveBaseline::Spell const* entry : cls->baselineSpells)
      if ((!entry->RaceId || entry->RaceId == player->getRace()) &&
          CanGrantAscensionRacialSpell(player, entry->SpellId) &&
          !player->HasSpell(entry->SpellId) && CanLearn(entry->SpellId))
      {
        player->learnSpell(entry->SpellId, false);
        ++learned;
      }
    for (AscensionCompatData::ClassSpell const* progressionSpell : cls->classSpells)
    {
      if (!automaticProgression ||
          progressionSpell->RequiredLevel > player->GetLevel() ||
          !CanGrantAscensionRacialSpell(player, progressionSpell->SpellId) ||
          player->HasSpell(progressionSpell->SpellId))
        continue;

      if (!sSpellMgr->GetSpellInfo(progressionSpell->SpellId))
      {
        LOG_ERROR("coa",
                  "Cannot teach missing Ascension class spell {} to {}",
                  progressionSpell->SpellId, player->GetName());
        continue;
      }
      if (!CanLearn(progressionSpell->SpellId))
        continue;

      player->learnSpell(progressionSpell->SpellId, false);
      ++learned;
    }
    if (player->getClass() == CLASS_DEMON_HUNTER)
      for (FelswornRiftGrant const& rift : FelswornHordeCapitalRifts)
        if (automaticProgression && rift.RequiredLevel <= player->GetLevel() &&
            CanGrantAscensionRacialSpell(player, rift.SpellId) &&
            !player->HasSpell(rift.SpellId) && CanLearn(rift.SpellId))
        {
          player->learnSpell(rift.SpellId, false);
          ++learned;
        }

    ReconcileRunemasterFists(player, activeSpec);
    if (ActiveBatch* active = ActiveBatchFor(player))
      active->fistsDirty = false;
    learned += SynchronizeAutomaticTalents(player, activeSpec);
    for (AscensionProgression::Rank const* rank : cls->progressionRanks)
    {
      if (!automaticProgression ||
          rank->RequiredLevel > player->GetLevel() ||
          !player->HasSpell(rank->FirstSpellId) || player->HasSpell(rank->SpellId) ||
          (rank->FirstSpellId == 800792 && player->HasAura(520937)))
        continue;

      if (CanLearn(rank->SpellId))
      {
        player->learnSpell(rank->SpellId, false);
        ++learned;
      }
    }

    // What the class trainer sells beyond the lists above. Spells another rule here grants and takes away (talents,
    // taught abilities, proficiencies, superseded class spells) are left to that rule.
    if (automaticProgression)
    {
      std::unordered_set<uint32> managed(cls->entrySpells);
      for (AscensionCompatData::TaughtAbility const* entry : cls->taughtAbilities)
        managed.insert(entry->SpellId);
      for (AscensionCompatData::ClassSpell const* entry : cls->legacyClassSpells)
        managed.insert(entry->SpellId);
      for (AscensionCompatData::ClassSpell const* entry : cls->classSpells)
        managed.insert(entry->SpellId);

      learned += LearnFromClassTrainer(player,
          [player, &managed, &currentGrantAllows](uint32 spellId)
          {
            // trainers still sell the aura removed above
            return spellId != ResilientConstitution::LegacyAura && CanGrantAscensionRacialSpell(player, spellId) &&
                   !GetProgressionTables().proficiencySpells.contains(spellId) &&
                   (sSpellMgr->GetFirstSpellInChain(spellId) != 800792 || !player->HasAura(520937)) &&
                   (!managed.contains(spellId) || currentGrantAllows(spellId));
          });
    }

    learned += RestorePurchasedRanks(player);
    learned += SynchronizeTaughtAbilities(player);
    if (ActiveBatch* active = ActiveBatchFor(player))
      active->taughtDirty = false;
    SynchronizeTalentReplacements(player);
    if (ActiveBatch* active = ActiveBatchFor(player))
      active->replacementsDirty = false;
    RemoveAscensionPrimalistWeapons(player);
    if (ActiveBatch* active = ActiveBatchFor(player))
      active->primalistDirty = false;
    SynchronizeAscensionRunemasterEchoes(player, activeSpec);
    if (ActiveBatch* active = ActiveBatchFor(player))
      active->echoesDirty = false;

    if (learned)
    {
      ChatHandler(player->GetSession())
          .PSendSysMessage("You have learned {} class abilities.", learned);
      LOG_INFO("coa",
               "Restored {} progression spells for {} (class {}, level {})",
               learned, player->GetName(), uint32(player->getClass()),
               uint32(player->GetLevel()));
    }

    batch.Flush();
    return learned;
  }

    bool AffectsTaughtAbilities(uint32 spellId) const
    {
        return GetProgressionTables().taughtParentSpells.contains(spellId);
    }

    uint32 SynchronizeTaughtAbilities(Player* player, bool beforeMap = false)
    {
        if (!IsAscensionCustomClass(player))
            return 0;

        ClassProgressionIndex const* cls = ClassIndex(player->getClass());
        if (!cls)
            return 0;

        uint32 const specializationId = GetActiveSpecialization(player);
        uint32 learned = 0;
        for (AscensionCompatData::TaughtAbility const* entry : cls->taughtAbilities)
        {
            bool const allowed = (!entry->SpecId || specializationId == entry->SpecId) &&
                player->GetLevel() >= entry->RequiredLevel && player->HasSpell(entry->ParentSpellId);
            if (!allowed)
            {
                bool activelyReplacing = false;
                for (AscensionCompatData::TalentReplacement const* replacement : cls->talentReplacements)
                {
                    if (replacement->ClassId != entry->ClassId || replacement->ParentSpellId != entry->ParentSpellId)
                        continue;
                    for (auto const& rank : replacement->Ranks)
                        if (rank.SpellId == entry->SpellId)
                            for (auto const& [spellId, playerSpell] : player->GetSpellMap())
                                if (player->GetTemporarySpellReplacement(spellId) == entry->SpellId)
                                    activelyReplacing = true;
                }
                if (!activelyReplacing)
                    player->removeSpell(entry->SpellId, SPEC_MASK_ALL, true);
                continue;
            }

            bool replacedOriginalOwned = false;
            for (AscensionCompatData::TalentReplacement const* replacement : cls->talentReplacements)
            {
                if (replacement->ClassId != entry->ClassId ||
                    (replacement->SpecId && replacement->SpecId != specializationId) ||
                    replacement->ParentSpellId != entry->ParentSpellId)
                    continue;
                for (auto const& rank : replacement->Ranks)
                    if (rank.SpellId == entry->SpellId)
                        for (auto const& [spellId, playerSpell] : player->GetSpellMap())
                            if (sSpellMgr->GetFirstSpellInChain(spellId) == replacement->OriginalSpellId &&
                                player->HasActiveSpell(spellId))
                                replacedOriginalOwned = true;
            }
            if (replacedOriginalOwned)
                continue;

            auto const& spells = player->GetSpellMap();
            if (spells.find(entry->SpellId) != spells.end() || !sSpellMgr->GetSpellInfo(entry->SpellId))
                continue;

            player->learnSpell(entry->SpellId, true);
            if (player->HasSpell(entry->SpellId))
                ++learned;
        }
        if (!beforeMap && player->getClass() == CLASS_SON_OF_ARUGAL)
        {
            bool const dualWield = player->HasSpell(674);
            if (player->CanDualWield() != dualWield)
            {
                player->SetCanDualWield(dualWield);
                if (!dualWield)
                    player->AutoUnequipOffhandIfNeed();
            }
        }
        return learned;
    }

    bool AffectsTalentReplacements(uint32 spellId) const
    {
        ProgressionTables const& tables = GetProgressionTables();
        return tables.replacementParentSpells.contains(spellId) ||
            tables.replacementOriginalRoots.contains(sSpellMgr->GetFirstSpellInChain(spellId));
    }

    bool IsReplacementOriginalSpell(uint32 spellId) const
    {
        return GetProgressionTables().replacementOriginalRoots.contains(sSpellMgr->GetFirstSpellInChain(spellId));
    }

    uint32 SynchronizeTalentReplacements(Player* player, bool* sentActionButtons = nullptr)
    {
        if (!IsAscensionCustomClass(player))
            return 0;

        ClassProgressionIndex const* cls = ClassIndex(player->getClass());
        if (!cls)
            return 0;

        auto hasSpellOnActionBar = [](Player* target, uint32 spellId)
        {
            for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
                if (ActionButton const* action = target->GetActionButton(button);
                    action && action->GetType() == ACTION_BUTTON_SPELL && action->GetAction() == spellId)
                    return true;
            return false;
        };

        uint32 const specializationId = GetActiveSpecialization(player);
        std::set<uint32> candidates;
        std::map<uint32, uint32> replacements;
        std::map<uint32, bool> clientSwap;
        std::map<uint32, bool> keepsOriginalCast;
        std::map<uint32, uint32> castAs;
        for (AscensionCompatData::TalentReplacement const* entry : cls->talentReplacements)
        {
            std::vector<uint32> reachedRanks;
            Aura const* aura = entry->RequiresAura ? player->GetAura(entry->ParentSpellId, player->GetGUID()) : nullptr;
            bool const parentOwned = entry->RequiresAura ?
                aura && !aura->IsRemoved() && aura->GetStackAmount() >= entry->MinAuraStacks :
                player->HasSpell(entry->ParentSpellId);
            bool const allowed = (!entry->SpecId || specializationId == entry->SpecId) && parentOwned;
            for (auto const& rank : entry->Ranks)
            {
                if (!rank.SpellId)
                    continue;
                candidates.insert(rank.SpellId);
                if (allowed && rank.RequiredLevel <= player->GetLevel() && sSpellMgr->GetSpellInfo(rank.SpellId))
                    reachedRanks.push_back(rank.SpellId);
            }

            std::vector<uint32> activeOriginals;
            for (auto const& [id, spell] : player->GetSpellMap())
            {
                if (sSpellMgr->GetFirstSpellInChain(id) != entry->OriginalSpellId)
                    continue;
                replacements.try_emplace(id, 0);
                if (!reachedRanks.empty() && player->HasActiveSpell(id))
                    activeOriginals.push_back(id);
            }

            std::sort(activeOriginals.begin(), activeOriginals.end(), [](uint32 left, uint32 right)
            {
                return sSpellMgr->GetSpellRank(left) > sSpellMgr->GetSpellRank(right);
            });
            bool const singleAuraProc = entry->RequiresAura && reachedRanks.size() == 1;
            for (std::size_t index = 0; index < activeOriginals.size(); ++index)
            {
                uint32 const orig = activeOriginals[index];
                replacements[orig] =
                    reachedRanks[reachedRanks.size() - 1 - std::min(index, reachedRanks.size() - 1)];
                bool const alreadyClientSwapped = player->GetTemporarySpellReplacement(orig) != orig &&
                    !player->IsTemporarySpellReplacementServerOnly(orig);
                clientSwap[orig] = !singleAuraProc || index == 0 || alreadyClientSwapped ||
                    hasSpellOnActionBar(player, orig);
                keepsOriginalCast[orig] = !entry->RedirectsOriginalCast;
                castAs[orig] = keepsOriginalCast[orig] && !clientSwap[orig] ? activeOriginals.front() : 0;
            }
        }

        std::vector<std::pair<uint32, uint32>> byRank(replacements.begin(), replacements.end());
        std::stable_sort(byRank.begin(), byRank.end(), [](auto const& left, auto const& right)
        {
            return sSpellMgr->GetSpellRank(left.first) < sSpellMgr->GetSpellRank(right.first);
        });

        std::set<uint32> desired;
        for (auto const& [id, replacement] : replacements)
            if (replacement)
                desired.insert(replacement);

        auto isNeededByHigherRank = [&desired](uint32 id)
        {
            return std::any_of(desired.begin(), desired.end(), [id](uint32 rank)
            {
                return sSpellMgr->GetFirstSpellInChain(id) == sSpellMgr->GetFirstSpellInChain(rank) &&
                    sSpellMgr->GetSpellRank(id) < sSpellMgr->GetSpellRank(rank);
            });
        };

        bool hasHigherRankToRemove = false;
        for (uint32 id : candidates)
        {
            if (desired.count(id) || isNeededByHigherRank(id) || !player->HasSpell(id))
                continue;
            if (std::any_of(desired.begin(), desired.end(), [id](uint32 rank)
            {
                return sSpellMgr->GetFirstSpellInChain(id) == sSpellMgr->GetFirstSpellInChain(rank) &&
                    sSpellMgr->GetSpellRank(id) > sSpellMgr->GetSpellRank(rank);
            }))
            {
                hasHigherRankToRemove = true;
                break;
            }
        }

        auto isAllowedTaughtWithoutOriginal = [player, cls, specializationId](uint32 id)
        {
            for (AscensionCompatData::TaughtAbility const* taught : cls->taughtAbilities)
            {
                if (taught->SpellId != id)
                    continue;
                if ((taught->SpecId && taught->SpecId != specializationId) ||
                    player->GetLevel() < taught->RequiredLevel || !player->HasSpell(taught->ParentSpellId))
                    continue;
                bool originalOwned = false;
                for (AscensionCompatData::TalentReplacement const* rep : cls->talentReplacements)
                    if (rep->ClassId == taught->ClassId &&
                        (!rep->SpecId || rep->SpecId == specializationId) &&
                        rep->ParentSpellId == taught->ParentSpellId)
                        for (auto const& rank : rep->Ranks)
                            if (rank.SpellId == id)
                                for (auto const& [spellId, playerSpell] : player->GetSpellMap())
                                    if (sSpellMgr->GetFirstSpellInChain(spellId) == rep->OriginalSpellId &&
                                        player->HasActiveSpell(spellId))
                                        originalOwned = true;
                if (!originalOwned)
                    return true;
            }
            return false;
        };

        auto removeObsolete = [&]()
        {
            for (uint32 id : candidates)
                if (!desired.count(id) && !isNeededByHigherRank(id) && !isAllowedTaughtWithoutOriginal(id))
                    player->removeSpell(id, SPEC_MASK_ALL, true);
        };

        if (hasHigherRankToRemove)
        {
            std::vector<Player::TemporarySpellReplacementChange> clearBatch;
            clearBatch.reserve(byRank.size());
            for (auto const& [id, replacement] : byRank)
            {
                uint32 const current = player->GetTemporarySpellReplacement(id);
                if (current != replacement && (!replacement || !desired.count(current)))
                    clearBatch.push_back({ id, 0, true, true });
            }
            player->SetTemporarySpellReplacements(clearBatch);
            removeObsolete();
        }

        uint32 learned = 0;
        for (uint32 id : desired)
        {
            bool const newlyReplaced = std::any_of(byRank.begin(), byRank.end(), [player, id](auto const& pair)
            {
                return pair.second == id && player->GetTemporarySpellReplacement(pair.first) != id;
            });
            bool const alreadyReplacing = std::any_of(player->GetSpellMap().begin(), player->GetSpellMap().end(),
                [player, id](auto const& entry)
                {
                    return player->GetTemporarySpellReplacement(entry.first) == id;
                });
            if (newlyReplaced && !alreadyReplacing && player->GetSpellMap().find(id) != player->GetSpellMap().end())
                player->removeSpell(id, SPEC_MASK_ALL, true);

            if (player->GetSpellMap().find(id) == player->GetSpellMap().end())
            {
                player->learnSpellWithoutAnnouncement(id);
                if (player->HasSpell(id))
                    ++learned;
            }
        }

        std::vector<Player::TemporarySpellReplacementChange> applyBatch;
        applyBatch.reserve(byRank.size());
        for (auto const& [id, replacement] : byRank)
            applyBatch.push_back({ id, replacement, !replacement || !keepsOriginalCast[id],
                replacement ? clientSwap[id] : true, replacement ? castAs[id] : 0 });
        player->SetTemporarySpellReplacements(applyBatch);

        if (!hasHigherRankToRemove)
            removeObsolete();

        bool barChanged = false;
        for (auto const& [id, replacement] : byRank)
        {
            if (!replacement || !clientSwap[id])
                continue;
            for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
            {
                ActionButton const* action = player->GetActionButton(button);
                if (action && action->GetType() == ACTION_BUTTON_SPELL && action->GetAction() == id)
                {
                    player->addActionButton(button, replacement, ACTION_BUTTON_SPELL);
                    barChanged = true;
                }
            }
        }
        if (barChanged)
        {
            if (sentActionButtons)
                *sentActionButtons = true;
            player->SendInitialActionButtons();
        }
        return learned;
    }

  bool AffectsProficiencies(uint32 spellId) const {
    ProgressionTables const& tables = GetProgressionTables();
    return tables.proficiencySpells.contains(spellId) || tables.talentProficiencySpells.contains(spellId);
  }

  void SynchronizeProficiencies(Player *player) {
    if (!IsAscensionCustomClass(player))
      return;

    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return;

    uint32 const guid = player->GetGUID().GetCounter();
    {
      std::lock_guard<std::mutex> lock(_stateLock);
      if (!_proficiencySynchronizations.insert(guid).second)
        return;
    }

    auto isAllowed = [player, cls](uint32 proficiencySpellId)
    {
      if (cls->baselineProficiencies.contains(proficiencySpellId))
        return true;

      auto const itr = cls->talentProficienciesByProficiency.find(proficiencySpellId);
      if (itr == cls->talentProficienciesByProficiency.end())
        return false;

      return std::any_of(itr->second.begin(), itr->second.end(),
          [player](uint32 talentSpellId)
          {
            return player->HasSpell(talentSpellId);
          });
    };

    uint32 learned = 0;
    uint32 removed = 0;
    for (AscensionCompatData::ProficiencyDefinition const &definition :
         AscensionCompatData::ProficiencyDefinitions) {
      bool const allowed = isAllowed(definition.SpellId);
      if (allowed)
      {
        if (!player->HasSpell(definition.SpellId))
        {
          if (sSpellMgr->GetSpellInfo(definition.SpellId))
          {
            player->learnSpell(definition.SpellId, false);
            ++learned;
          }
          else
          {
            LOG_ERROR("coa",
                      "Cannot teach missing proficiency spell {} to {}",
                      definition.SpellId, player->GetName());
          }
        }

        uint16 const maximum = definition.ScalesWithLevel
                                   ? player->GetMaxSkillValueForLevel()
                                   : 1;
        uint16 const step = player->HasSkill(definition.SkillId)
                                ? player->GetSkillStep(definition.SkillId)
                                : 0;
        player->SetSkill(definition.SkillId, step, maximum, maximum);
        continue;
      }

      if (player->HasSpell(definition.SpellId))
      {
        player->removeSpell(definition.SpellId, SPEC_MASK_ALL, false);
        ++removed;
      }
      if (player->HasSkill(definition.SkillId))
        player->SetSkill(definition.SkillId, 0, 0, 0);
    }

    for (uint16 skill : std::array<uint16, 2>{SKILL_DEFENSE, SKILL_UNARMED})
      if (player->HasSkill(skill))
      {
        uint16 const maximum = player->GetMaxSkillValueForLevel();
        player->SetSkill(skill, player->GetSkillStep(skill), maximum, maximum);
        if (skill == SKILL_DEFENSE)
          player->UpdateDefenseBonusesMod();
      }

    {
      std::lock_guard<std::mutex> lock(_stateLock);
      _proficiencySynchronizations.erase(guid);
    }
    if (learned || removed)
    {
      LOG_INFO("coa",
               "Synchronized proficiencies for {} (class {}, level {}): "
               "learned {}, removed {}",
               player->GetName(), uint32(player->getClass()),
               uint32(player->GetLevel()), learned, removed);
    }
  }

  void OnPlayerLogin(Player *player) {
    if (!IsAscensionCustomClass(player))
    {
      QueueCharacterAdvancementState(player);
      return;
    }

    uint32 const specializationId = player->GetPlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0).value;
    if (specializationId)
    {
        std::lock_guard<std::mutex> lock(_stateLock);
        _activeSpecializations[player->GetGUID().GetCounter()] = specializationId;
    }

    if (auto const* stored = player->FindPlayerSettings(SlotSetting(ActiveSlot(player)));
        stored && stored->size() > 1 && (*stored)[0].value && (*stored)[1].value != player->getClass())
      ClearSlots(player);
    if (sSpellMgr->GetSpellInfo(CoASpecSlots::SWAP_SPELLS[0]))
      player->learnSpell(CoASpecSlots::SWAP_SPELLS[0]);
    {
      RankGainSourceScope loginRestore(player, RankGainSource::OwnedRankRestore);
      SynchronizeProgression(player);
    }
    SynchronizeProficiencies(player);
    QueueCharacterAdvancementState(player);
  }

  void PrepareTaughtAbilitiesBeforeMap(Player* player)
  {
    if (!IsAscensionCustomClass(player) || player->IsInWorld() ||
        !player->GetSession()->PlayerLoading())
      return;

    uint32 const specializationId = player->GetPlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0).value;
    if (specializationId)
    {
        std::lock_guard<std::mutex> lock(_stateLock);
        _activeSpecializations[player->GetGUID().GetCounter()] = specializationId;
    }

    if (uint32 const learned = SynchronizeTaughtAbilities(player, true))
    {
        player->SendInitialSpells();
        LOG_INFO("coa",
                 "Prepared {} taught abilities for {} before entering the world",
                 learned, player->GetName());
    }
  }

  static AscensionCompatData::CoATalentEntry const* FindTalentEntry(uint32 entryId)
  {
    auto const& entries = AscensionCompatData::CoATalentEntries;
    auto itr = std::lower_bound(entries.begin(), entries.end(), entryId,
        [](AscensionCompatData::CoATalentEntry const& entry, uint32 id) { return entry.EntryId < id; });
    return itr != entries.end() && itr->EntryId == entryId ? &*itr : nullptr;
  }

  static std::vector<AscensionCoATalentState::KnownEntry> EntriesOfSpecialization(
      std::vector<AscensionCoATalentState::KnownEntry> known, uint32 specializationId)
  {
    std::erase_if(known, [specializationId](AscensionCoATalentState::KnownEntry const& item)
    {
      AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(item.EntryId);
      return entry && entry->SpecId && entry->SpecId != specializationId;
    });
    return known;
  }

  static AscensionCoATalentState::HasSpell SpellbookOf(Player const* player)
  {
    return [player](uint32 spellId) { return player->HasSpell(spellId); };
  }

  static char const* TabInvestmentShortfall(std::vector<AscensionCoATalentState::KnownEntry> const& build,
                                            AscensionCompatData::CoATalentEntry const& entry)
  {
    bool const classTree = entry.SpecId == 0;
    uint32 const threshold = classTree ? entry.TabAEInvestment : entry.TabTEInvestment;
    if (!threshold)
      return nullptr;

    std::vector<std::pair<uint32, uint32>> contributions;
    for (AscensionCoATalentState::KnownEntry const& other : build)
    {
      if (!other.Rank)
        continue;
      AscensionCompatData::CoATalentEntry const* otherEntry = FindTalentEntry(other.EntryId);
      if (!otherEntry || (otherEntry->SpecId == 0) != classTree ||
          (!classTree && otherEntry->SpecId != entry.SpecId))
        continue;
      uint32 const cost = (classTree ? otherEntry->AECost : otherEntry->TECost) * other.Rank;
      uint32 const otherThreshold = classTree ? otherEntry->TabAEInvestment : otherEntry->TabTEInvestment;
      contributions.emplace_back(cost, otherThreshold);
    }

    if (threshold <= InvestedBelowThreshold(contributions, threshold))
      return nullptr;
    return classTree ? "CA_LEARN_NOT_ENOUGH_INVESTED_AE" : "CA_LEARN_NOT_ENOUGH_INVESTED_TE";
  }

    static std::unordered_set<uint32> const& SharedPaidEntries()
    {
        return GetProgressionTables().sharedPaidEntries;
    }

    static bool SelectedSlot(Player const* player, AscensionCoATalentState::SpecializationSlot& slot)
    {
        auto const* values = player->FindPlayerSettings(SlotSetting(ActiveSlot(player)));
        if (!values)
            return false;
        std::vector<uint32> record;
        record.reserve(values->size());
        for (auto const& value : *values)
            record.push_back(value.value);
        return AscensionCoATalentState::ParseSpecializationSlot(record, slot) &&
            slot.ClassId == player->getClass();
    }

    static uint32 KnownRank(Player const* player, AscensionCompatData::CoATalentEntry const& entry)
    {
        uint32 const learned = AscensionCoATalentState::KnownRank(entry, SpellbookOf(player));
        if (!learned || !SharedPaidEntries().contains(entry.EntryId))
            return learned;
        AscensionCoATalentState::SpecializationSlot slot;
        if (!SelectedSlot(player, slot))
            return learned;
        auto const selected = std::find_if(slot.Entries.begin(), slot.Entries.end(), [&entry](auto const& known)
        {
            return known.EntryId == entry.EntryId;
        });
        return selected == slot.Entries.end() ? 0 : std::min(learned, selected->Rank);
    }

    static void SelectSharedEntryRank(Player* player, AscensionCompatData::CoATalentEntry const& entry, uint32 rank)
    {
        if (!SharedPaidEntries().contains(entry.EntryId))
            return;
        auto slot = LiveSlot(player, Instance().GetActiveSpecialization(player));
        std::erase_if(slot.Entries, [&entry](auto const& known) { return known.EntryId == entry.EntryId; });
        if (rank)
            slot.Entries.push_back({entry.EntryId, rank});
        StoreSlot(player, ActiveSlot(player), slot);
    }

    static bool SharedSpellStillSelected(Player const* player, AscensionCompatData::CoATalentEntry const& entry,
        uint32 spellId)
    {
        if (!SharedPaidEntries().contains(entry.EntryId))
            return false;
        for (uint32 otherId : SharedPaidEntries())
        {
            auto const* other = FindTalentEntry(otherId);
            if (!other || otherId == entry.EntryId || other->ClassId != player->getClass())
                continue;
            uint32 const rank = KnownRank(player, *other);
            for (uint32 index = 0; index < rank; ++index)
                if (other->SpellIds[index] == spellId)
                    return true;
        }
        return false;
    }

  static std::vector<AscensionCoATalentState::KnownEntry> KnownTalentEntries(Player const* player)
  {
    std::vector<AscensionCoATalentState::KnownEntry> known;
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return known;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
      if (uint32 const rank = KnownRank(player, *entry))
        known.push_back({entry->EntryId, rank});
    return known;
  }

  void QueueCharacterAdvancementState(Player* player)
  {
    std::lock_guard<std::mutex> lock(_stateLock);
    _advancementPending.insert(player->GetGUID().GetCounter());
    _advancementSent.erase(player->GetGUID().GetCounter());
  }

  void OnPlayerActiveMover(Player* player)
  {
    {
      std::lock_guard<std::mutex> lock(_stateLock);
      if (!_advancementPending.erase(player->GetGUID().GetCounter()))
        return;
      _advancementSent.insert(player->GetGUID().GetCounter());
    }
    SendCharacterAdvancementState(player);
  }

  void SendCharacterAdvancementState(Player* player)
  {
    WorldPacket packet(SMSG_CHARACTER_ADVANCEMENT_ACTIVE_SPEC, sizeof(uint32) * 2);
    packet << ActiveSlot(player) << uint32(IsAscensionCustomClass(player) ? CoASpecSlots::COUNT : 1);
    CoATalentTransport::Send(player, packet);

    uint32 const sent = SendKnownTalentEntries(player);
    LOG_INFO("coa",
             "Initialized Character Advancement for {} (class {}, level {}) with {} known entries",
             player->GetName(), uint32(player->getClass()), uint32(player->GetLevel()), sent);
  }

  void SendCharacterAdvancementKnownEntries(Player* player)
  {
    {
      std::lock_guard<std::mutex> lock(_stateLock);
      if (!_advancementSent.count(player->GetGUID().GetCounter()))
        return;
    }
    SendKnownTalentEntries(player);
  }

  void SendInspectResult(Player* player, ObjectGuid guid)
  {
    Player* target = ObjectAccessor::FindConnectedPlayer(guid);
    char const* result = "CA_INSPECT_OK";
    if (!target)
      result = "CA_INSPECT_TARGET_NOT_FOUND";
    else if (!target->IsInWorld())
      result = "CA_INSPECT_NOT_IN_WORLD";
    else if (!player->IsWithinDistInMap(target, std::max(INSPECT_DISTANCE, player->GetVisibilityRange())))
      result = "CA_INSPECT_TARGET_NOT_IN_RANGE";

    WorldPacket packet(SMSG_INSPECT_CHARACTER_ADVANCEMENT_RESULT, 64);
    packet << result;
    if (target && std::string_view(result) == "CA_INSPECT_OK")
    {
      std::vector<uint8> const body = AscensionCoATalentState::InspectSpecsPayload(InspectedSpecs(target));
      packet << guid.GetRawValue() << ActiveSlot(target);
      packet.append(body.data(), body.size());
    }
    CoATalentTransport::Send(player, packet);
  }

  static std::vector<std::vector<AscensionCoATalentState::KnownEntry>> InspectedSpecs(Player const* target)
  {
    std::vector<std::vector<AscensionCoATalentState::KnownEntry>> specs;
    if (IsAscensionCustomClass(target))
      for (uint32 slot = 0; slot < CoASpecSlots::COUNT; ++slot)
        specs.push_back(SlotEntries(target, slot));
    else
      specs.push_back(KnownTalentEntries(target));
    return specs;
  }

  static AscensionCoATalentState::ResetCredits ResetCreditsOf(Player* player)
  {
    AscensionCoATalentState::ResetCredits credits{};
    for (uint32 index = 0; index < credits.size(); ++index)
      credits[index] = player->GetPlayerSetting(ASCENSION_RESET_CREDITS_SETTING, index).value;
    return credits;
  }

  static void RaiseResetCredit(Player* player, AscensionCoATalentState::ResetCreditType type)
  {
    uint32 const index = uint32(type) - 1;
    player->UpdatePlayerSetting(ASCENSION_RESET_CREDITS_SETTING, index,
                                player->GetPlayerSetting(ASCENSION_RESET_CREDITS_SETTING, index).value + 1);
  }

  static void SendResetCredits(Player* player)
  {
    AscensionCoATalentState::ResetCredits const credits = ResetCreditsOf(player);
    for (uint32 index = 0; index < credits.size(); ++index)
    {
      WorldPacket packet(SMSG_CHARACTER_ADVANCEMENT_CREDITS, 1 + sizeof(uint32));
      packet << uint8(index + 1) << credits[index];
      CoATalentTransport::Send(player, packet);
    }
  }

  uint32 SendKnownTalentEntries(Player* player)
  {
    SendResetCredits(player);
    std::vector<AscensionCoATalentState::KnownEntry> const known = KnownTalentEntries(player);
    std::vector<uint8> const body = AscensionCoATalentState::KnownEntriesPayload(known);
    WorldPacket packet(SMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES, body.size());
    packet.append(body.data(), body.size());
    CoATalentTransport::Send(player, packet);
    return uint32(known.size());
  }

  bool SetTalentRank(Player* player, AscensionCompatData::CoATalentEntry const& entry, uint32 rank,
                     std::string& error, bool checkBudget = true, bool inBatch = false)
  {
    uint32 const entryId = entry.EntryId;
    if (entry.ClassId != player->getClass())
    {
      error = Acore::StringFormat("Talent entry {} does not belong to your custom class.", entryId);
      return false;
    }

    uint32 activeSpecialization = GetActiveSpecialization(player);
    if (rank > 0 && entry.SpecId != 0 && !activeSpecialization)
    {
      SwitchSpecialization(player, entry.SpecId);
      activeSpecialization = GetActiveSpecialization(player);
    }

    if (rank > 0 && entry.SpecId != 0 && entry.SpecId != activeSpecialization)
    {
      error = Acore::StringFormat(
          "Talent entry {} belongs to specialization {}, but your active specialization is {}.",
          entryId, uint32(entry.SpecId), activeSpecialization);
      return false;
    }

    if (rank > entry.SpellCount)
    {
      error = Acore::StringFormat("Talent entry {} only has {} rank(s).", entryId, uint32(entry.SpellCount));
      return false;
    }

    uint32 const freeChoiceGroup = GetSelectableFreeGroup(entryId);
    bool const automaticallyGranted = entry.AECost == 0 && entry.TECost == 0 && !freeChoiceGroup;
    if (automaticallyGranted && rank != 0 && rank != entry.SpellCount)
    {
      error = Acore::StringFormat("Progression entry {} must use its full automatic rank.", entryId);
      return false;
    }

    if (rank > 0 && player->GetLevel() < entry.RequiredLevel)
    {
      error = Acore::StringFormat("Talent entry {} requires level {}.", entryId, uint32(entry.RequiredLevel));
      return false;
    }

    if (automaticallyGranted)
    {
      bool const grantable = rank == 0 || CanGrantAutomaticEntry(player, entry, activeSpecialization);
      if (!inBatch)
        SynchronizeProgression(player);
      if (!grantable)
      {
        error = Acore::StringFormat("Progression entry {} requires its prerequisite ability.", entryId);
        return false;
      }
      return true;
    }

    uint32 const selectedSpellId = rank > 0 ? entry.SpellIds[rank - 1] : 0;
    if (rank > 0 && (!selectedSpellId || !sSpellMgr->GetSpellInfo(selectedSpellId)))
    {
      error = Acore::StringFormat("Talent entry {} rank {} references a missing server spell.", entryId, rank);
      return false;
    }

    uint32 const currentRank = KnownRank(player, entry);
    if (checkBudget && rank > currentRank && (entry.AECost || entry.TECost))
    {
      uint32 classBudget = 0;
      uint32 specializationBudget = 0;
      if (!TalentBudget(player, classBudget, specializationBudget, error))
        return false;

      bool const classTree = entry.SpecId == 0;
      AscensionCoATalentState::SpentPoints const spent =
          AscensionCoATalentState::Spent(EntriesOfSpecialization(KnownTalentEntries(player), activeSpecialization));
      uint32 const used = classTree ? spent.AE : spent.TE;
      uint32 const budget = classTree ? classBudget : specializationBudget;
      uint32 const cost = (rank - currentRank) * uint32(classTree ? entry.AECost : entry.TECost);
      if (used + cost > budget)
      {
        error = Acore::StringFormat(
            "Talent entry {} rank {} needs {} {} point(s), but {} of the {} available at level {} are spent.",
            entryId, rank, cost, classTree ? "class" : "specialization", used, budget,
            uint32(player->GetLevel()));
        return false;
      }

      std::vector<AscensionCoATalentState::KnownEntry> projected = KnownTalentEntries(player);
      bool replaced = false;
      for (AscensionCoATalentState::KnownEntry& item : projected)
        if (item.EntryId == entryId)
        {
          item.Rank = rank;
          replaced = true;
          break;
        }
      if (!replaced)
        projected.push_back({ entryId, rank });
      if (TabInvestmentShortfall(projected, entry))
      {
        error = Acore::StringFormat("Talent entry {} needs more points invested in its tab first.", entryId);
        return false;
      }
    }

    if (!inBatch)
      StorePurchasedRanks(player);
    if (rank > 0 && freeChoiceGroup)
    {
      if (ClassProgressionIndex const* cls = ClassIndex(player->getClass()))
        for (AscensionCompatData::CoATalentEntry const* other : cls->selectableFreeTalents)
          if (other->SpecId == entry.SpecId && other->EntryId != entryId &&
              GetSelectableFreeGroup(other->EntryId) == freeChoiceGroup)
            for (uint32 spellId : other->SpellIds)
              if (spellId && player->HasSpell(spellId))
                player->removeSpell(spellId, SPEC_MASK_ALL, false);
    }

    SelectSharedEntryRank(player, entry, rank);
    for (uint32 spellId : entry.SpellIds)
      if (spellId && player->HasSpell(spellId) && !SharedSpellStillSelected(player, entry, spellId))
        player->removeSpell(spellId, SPEC_MASK_ALL, false);

    if (rank > 0)
      player->learnSpell(selectedSpellId, false);
    for (uint32 spellId : AscensionCoATalentState::SpellsAboveRank(entry, rank))
      if (player->HasSpell(spellId) && !SharedSpellStillSelected(player, entry, spellId))
        player->removeSpell(spellId, SPEC_MASK_ALL, false);

    if (!inBatch)
      SynchronizeProgression(player);

    if (inBatch)
      LOG_DEBUG("coa", "Set local CoA talent entry {} to rank {} for {} (class {})", entryId, rank,
                player->GetName(), uint32(player->getClass()));
    else
      LOG_INFO("coa", "Set local CoA talent entry {} to rank {} for {} (class {})", entryId, rank,
               player->GetName(), uint32(player->getClass()));
    return true;
  }

  char const* PurgeTalents(Player* player)
  {
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    bool const anyPaid = cls && std::any_of(cls->paidTalents.begin(), cls->paidTalents.end(),
        [player](AscensionCompatData::CoATalentEntry const* entry)
        {
          return KnownRank(player, *entry);
        });
    if (!anyPaid)
      return "CA_PURGE_TALENTS_NO_KNOWN_TALENTS";

    AscensionCoATalentState::PurgePrice const price =
        AscensionCoATalentState::TalentPurgePriceAt(player->GetLevel(), ResetCreditsOf(player));
    if (price.ItemCount && player->GetItemCount(price.Item) >= price.ItemCount)
      player->DestroyItemCount(price.Item, price.ItemCount, true);
    else if (price.Marks && player->GetItemCount(AscensionCoATalentState::MARK_OF_ASCENSION_ITEM) >= price.Marks)
      player->DestroyItemCount(AscensionCoATalentState::MARK_OF_ASCENSION_ITEM, price.Marks, true);
    else if (price.Money && player->HasEnoughMoney(price.Money))
      player->ModifyMoney(-int32(price.Money));
    else if (price.ItemCount || price.Marks || price.Money)
      return "CA_PURGE_TALENTS_NO_PURGE_ITEM";

    ResetPaidTalents(player);
    RaiseResetCredit(player, AscensionCoATalentState::ResetCreditType::TalentReset);
    return "CA_PURGE_TALENTS_OK";
  }

  uint32 ResetPaidTalents(Player* player)
  {
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return 0;

    StorePurchasedRanks(player);
    CoAActionBars::BatchScope actionBarBatch(player);
    ProgressionBatchScope batch(*this, player, true);
    uint32 removed = 0;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->paidTalents)
      for (uint32 spellId : entry->SpellIds)
        if (spellId && player->HasSpell(spellId))
        {
          player->removeSpell(spellId, SPEC_MASK_ALL, false);
          ++removed;
        }

    RemoveOrphanedAutomaticTalents(player, GetActiveSpecialization(player));
    batch.Flush();
    LOG_INFO("coa", "Reset {} paid CoA talent rank(s) for {} (class {})", removed,
             player->GetName(), uint32(player->getClass()));
    return removed;
  }

  bool TalentBudget(Player const* player, uint32& classBudget, uint32& specializationBudget, std::string& error)
  {
    if (AscensionCompatData::GetCoATalentBudget(player->getClass(), player->GetLevel(), classBudget,
                                                specializationBudget))
      return true;

    LOG_ERROR("coa", "No CoA talent budget row for class {} at level {} ({})",
              uint32(player->getClass()), uint32(player->GetLevel()), player->GetName());
    error = Acore::StringFormat("No talent budget is known for class {} at level {}; no rank can be raised.",
                                uint32(player->getClass()), uint32(player->GetLevel()));
    return false;
  }

  static uint32 PersistentRank(Player const* player, AscensionCompatData::CoATalentEntry const& entry)
  {
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return 0;

    uint32 rank = 0;
    for (uint32 index = 0; index < entry.SpellCount; ++index)
    {
      uint32 const spellId = entry.SpellIds[index];
      bool const granted = spellId && std::any_of(cls->classSpells.begin(), cls->classSpells.end(),
          [player, spellId](AscensionCompatData::ClassSpell const* spell)
          {
            return spell->SpellId == spellId && spell->RequiredLevel <= player->GetLevel();
          });
      if (granted)
        rank = index + 1;
    }
    return rank;
  }

  bool ApplyKnownEntriesUpload(Player* player, std::vector<AscensionCoATalentState::KnownEntry> const& upload,
                               UpdateEntriesRefusal& refusal, std::optional<uint32> requestedSpec = std::nullopt)
  {
    AscensionCoATalentState::UploadedSpecialization const uploaded = AscensionCoATalentState::SpecializationOf(upload);
    if (uploaded.Mixed)
    {
      refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "", 0, 0, "The uploaded build mixes specializations." };
      return false;
    }

    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
    {
      refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_WRONG_CLASS", 0, 0,
                  "Custom class data is not available." };
      return false;
    }

    uint32 const activeSpecialization = GetActiveSpecialization(player);
    uint32 const targetSpec = requestedSpec.value_or(uploaded.SpecId ? uploaded.SpecId : activeSpecialization);
    bool const switching = targetSpec != activeSpecialization;
    bool const callerPlacesBar = requestedSpec.has_value();
    std::unordered_map<uint32, uint32> wanted;
    std::unordered_set<uint32> received;
    std::unordered_set<uint32> selectedGroups;
    for (AscensionCoATalentState::KnownEntry const& item : upload)
    {
      AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(item.EntryId);
      if (!entry || entry->ClassId != player->getClass())
      {
        refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_WRONG_CLASS", item.EntryId, item.Rank,
                    Acore::StringFormat("Talent entry {} does not belong to your custom class.", item.EntryId) };
        return false;
      }
      if (!received.insert(item.EntryId).second)
      {
        refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "", item.EntryId, item.Rank,
                    "The uploaded build repeats a talent entry." };
        return false;
      }
      if (item.Rank > entry->SpellCount)
      {
        refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "", entry->EntryId, item.Rank,
                    Acore::StringFormat("Talent entry {} only has {} rank(s).", entry->EntryId,
                                        uint32(entry->SpellCount)) };
        return false;
      }
      if (item.Rank > 0)
      {
        if (player->GetLevel() < entry->RequiredLevel)
        {
          refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_LOW_LEVEL", entry->EntryId, item.Rank,
                      Acore::StringFormat("Talent entry {} requires level {}.", entry->EntryId,
                                          uint32(entry->RequiredLevel)) };
          return false;
        }
        if (!sSpellMgr->GetSpellInfo(entry->SpellIds[item.Rank - 1]))
        {
          refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_BAD_ABILITY", entry->EntryId, item.Rank,
                      Acore::StringFormat("Talent entry {} rank {} references a missing server spell.",
                                          entry->EntryId, item.Rank) };
          return false;
        }
      }
      if (item.Rank && entry->SpecId && entry->SpecId != targetSpec)
      {
        refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_WRONG_CLASS", item.EntryId, item.Rank,
                    "The uploaded build includes an entry of another specialization." };
        return false;
      }
      if (uint32 const group = GetSelectableFreeGroup(item.EntryId); item.Rank && group &&
          !selectedGroups.insert(group).second)
      {
        refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "CA_LEARN_GROUP", item.EntryId, item.Rank,
                    "The uploaded build selects mutually exclusive talents." };
        return false;
      }
      if (entry->AECost || entry->TECost || GetSelectableFreeGroup(entry->EntryId))
        wanted[entry->EntryId] = item.Rank;
    }

    std::vector<AscensionCoATalentState::KnownEntry> priced;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->paidTalents)
    {
      if (entry->SpecId && entry->SpecId != targetSpec)
        continue;
      auto itr = wanted.find(entry->EntryId);
      uint32 const rank = std::max(itr == wanted.end() ? 0 : itr->second, PersistentRank(player, *entry));
      if (rank)
        priced.push_back({ entry->EntryId, rank });
    }

    AscensionCoATalentState::SpecializationSlot proposed;
    proposed.ClassId = player->getClass();
    proposed.SpecId = targetSpec;
    proposed.Entries = priced;
    for (auto const& [entryId, rank] : wanted)
        if (rank && GetSelectableFreeGroup(entryId))
            proposed.Entries.push_back({ entryId, rank });
    std::vector<AscensionCoATalentState::KnownEntry> const proposedKnown =
        AscensionCoATalentState::SlotKnownEntries(proposed, player->GetLevel(), CarriedSpells(player));
    for (AscensionCoATalentState::KnownEntry const& item : upload)
    {
        AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(item.EntryId);
        if (!item.Rank || entry->AECost || entry->TECost || GetSelectableFreeGroup(entry->EntryId) ||
            (player->GetLevel() == 1 && CanGrantAutomaticEntry(player, *entry, targetSpec)) ||
            std::any_of(proposedKnown.begin(), proposedKnown.end(),
                [&item](AscensionCoATalentState::KnownEntry const& known)
                {
                    return known.EntryId == item.EntryId && known.Rank;
                }))
            continue;
        auto const& dependencies = AscensionCompatData::CoAAutomaticDependencies;
        auto const dependency = std::lower_bound(dependencies.begin(), dependencies.end(), entry->EntryId,
            [](AscensionCompatData::CoAAutomaticDependency const& value, uint32 id)
            {
                return value.EntryId < id;
            });
        if (dependency != dependencies.end() && dependency->EntryId == entry->EntryId)
            for (uint32 requiredId : dependency->RequiredEntryIds)
                if (requiredId && std::none_of(proposedKnown.begin(), proposedKnown.end(),
                    [requiredId](AscensionCoATalentState::KnownEntry const& known)
                    {
                        return known.EntryId == requiredId && known.Rank;
                    }))
                {
                    refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "", item.EntryId, item.Rank,
                        Acore::StringFormat("Talent entry {} requires entry {} in the uploaded build.",
                            item.EntryId, requiredId) };
                    return false;
                }
        refusal = { "CA_UPDATE_ENTRIES_BAD_ENTRY", "CA_LEARN_BAD_ABILITY", item.EntryId, item.Rank,
                    Acore::StringFormat("Talent entry {} is not purchasable and cannot be granted automatically.", item.EntryId) };
        return false;
    }
    if (targetSpec && player->GetLevel() >= 10)
        for (AscensionCompatData::CoASpecialization const& spec : AscensionCompatData::CoASpecializations)
            if (spec.ClassId == player->getClass() && spec.SpecId == targetSpec && spec.SignatureEntryId)
            {
                auto const* identity = FindTalentEntry(spec.IdentityEntryId);
                bool const keepActiveIdentity = !requestedSpec && targetSpec == activeSpecialization &&
                    identity && KnownRank(player, *identity);
                if ((uploaded.SpecId || keepActiveIdentity) &&
                    std::none_of(proposedKnown.begin(), proposedKnown.end(),
                        [&spec](AscensionCoATalentState::KnownEntry const& known)
                        {
                            return known.EntryId == spec.IdentityEntryId && known.Rank;
                        }))
                {
                    refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "", spec.IdentityEntryId, 1,
                        Acore::StringFormat("Talent entry {} requires entry {} in the uploaded build.",
                            spec.IdentityEntryId, spec.SignatureEntryId) };
                    return false;
                }
                break;
            }
    std::vector<AscensionCoATalentState::KnownEntry> current;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->paidTalents)
      if (!entry->SpecId || entry->SpecId == activeSpecialization)
        if (uint32 const rank = KnownRank(player, *entry))
          current.push_back({ entry->EntryId, rank });
    for (AscensionCoATalentState::KnownEntry const& item : priced)
    {
        AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(item.EntryId);
        if (entry->SpecId && entry->SpecId != targetSpec)
            continue;
        for (uint32 requiredId : entry->RequiredEntryIds)
            if (requiredId && std::none_of(proposedKnown.begin(), proposedKnown.end(),
                [requiredId](AscensionCoATalentState::KnownEntry const& known)
                {
                    return known.EntryId == requiredId && known.Rank;
                }))
            {
                refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", "", item.EntryId, item.Rank,
                    Acore::StringFormat("Talent entry {} requires entry {} in the uploaded build.",
                        item.EntryId, requiredId) };
                return false;
            }
        if (char const* learnResult = TabInvestmentShortfall(priced, *entry);
            learnResult && !(!switching && item.Rank <= KnownRank(player, *entry) &&
                             TabInvestmentShortfall(current, *entry)))
        {
            refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE", learnResult, item.EntryId, item.Rank,
                Acore::StringFormat("Talent entry {} needs more points invested in its tab first.",
                    item.EntryId) };
            return false;
        }
    }

    uint32 classBudget = 0;
    uint32 specializationBudget = 0;
    if (!TalentBudget(player, classBudget, specializationBudget, refusal.Detail))
    {
      refusal.Result = "CA_UPDATE_ENTRIES_UNKNOWN";
      return false;
    }
    AscensionCoATalentState::SpentPoints const spent = AscensionCoATalentState::Spent(priced);
    if (spent.AE > classBudget || spent.TE > specializationBudget)
    {
      refusal = { "CA_UPDATE_ENTRIES_NOT_TRAVERSIBLE",
                  spent.AE > classBudget ? "CA_LEARN_MISSING_AE" : "CA_LEARN_MISSING_TE", 0, 0,
                  Acore::StringFormat(
                      "That build spends {} class and {} specialization point(s); level {} has {} and {}.",
                      spent.AE, spent.TE, uint32(player->GetLevel()), classBudget, specializationBudget) };
      return false;
    }

    std::vector<AscensionCompatData::CoATalentEntry const*> removed;
    AscensionCoATalentState::RemovalPayment payment;
    if (!requestedSpec)
    {
      AscensionCoATalentState::ResetCredits const credits = ResetCreditsOf(player);
      std::vector<AscensionCoATalentState::UnlearnPrice> prices;
      for (AscensionCoATalentState::KnownEntry const& known : KnownTalentEntries(player))
      {
        bool const kept = std::any_of(upload.begin(), upload.end(),
            [&known](AscensionCoATalentState::KnownEntry const& item)
            {
              return item.EntryId == known.EntryId && item.Rank;
            });
        if (AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(known.EntryId);
            entry && !kept && !AscensionCoATalentState::IsUnpricedRemoval(*entry))
        {
          removed.push_back(entry);
          prices.push_back(AscensionCoATalentState::UnlearnPriceAt(player->GetLevel(), credits, entry->FreeUnlearn));
        }
      }
      payment = AscensionCoATalentState::PayForRemovals(
          prices, player->GetItemCount(AscensionCoATalentState::MARK_OF_ASCENSION_ITEM), player->GetMoney());
      std::string charged;
      for (std::size_t index = 0; index < removed.size(); ++index)
        charged += Acore::StringFormat(" {}({}c/{}m)", removed[index]->EntryId, prices[index].Money,
                                       prices[index].Marks);
      std::string sent;
      for (AscensionCoATalentState::KnownEntry const& item : upload)
        sent += Acore::StringFormat(" {}:{}", item.EntryId, item.Rank);
      LOG_INFO("coa", "Talent upload from {}: sent [{} ] removes [{} ] paying {}c and {} marks{}", player->GetName(),
               sent, charged, payment.Money, payment.Marks, payment.Affordable ? "" : " (refused)");
      if (!payment.Affordable)
      {
        refusal = { "CA_UPDATE_ENTRIES_BAD_UPDATE_COSTS", "", 0, 0,
                    "You cannot pay to unlearn the talents this build removes." };
        return false;
      }
    }

    std::unordered_set<uint32> keepSpells;
    if (switching && activeSpecialization)
    {
      for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
      {
        if (entry->SpecId != 0 ||
            (!entry->AECost && !entry->TECost && !GetSelectableFreeGroup(entry->EntryId)) ||
            SharedPaidEntries().contains(entry->EntryId))
          continue;
        auto const itr = wanted.find(entry->EntryId);
        uint32 const wantedRank = itr == wanted.end() ? 0 : itr->second;
        if (!wantedRank || wantedRank != KnownRank(player, *entry))
          continue;
        uint32 const keepSpell = entry->SpellIds[wantedRank - 1];
        auto const ownerItr = cls->spellOwnerCount.find(keepSpell);
        if (!keepSpell || ownerItr == cls->spellOwnerCount.end() || ownerItr->second != 1 ||
            !player->HasSpell(keepSpell))
          continue;
        bool otherKnown = false;
        for (uint32 id : entry->SpellIds)
          if (id && id != keepSpell && player->HasSpell(id))
          {
            otherKnown = true;
            break;
          }
        if (!otherKnown)
          keepSpells.insert(keepSpell);
      }
    }

    bool const activeSpecMissing = !activeSpecialization;
    DeferredSwitchCompletion deferredCompletion;
    std::optional<RankGainSourceScope> switchRestore;
    if (switching)
      switchRestore.emplace(player, RankGainSource::OwnedRankRestore);
    std::optional<CoAActionBars::BatchScope> actionBarBatch;
    if (switching && activeSpecialization &&
        SpecializationSwitchRefusal(player, activeSpecialization, targetSpec).empty())
      actionBarBatch.emplace(player);
    ProgressionBatchScope batch(*this, player, true);
    if (std::string reason;
        switching && !SwitchSpecialization(player, targetSpec, &reason, false, !callerPlacesBar,
                                           keepSpells.empty() ? nullptr : &keepSpells, &deferredCompletion))
    {
      batch.CancelProgressionSync();
      refusal = SpecializationSwitchRefused(targetSpec, std::move(reason));
      return false;
    }

    auto finishBatch = [&](bool restoreButtons)
    {
      uint32 const granted = batch.Flush();
      if (deferredCompletion.hasFirstActivationLog)
        LOG_INFO("coa",
                 "Synchronized {} (class {}) with local specialization {}, restored {} stored rank(s) and "
                 "granted {} missing automatic spells",
                 player->GetName(), uint32(player->getClass()), targetSpec, deferredCompletion.restored, granted);
      if (deferredCompletion.hasBarSpells)
        CoAActionBars::Reconcile(player, deferredCompletion.barSpellsBefore);
      if (restoreButtons)
        RestoreBarButtons(player, targetSpec, activeSpecialization);
      else if (deferredCompletion.sendInitialActionButtons)
        player->SendInitialActionButtons();
      if (deferredCompletion.hasSwitchNotice)
        SendSwitchSummary(player, targetSpec, deferredCompletion.previousSpecialization, deferredCompletion.removed,
                          deferredCompletion.restored, granted);
    };

    std::vector<std::pair<AscensionCompatData::CoATalentEntry const*, uint32>> changes;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
    {
      if (!entry->AECost && !entry->TECost && !GetSelectableFreeGroup(entry->EntryId))
        continue;
      auto itr = wanted.find(entry->EntryId);
      uint32 const rank = itr == wanted.end() ? 0 : itr->second;
      if (rank != KnownRank(player, *entry))
        changes.emplace_back(entry, rank);
    }
    if (!switching && !activeSpecMissing && changes.empty() && removed.empty())
    {
      if (player->GetLevel() == 1 || std::none_of(cls->automaticTalents.begin(), cls->automaticTalents.end(),
          [player, activeSpecialization](AscensionCompatData::CoATalentEntry const* entry)
          {
            return MissingAutomaticTalentSpell(player, *entry, activeSpecialization) != 0;
          }))
        batch.CancelProgressionSync();
      finishBatch(false);
      return true;
    }
    if (!changes.empty() && (!switching || activeSpecMissing))
      StorePurchasedRanks(player);
    std::stable_sort(changes.begin(), changes.end(),
                     [](auto const& left, auto const& right)
                     {
                       return (left.second == 0) > (right.second == 0);
                     });
    for (auto const& [entry, rank] : changes)
      if (!SetTalentRank(player, *entry, rank, refusal.Detail, false, true))
      {
        LOG_ERROR("coa",
                  "Known-entries upload for {} failed after validation at entry {} rank {}: {}", player->GetName(),
                  entry->EntryId, rank, refusal.Detail);
        refusal.Result = "CA_UPDATE_ENTRIES_UNKNOWN";
        refusal.Entry = entry->EntryId;
        refusal.Rank = rank;
        finishBatch(switching && !callerPlacesBar);
        return false;
      }
    RemoveOrphanedAutomaticTalents(player, targetSpec);
    finishBatch(switching && !callerPlacesBar);

    if (payment.Marks)
      player->DestroyItemCount(AscensionCoATalentState::MARK_OF_ASCENSION_ITEM, payment.Marks, true);
    if (payment.Money)
      player->ModifyMoney(-int32(payment.Money));
    for (AscensionCompatData::CoATalentEntry const* entry : removed)
      RaiseResetCredit(player, entry->Talent ? AscensionCoATalentState::ResetCreditType::TalentUnlearn
                                             : AscensionCoATalentState::ResetCreditType::AbilityUnlearn);
    return true;
  }

  void QueueKnownEntriesUpload(uint32 accountId, std::vector<uint8> body)
  {
    TalentRequest request;
    request.Upload = std::move(body);
    QueueTalentRequest(accountId, std::move(request));
  }

  void QueueTalentReset(uint32 accountId)
  {
    QueueTalentRequest(accountId, { true, {} });
  }

  void ProcessTalentRequests(Player* player)
  {
    if (!ReceivesClientRequests(player))
      return;

    std::deque<TalentRequest> requests;
    {
      std::lock_guard<std::mutex> lock(_stateLock);
      auto itr = _pendingTalentRequests.find(player->GetSession()->GetAccountId());
      if (itr == _pendingTalentRequests.end())
        return;
      requests = std::move(itr->second);
      _pendingTalentRequests.erase(itr);
    }

    if (!IsAscensionCustomClass(player))
      return;
    for (TalentRequest const& request : requests)
    {
      if (!request.Reset)
      {
        HandleKnownEntriesUpload(player, request.Upload);
        continue;
      }
      WorldPacket result(SMSG_CHARACTER_ADVANCEMENT_PURGE_TALENTS_RESULT, 40);
      result << PurgeTalents(player);
      SendCharacterAdvancementKnownEntries(player);
      CoATalentTransport::Send(player, result);
    }
  }

  void HandleKnownEntriesUpload(Player* player, std::vector<uint8> const& body)
  {
    std::vector<AscensionCoATalentState::KnownEntry> upload;
    UpdateEntriesRefusal refusal;
    if (!AscensionCoATalentState::ParseKnownEntriesUpload(body.data(), body.size(), upload))
    {
      refusal.Result = "CA_UPDATE_ENTRIES_UNKNOWN";
      LOG_WARN("coa", "Malformed Ascension known-entries upload from {} payload={} bytes",
               player->GetName(), body.size());
    }
    else
    {
      bool const learnsPaidRank = std::any_of(upload.begin(), upload.end(),
          [player](AscensionCoATalentState::KnownEntry const& item)
          {
            AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(item.EntryId);
            return entry && entry->ClassId == player->getClass() && (entry->AECost || entry->TECost) &&
                item.Rank > KnownRank(player, *entry);
          });
      if (!ApplyKnownEntriesUpload(player, upload, refusal))
      {
        LOG_INFO("coa", "Refused known-entries upload of {} record(s) from {}: {} {} {}",
                 upload.size(), player->GetName(), refusal.Result, refusal.Learn, refusal.Detail);
        if (refusal.Announce)
          ChatHandler(player->GetSession()).SendSysMessage(refusal.Detail);
      }
      else
      {
        refusal.Result = "CA_UPDATE_ENTRIES_OK";
        if (learnsPaidRank)
          player->CastSpell(player, SPELL_TALENT_LEARNING_CUE, true);
      }
    }
    SendCharacterAdvancementKnownEntries(player);
    WorldPacket result(SMSG_CHARACTER_ADVANCEMENT_UPDATE_ENTRIES_RESULT, 64);
    result << refusal.Result << refusal.Learn << refusal.Entry << refusal.Rank;
    CoATalentTransport::Send(player, result);
  }

  uint32 GetActiveSpecialization(Player const *player) const {
    std::lock_guard<std::mutex> lock(_stateLock);
    auto itr = _activeSpecializations.find(player->GetGUID().GetCounter());
    return itr == _activeSpecializations.end() ? 0 : itr->second;
  }

    static uint32 ActiveSlot(Player const* player)
    {
        auto const* values = player->FindPlayerSettings("core.ascension_slot.active");
        uint32 const slot = values && !values->empty() ? (*values)[0].value : 0;
        return slot < CoASpecSlots::COUNT ? slot : 0;
    }

    static std::string SlotSetting(uint32 slot)
    {
        return "core.ascension_slot." + std::to_string(slot);
    }

  static std::string BuildSetting(Player const* player, uint32 specializationId)
  {
    uint32 const slot = ActiveSlot(player);
    return (slot ? SlotSetting(slot) + ".build." : std::string(ASCENSION_TALENT_BUILD_SETTING_PREFIX)) +
        std::to_string(specializationId);
  }

  static std::vector<uint32> LivePicks(Player const* player, uint32 specializationId)
  {
    std::vector<uint32> picks;
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return picks;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
    {
      if (entry->SpecId != specializationId ||
          (!entry->AECost && !entry->TECost && !GetSelectableFreeGroup(entry->EntryId)))
        continue;
      if (uint32 const rank = KnownRank(player, *entry))
        picks.push_back(entry->EntryId * 10 + rank);
    }
    return picks;
  }

  static void StoreBuild(Player* player, uint32 specializationId, std::vector<uint32> const& picks)
  {
    std::string const setting = BuildSetting(player, specializationId);
    std::size_t previous = 0;
    if (PlayerSettingVector const* values = player->FindPlayerSettings(setting))
      previous = values->size();

    player->UpdatePlayerSetting(setting, 0, uint32(picks.size()));
    for (std::size_t index = 0; index < picks.size(); ++index)
      player->UpdatePlayerSetting(setting, uint32(index) + 1, picks[index]);
    for (std::size_t index = picks.size() + 1; index < previous; ++index)
      player->UpdatePlayerSetting(setting, uint32(index), 0);
  }

  static std::vector<uint32> StoredBuild(Player const* player, uint32 specializationId)
  {
    std::vector<uint32> picks;
    PlayerSettingVector const* values = player->FindPlayerSettings(BuildSetting(player, specializationId));
    if (!values || values->empty())
      return picks;

    std::size_t const count = std::min<std::size_t>((*values)[0].value, values->size() - 1);
    for (std::size_t index = 1; index <= count; ++index)
      if (uint32 const pick = (*values)[index].value)
        picks.push_back(pick);
    return picks;
  }

  static std::string BarSetting(Player const* player, uint32 specializationId)
  {
    uint32 const slot = ActiveSlot(player);
    return (slot ? SlotSetting(slot) + ".bar." : "core.ascension_bar.") + std::to_string(specializationId);
  }

  static std::vector<AscensionCoATalentState::SavedActionButton> StoredBar(Player const* player, uint32 specializationId)
  {
    std::vector<AscensionCoATalentState::SavedActionButton> bar;
    PlayerSettingVector const* values = player->FindPlayerSettings(BarSetting(player, specializationId));
    if (!values || values->empty())
      return bar;

    std::size_t const count = std::min<std::size_t>((*values)[0].value, (values->size() - 1) / 2);
    for (std::size_t index = 0; index < count; ++index)
    {
      auto const button = AscensionCoATalentState::SavedActionButton::FromRecord(
          (*values)[2 * index + 1].value, (*values)[2 * index + 2].value);
      if (button.Button < MAX_ACTION_BUTTONS && button.Action)
        bar.push_back(button);
    }
    return bar;
  }

  static void StoreBar(Player* player, uint32 specializationId,
                       std::vector<AscensionCoATalentState::SavedActionButton> const& bar)
  {
    std::string const setting = BarSetting(player, specializationId);
    std::size_t previous = 0;
    if (PlayerSettingVector const* values = player->FindPlayerSettings(setting))
      previous = values->size();

    player->UpdatePlayerSetting(setting, 0, uint32(bar.size()));
    for (std::size_t index = 0; index < bar.size(); ++index)
    {
      player->UpdatePlayerSetting(setting, uint32(2 * index + 1), bar[index].StoredButton());
      player->UpdatePlayerSetting(setting, uint32(2 * index + 2), bar[index].Action);
    }
    for (std::size_t index = 2 * bar.size() + 1; index < previous; ++index)
      player->UpdatePlayerSetting(setting, uint32(index), 0);
  }

  static void RememberBarButtons(Player* player, uint32 specializationId,
                                 std::unordered_set<uint32> const& spells)
  {
    auto const previousBar = StoredBar(player, specializationId);
    std::vector<AscensionCoATalentState::SavedActionButton> bar;
    for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
    {
      ActionButton const* action = player->GetActionButton(button);
      if (!action || action->GetType() != ACTION_BUTTON_SPELL)
        continue;

      uint32 const saved = CoAActionBars::SavedSpell(player, action->GetAction());
      auto const prior = std::find_if(previousBar.begin(), previousBar.end(), [button, saved](auto const& binding)
      {
        return binding.Button == button && binding.Action == saved && binding.PreviousRank;
      });
      if (!spells.contains(action->GetAction()) && !spells.contains(saved) &&
          (prior == previousBar.end() || !spells.contains(sSpellMgr->GetFirstSpellInChain(prior->PreviousRank))))
        continue;

      if (prior != previousBar.end())
        bar.push_back(*prior);
      else
        bar.emplace_back(button, saved);
      player->removeActionButton(button);
    }
    StoreBar(player, specializationId, bar);
  }

  static uint32 ResolveSavedBarSpell(Player* player, uint32 preferredRank, uint32 previousRank)
  {
    auto resolve = [player](uint32 spell)
    {
      sScriptMgr->OnPlayerNormalizeActionButtonSpell(player, spell, true);
      return CoAActionBars::ResolveActive(player, spell);
    };

    uint32 spell = resolve(preferredRank);
    for (uint32 rank = previousRank; rank && !player->HasSpell(spell); rank = sSpellMgr->GetPrevSpellInChain(rank))
      spell = resolve(rank);
    return spell;
  }

  static void RestoreBarButtons(Player* player, uint32 specializationId, uint32 previousSpecialization)
  {
    uint32 const source = player->FindPlayerSettings(BarSetting(player, specializationId))
        ? specializationId : previousSpecialization;
    for (auto const& button : StoredBar(player, source))
    {
      uint32 const spell = ResolveSavedBarSpell(player, button.Action, button.PreviousRank);
      if (player->HasSpell(spell) && !player->GetActionButton(uint8(button.Button)))
        player->addActionButton(uint8(button.Button), spell, ACTION_BUTTON_SPELL);
    }

    player->SendInitialActionButtons();
  }

  void StoreBuilds(Player* player, uint32 specializationId)
  {
    StoreBuild(player, 0, LivePicks(player, 0));
    StoreBuild(player, specializationId, LivePicks(player, specializationId));
  }

  static std::set<uint32> StoredPurchasedRanks(Player const* player)
  {
    std::set<uint32> ranks;
    PlayerSettingVector const* values = player->FindPlayerSettings(ASCENSION_PURCHASED_RANKS_SETTING);
    if (!values || values->empty())
      return ranks;

    std::size_t const count = std::min<std::size_t>((*values)[0].value, values->size() - 1);
    for (std::size_t index = 1; index <= count; ++index)
      if (uint32 const spellId = (*values)[index].value)
        ranks.insert(spellId);
    return ranks;
  }

  static std::unordered_set<uint32> const& ClassEntrySpells(Player const* player)
  {
    static std::unordered_set<uint32> const empty;
    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    return cls ? cls->entrySpells : empty;
  }

  static uint32 RankRequiredLevel(uint32 spellId, SpellInfo const* spellInfo)
  {
    ProgressionTables const& tables = GetProgressionTables();
    auto const itr = tables.rankRequiredLevelBySpell.find(spellId);
    return itr != tables.rankRequiredLevelBySpell.end() ? uint32(itr->second) : spellInfo->BaseLevel;
  }

  static void StorePurchasedRanks(Player* player)
  {
    std::set<uint32> ranks = StoredPurchasedRanks(player);
    std::size_t const stored = ranks.size();
    std::unordered_set<uint32> const& entrySpells = ClassEntrySpells(player);
    for (uint32 entrySpell : entrySpells)
    {
      if (!player->HasSpell(entrySpell))
        continue;

      for (uint32 spellId = sSpellMgr->GetNextSpellInChain(entrySpell); spellId;
           spellId = sSpellMgr->GetNextSpellInChain(spellId))
        if (!entrySpells.contains(spellId) && player->HasSpell(spellId))
          ranks.insert(spellId);
    }
    if (ranks.size() == stored)
      return;

    player->UpdatePlayerSetting(ASCENSION_PURCHASED_RANKS_SETTING, 0, uint32(ranks.size()));
    uint32 index = 0;
    for (uint32 spellId : ranks)
      player->UpdatePlayerSetting(ASCENSION_PURCHASED_RANKS_SETTING, ++index, spellId);
  }

  static uint32 RestorePurchasedRanks(Player* player)
  {
    std::set<uint32> const stored = StoredPurchasedRanks(player);
    std::vector<uint32> ranks(stored.begin(), stored.end());
    std::stable_sort(ranks.begin(), ranks.end(), [](uint32 left, uint32 right)
    {
      return sSpellMgr->GetSpellRank(left) < sSpellMgr->GetSpellRank(right);
    });

    uint32 restored = 0;
    for (uint32 spellId : ranks)
    {
      SpellInfo const* spellInfo = sSpellMgr->GetSpellInfo(spellId);
      uint32 const previous = sSpellMgr->GetPrevSpellInChain(spellId);
      if (!spellInfo || !previous || player->HasSpell(spellId) || !player->HasSpell(previous) ||
          RankRequiredLevel(spellId, spellInfo) > player->GetLevel())
        continue;

      player->learnSpell(spellId, false);
      ++restored;
    }
    return restored;
  }

  uint32 RestoreBuilds(Player* player, uint32 specializationId)
  {
    std::vector<std::pair<AscensionCompatData::CoATalentEntry const*, uint32>> picks;
    for (uint32 const tree : { uint32(0), specializationId })
      for (uint32 const pick : StoredBuild(player, tree))
      {
        AscensionCompatData::CoATalentEntry const* entry = FindTalentEntry(pick / 10);
        uint32 const rank = pick % 10;
        if (!entry || entry->ClassId != player->getClass() || entry->SpecId != tree || !rank ||
            rank > entry->SpellCount)
          continue;
        if (KnownRank(player, *entry) >= rank)
          continue;
        picks.emplace_back(entry, rank);
      }
    std::stable_sort(picks.begin(), picks.end(), [](auto const& left, auto const& right)
    {
      auto threshold = [](AscensionCompatData::CoATalentEntry const* entry)
      {
        return entry->SpecId == 0 ? entry->TabAEInvestment : entry->TabTEInvestment;
      };
      return threshold(left.first) < threshold(right.first);
    });

    bool const nested = IsBatchActiveFor(player);
    ProgressionBatchScope batch(*this, player, true);
    if (!picks.empty() && !nested)
      StorePurchasedRanks(player);
    uint32 restored = 0;
    for (auto const& [entry, rank] : picks)
    {
      std::string error;
      if (SetTalentRank(player, *entry, rank, error, true, true))
        ++restored;
      else
        LOG_INFO("coa", "Stored talent entry {} rank {} not restored for {}: {}",
                 entry->EntryId, rank, player->GetName(), error);
    }
    batch.Flush();
    return restored;
  }

  static void SendSwitchSummary(Player* player, uint32 specializationId, uint32 previousSpecialization,
                                uint32 removed, uint32 restored, uint32 granted)
  {
    ChatHandler(player->GetSession())
        .PSendSysMessage(
            "Activated specialization {}. Stored the build of specialization {}, removed {} old talent "
            "spell(s), restored {} stored rank(s) and granted {} automatic ability/passive spell(s).",
            specializationId, previousSpecialization, removed, restored, granted);
    LOG_INFO("coa",
             "Switched {} (class {}) to local specialization {}: removed {} CoA spells, restored {} "
             "stored ranks and granted {} automatic spells",
             player->GetName(), uint32(player->getClass()), specializationId, removed, restored, granted);
  }

  bool SwitchSpecialization(Player* player, uint32 specializationId, std::string* refusal = nullptr,
                            bool restoreStoredBuild = true, bool rememberBar = true,
                            std::unordered_set<uint32> const* keepSpells = nullptr,
                            DeferredSwitchCompletion* deferredCompletion = nullptr)
  {
    if (!IsAscensionCustomClass(player) || (!specializationId && restoreStoredBuild))
      return false;

    ClassProgressionIndex const* cls = ClassIndex(player->getClass());
    if (!cls)
      return false;

    bool validSpecialization = std::any_of(
        cls->allTalents.begin(), cls->allTalents.end(),
        [specializationId](AscensionCompatData::CoATalentEntry const* entry)
        {
          return entry->SpecId == specializationId;
        });
    if (!validSpecialization && (specializationId || restoreStoredBuild))
      return false;

    uint32 const previousSpecialization = GetActiveSpecialization(player);
    if (previousSpecialization != specializationId)
      if (std::string reason = SpecializationSwitchRefusal(player, previousSpecialization, specializationId);
          !reason.empty())
      {
        if (refusal)
          *refusal = std::move(reason);
        return false;
      }

    bool const nestedBatch = IsBatchActiveFor(player);
    RankGainSourceScope specializationRestore(player, RankGainSource::OwnedRankRestore);
    if (!previousSpecialization || previousSpecialization == specializationId)
    {
      if (!previousSpecialization && restoreStoredBuild)
        StorePurchasedRanks(player);
      {
        std::lock_guard<std::mutex> lock(_stateLock);
        _activeSpecializations[player->GetGUID().GetCounter()] = specializationId;
      }
      player->UpdatePlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0, specializationId);

      ProgressionBatchScope batch(*this, player, true);
      uint32 const restored = previousSpecialization || !restoreStoredBuild
          ? 0
          : RestoreBuilds(player, specializationId);
      if (nestedBatch && deferredCompletion)
      {
        deferredCompletion->hasFirstActivationLog = true;
        deferredCompletion->restored = restored;
        return true;
      }

      uint32 const granted = batch.Flush();
      LOG_INFO("coa",
               "Synchronized {} (class {}) with local specialization {}, restored {} stored rank(s) and "
               "granted {} missing automatic spells",
               player->GetName(), uint32(player->getClass()), specializationId, restored, granted);
      return true;
    }

    if (restoreStoredBuild)
      StoreBuilds(player, previousSpecialization);
    StorePurchasedRanks(player);

    if (Pet* pet = player->GetPet())
      player->RemovePet(pet, PET_SAVE_NOT_IN_SLOT);
    player->UnsummonAllTotems();
    player->RemoveAllControlled();

    CoAActionBars::BatchScope actionBarBatch(player);

    std::unordered_set<uint32> visitedSpellIds;
    uint32 removed = 0;
    std::set<uint32> barSpellsBefore;
    {
      std::unordered_set<uint32> talentSpells;
      for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
        for (uint32 spellId : entry->SpellIds)
          if (spellId && player->HasSpell(spellId))
            talentSpells.insert(spellId);
      if (rememberBar)
        RememberBarButtons(player, previousSpecialization, talentSpells);
      barSpellsBefore = CoAActionBars::Capture(player);
    }

    ProgressionBatchScope batch(*this, player, true);
    for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
    {
      for (uint32 spellId : entry->SpellIds)
      {
        if (!spellId || (keepSpells && keepSpells->contains(spellId)) ||
            !visitedSpellIds.insert(spellId).second ||
            !player->HasSpell(spellId))
          continue;

        player->removeSpell(spellId, SPEC_MASK_ALL, false);
        ++removed;
      }
    }

    if (player->getClass() == CLASS_SON_OF_ARUGAL && previousSpecialization == BLOODMAGE_FLESHWEAVER_SPEC)
      player->RemoveAurasDueToSpell(AscensionBloodmage::PooledVitality);

    {
      std::lock_guard<std::mutex> lock(_stateLock);
      _activeSpecializations[player->GetGUID().GetCounter()] = specializationId;
    }
    player->UpdatePlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0, specializationId);

    uint32 const restored = restoreStoredBuild ? RestoreBuilds(player, specializationId) : 0;
    if (nestedBatch && deferredCompletion)
    {
      deferredCompletion->hasBarSpells = true;
      deferredCompletion->barSpellsBefore = std::move(barSpellsBefore);
      deferredCompletion->hasSwitchNotice = true;
      deferredCompletion->previousSpecialization = previousSpecialization;
      deferredCompletion->removed = removed;
      deferredCompletion->restored = restored;
      deferredCompletion->sendInitialActionButtons = !restoreStoredBuild && !rememberBar;
      return true;
    }

    uint32 const granted = batch.Flush();
    CoAActionBars::Reconcile(player, barSpellsBefore);
    if (restoreStoredBuild)
      RestoreBarButtons(player, specializationId, previousSpecialization);
    else if (!rememberBar)
      player->SendInitialActionButtons();
    SendSwitchSummary(player, specializationId, previousSpecialization, removed, restored, granted);
    return true;
  }

    static bool ReadSlot(Player const* player, PlayerSettingVector const& stored,
        AscensionCoATalentState::SpecializationSlot& slot)
    {
        std::vector<uint32> values;
        for (auto const& setting : stored)
            values.push_back(setting.value);
        return AscensionCoATalentState::ParseSpecializationSlot(values, slot) && slot.ClassId == player->getClass();
    }

    static AscensionCoATalentState::SpecializationSlot LiveSlot(Player* player, uint32 specializationId)
    {
        AscensionCoATalentState::SpecializationSlot slot;
        slot.ClassId = player->getClass();
        slot.SpecId = specializationId;
        for (uint32 tree : { uint32(0), specializationId })
        {
            for (uint32 pick : LivePicks(player, tree))
                slot.Entries.push_back({ pick / 10, pick % 10 });
            if (!specializationId)
                break;
        }
        for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
        {
            if (ActionButton const* action = player->GetActionButton(button))
                slot.Actions.emplace_back(button, action->GetType() == ACTION_BUTTON_SPELL ?
                    CoAActionBars::SavedSpell(player, action->GetAction()) | (uint32(ACTION_BUTTON_SPELL) << 24) :
                    action->packedData);
        }
        AscensionCoATalentState::SpecializationSlot stored;
        if (auto const* settings = player->FindPlayerSettings(SlotSetting(ActiveSlot(player)));
            settings && ReadSlot(player, *settings, stored))
            for (auto& button : slot.Actions)
                for (auto const& prior : stored.Actions)
                    if (prior.Button == button.Button && prior.Action == button.Action)
                    {
                        button.PreviousRank = prior.PreviousRank;
                        break;
                    }
        return slot;
    }

    static void StoreSlot(Player* player, uint32 index, AscensionCoATalentState::SpecializationSlot const& slot)
    {
        std::string const setting = SlotSetting(index);
        auto const record = AscensionCoATalentState::SpecializationSlotRecord(slot);
        auto const* previous = player->FindPlayerSettings(setting);
        std::size_t const size = previous ? previous->size() : 0;
        for (std::size_t offset = 0; offset < std::max(size, record.size()); ++offset)
            player->UpdatePlayerSetting(setting, uint32(offset), offset < record.size() ? record[offset] : 0);
    }

    void SaveSlot(Player* player)
    {
        if (IsAscensionCustomClass(player))
            StoreSlot(player, ActiveSlot(player), LiveSlot(player, GetActiveSpecialization(player)));
    }

    static constexpr bool GainedRankRewritesStoredSlotBars = true;

    static bool RankGainMovesActionButtons(RankGainSource source)
    {
        switch (source)
        {
            case RankGainSource::AutomaticProgression:
            case RankGainSource::BookPurchase:
                return true;
            case RankGainSource::OwnedRankRestore:
            case RankGainSource::DirectLearn:
                return false;
        }
        return false;
    }

    static bool HoldsActionButtons(Player const* player)
    {
        return IsAscensionCustomClass(player);
    }

    static bool IsOwnedRank(Player const* player, uint32 rank)
    {
        return StoredPurchasedRanks(player).contains(rank);
    }

    static RankGainSource SourceOfLearnedRank(Player const* player, uint32 rank)
    {
        std::optional<RankGainSource> const scoped = RankGainSourceScope::Current(player);
        if (!scoped)
            return RankGainSource::DirectLearn;
        if (RankGainSourceScope::RestoresOwnedRanks(player) && IsOwnedRank(player, rank))
            return RankGainSource::OwnedRankRestore;
        return *scoped;
    }

    static bool IsButtonOnRank(uint32 type, uint32 action, uint32 rank)
    {
        return type == ACTION_BUTTON_SPELL && action == rank;
    }

    static bool IsProgressionRank(uint32 spellId)
    {
        return GetProgressionTables().rankRequiredLevelBySpell.contains(spellId);
    }

    static uint32 HighestKnownLowerRank(Player const* player, uint32 rank)
    {
        for (uint32 lower = sSpellMgr->GetPrevSpellInChain(rank); lower; lower = sSpellMgr->GetPrevSpellInChain(lower))
            if (player->HasSpell(lower))
                return lower;
        return 0;
    }

    static bool KnowsHigherRank(Player const* player, uint32 rank)
    {
        for (uint32 higher = sSpellMgr->GetNextSpellInChain(rank); higher;
             higher = sSpellMgr->GetNextSpellInChain(higher))
            if (player->HasSpell(higher))
                return true;
        return false;
    }

    static bool MoveSlotButtons(AscensionCoATalentState::SpecializationSlot& slot, uint32 previousRank,
        uint32 gainedRank)
    {
        bool moved = false;
        for (auto& button : slot.Actions)
            if (IsButtonOnRank(ACTION_BUTTON_TYPE(button.Action), ACTION_BUTTON_ACTION(button.Action), previousRank))
            {
                button.Action = gainedRank;
                button.PreviousRank = previousRank;
                moved = true;
            }
        return moved;
    }

    static void MoveStoredSlotRecordButtons(Player* player, uint32 slotIndex, uint32 previousRank, uint32 gainedRank)
    {
        auto const* stored = player->FindPlayerSettings(SlotSetting(slotIndex));
        if (!stored || stored->empty() || !(*stored)[0].value)
            return;

        AscensionCoATalentState::SpecializationSlot slot;
        if (!ReadSlot(player, *stored, slot))
            return;

        if (MoveSlotButtons(slot, previousRank, gainedRank))
            StoreSlot(player, slotIndex, slot);
    }

    static void MoveStoredSpecializationBarButtons(Player* player, std::string const& setting, uint32 previousRank,
        uint32 gainedRank)
    {
        PlayerSettingVector const* values = player->FindPlayerSettings(setting);
        if (!values || values->empty())
            return;

        std::size_t const count = std::min<std::size_t>((*values)[0].value, (values->size() - 1) / 2);
        for (std::size_t index = 0; index < count; ++index)
        {
            uint32 const buttonIndex = uint32(2 * index + 1);
            auto button = AscensionCoATalentState::SavedActionButton::FromRecord(
                (*values)[buttonIndex].value, (*values)[buttonIndex + 1].value);
            if (button.Action != previousRank)
                continue;

            button.PreviousRank = previousRank;
            player->UpdatePlayerSetting(setting, buttonIndex, button.StoredButton());
            player->UpdatePlayerSetting(setting, buttonIndex + 1, gainedRank);
        }
    }

    static void MoveStoredBarButtons(Player* player, uint32 previousRank, uint32 gainedRank)
    {
        std::unordered_set<uint32> trees = { 0 };
        for (auto const& entry : AscensionCompatData::CoATalentEntries)
            if (entry.ClassId == player->getClass())
                trees.insert(entry.SpecId);
        uint32 const activeSlot = ActiveSlot(player);
        for (uint32 slot = 0; slot < CoASpecSlots::COUNT; ++slot)
        {
            if (slot != activeSlot)
                MoveStoredSlotRecordButtons(player, slot, previousRank, gainedRank);
            std::string const prefix = slot ? SlotSetting(slot) + ".bar." : "core.ascension_bar.";
            for (uint32 tree : trees)
                MoveStoredSpecializationBarButtons(player, prefix + std::to_string(tree), previousRank, gainedRank);
        }
    }

    static bool MoveActionButtonsToGainedRank(Player* player, uint32 gainedRank)
    {
        if (!IsProgressionRank(gainedRank) || !player->HasActiveSpell(gainedRank) ||
            KnowsHigherRank(player, gainedRank))
            return false;

        uint32 const previousRank = HighestKnownLowerRank(player, gainedRank);
        if (!previousRank || !player->HasActiveSpell(previousRank))
            return false;

        if (RankReplacements* replacements = RankGainSourceScope::Replacements(player))
            replacements->emplace_back(previousRank, gainedRank);

        bool liveBarChanged = false;
        for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
        {
            ActionButton const* action = player->GetActionButton(button);
            if (action && IsButtonOnRank(action->GetType(), action->GetAction(), previousRank))
                liveBarChanged = player->addActionButton(button, gainedRank, ACTION_BUTTON_SPELL) != nullptr ||
                    liveBarChanged;
        }

        if constexpr (GainedRankRewritesStoredSlotBars)
            MoveStoredBarButtons(player, previousRank, gainedRank);

        return liveBarChanged;
    }

    void ApplyRankGain(Player* player, uint32 gainedRank, RankGainSource source)
    {
        if (!HoldsActionButtons(player) || !RankGainMovesActionButtons(source) ||
            !MoveActionButtonsToGainedRank(player, gainedRank))
            return;

        if (ActiveBatch* batch = ActiveBatchFor(player))
            batch->actionButtonsDirty = true;
        else if (player->IsInWorld())
            player->SendActionButtons(1);
    }

    void OnRankLearned(Player* player, uint32 gainedRank)
    {
        if (!HoldsActionButtons(player) || !IsProgressionRank(gainedRank))
            return;

        RankGainSource const source = SourceOfLearnedRank(player, gainedRank);
        if (source != RankGainSource::DirectLearn)
        {
            ApplyRankGain(player, gainedRank, source);
            return;
        }

        {
            std::lock_guard<std::mutex> lock(_stateLock);
            _unclaimedRankGains[player->GetGUID().GetCounter()].insert(gainedRank);
        }
        player->m_Events.AddEventAtOffset([guid = player->GetGUID(), gainedRank]()
        {
            Player* current = ObjectAccessor::FindConnectedPlayer(guid);
            if (!current)
                return;

            AscensionClassService& service = Instance();
            if (service.TakeUnclaimedRankGain(current, gainedRank))
                service.ApplyRankGain(current, gainedRank, RankGainSource::DirectLearn);
        }, 1ms);
    }

    void OnRankPurchased(Player* player, uint32 purchasedRank)
    {
        if (TakeUnclaimedRankGain(player, purchasedRank))
            ApplyRankGain(player, purchasedRank, RankGainSource::BookPurchase);
    }

    bool TakeUnclaimedRankGain(Player const* player, uint32 rank)
    {
        std::lock_guard<std::mutex> lock(_stateLock);
        auto const itr = _unclaimedRankGains.find(player->GetGUID().GetCounter());
        if (itr == _unclaimedRankGains.end() || !itr->second.erase(rank))
            return false;
        if (itr->second.empty())
            _unclaimedRankGains.erase(itr);
        return true;
    }

    void ClearSlots(Player* player)
    {
        {
            std::lock_guard<std::mutex> lock(_stateLock);
            _activeSpecializations[player->GetGUID().GetCounter()] = 0;
        }
        player->UpdatePlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0, 0);
        player->UpdatePlayerSetting("core.ascension_slot.active", 0, 0);
        std::unordered_set<uint32> trees = { 0 };
        for (auto const& entry : AscensionCompatData::CoATalentEntries)
            trees.insert(entry.SpecId);
        for (uint32 slot = 0; slot < CoASpecSlots::COUNT; ++slot)
        {
            player->UpdatePlayerSetting(SlotSetting(slot), 0, 0);
            for (uint32 tree : trees)
            {
                std::string const prefix = slot ? SlotSetting(slot) : "core.ascension";
                for (std::string const& setting : { prefix + (slot ? ".build." : "_build.") + std::to_string(tree),
                                                  prefix + (slot ? ".bar." : "_bar.") + std::to_string(tree) })
                    if (player->FindPlayerSettings(setting))
                        player->UpdatePlayerSetting(setting, 0, 0);
            }
        }
    }

    void SendActiveSlot(Player* player)
    {
        {
            std::lock_guard<std::mutex> lock(_stateLock);
            if (!_advancementSent.count(player->GetGUID().GetCounter()))
                return;
        }
        WorldPacket packet(SMSG_CHARACTER_ADVANCEMENT_ACTIVE_SPEC, sizeof(uint32) * 2);
        packet << ActiveSlot(player) << uint32(CoASpecSlots::COUNT);
        CoATalentTransport::Send(player, packet);
    }

    bool SwitchSlot(Player* player, uint32 index, std::string& error)
    {
        if (!IsAscensionCustomClass(player) ||
            index >= CoASpecSlots::COUNT ||
            !player->HasSpell(CoASpecSlots::SWAP_SPELLS[index]))
        {
            error = "That specialization slot is not unlocked.";
            return false;
        }
        if (index == ActiveSlot(player))
            return true;
        for (AscensionSpecializationSwitchGuard const& guard : SpecializationSlotSwitchGuards())
            if (std::string refusal = guard(player, ActiveSlot(player), index); !refusal.empty())
            {
                error = refusal;
                return false;
            }

        AscensionCoATalentState::SpecializationSlot target;
        if (auto const* stored = player->FindPlayerSettings(SlotSetting(index));
            stored && !stored->empty() && (*stored)[0].value)
        {
            if (!ReadSlot(player, *stored, target))
            {
                error = "The saved specialization slot is invalid for this character.";
                return false;
            }
        }

        uint32 const previousIndex = ActiveSlot(player);
        auto previous = LiveSlot(player, GetActiveSpecialization(player));
        {
            CoAActionBars::BatchScope actionBarBatch(player);
            RankReplacements replacements;
            RankGainSourceScope slotRestore(player, RankGainSource::OwnedRankRestore, &replacements);
            UpdateEntriesRefusal refusal;
            if (!ApplyKnownEntriesUpload(player, target.Entries, refusal, target.SpecId))
            {
                error = refusal.Detail;
                return false;
            }

            for (auto const& [previousRank, gainedRank] : replacements)
            {
                MoveSlotButtons(previous, previousRank, gainedRank);
                MoveSlotButtons(target, previousRank, gainedRank);
            }
            StoreSlot(player, previousIndex, previous);
                    for (uint8 button = 0; button < MAX_ACTION_BUTTONS; ++button)
                player->removeActionButton(button);
            for (auto const& button : target.Actions)
            {
                uint8 const type = uint8(ACTION_BUTTON_TYPE(button.Action));
                uint32 action = ACTION_BUTTON_ACTION(button.Action);
                if (type == ACTION_BUTTON_SPELL)
                    action = ResolveSavedBarSpell(player, action, button.PreviousRank);
                player->addActionButton(uint8(button.Button), action, type);
            }
            SynchronizeTalentReplacements(player);
            player->UpdatePlayerSetting("core.ascension_slot.active", 0, index);
            player->SaveToDB(false, false);
        }
        SendCharacterAdvancementState(player);
        return true;
    }

    // Keeps the balance spells on through deaths, zone changes and specialization changes.
    void UpdateClassTuning(Player* player, uint32 diff)
    {
        if (!IsAscensionCustomClass(player))
            return;

        {
            std::lock_guard<std::mutex> lock(_stateLock);
            uint32& remaining = _tuningUpdates[player->GetGUID()];
            if (diff < remaining)
            {
                remaining -= diff;
                return;
            }

            remaining = 1000;
        }
        AscensionClassTuning::Synchronize(player, GetActiveSpecialization(player),
            CoAClassesConfig::ClassBalance(), false);
    }

  void OnPlayerLogout(Player *player) {
    std::lock_guard<std::mutex> lock(_stateLock);
    _tuningUpdates.erase(player->GetGUID());
    _activeSpecializations.erase(player->GetGUID().GetCounter());
    _proficiencySynchronizations.erase(player->GetGUID().GetCounter());
    _advancementPending.erase(player->GetGUID().GetCounter());
    _advancementSent.erase(player->GetGUID().GetCounter());
    _unclaimedRankGains.erase(player->GetGUID().GetCounter());
    if (ReceivesClientRequests(player))
      _pendingTalentRequests.erase(player->GetSession()->GetAccountId());
  }

    static uint32 GetSelectableFreeGroup(uint32 entryId)
    {
        auto const& groups = GetProgressionTables().selectableFreeGroupByEntry;
        auto const itr = groups.find(entryId);
        return itr != groups.end() ? itr->second : 0;
    }

    static bool CanGrantAutomaticEntry(Player const* player,
        AscensionCompatData::CoATalentEntry const& entry, uint32 specializationId)
    {
        return AscensionCoATalentState::CanGrantAutomatic(entry, player->getClass(), player->GetLevel(),
            specializationId, SpellbookOf(player));
    }

    static AscensionCoATalentState::HasSpell CarriedSpells(Player const* player)
    {
        std::unordered_set<uint32> carried;
        ClassProgressionIndex const* cls = ClassIndex(player->getClass());
        if (!cls)
          return [carried = std::move(carried)](uint32 spellId) { return carried.contains(spellId); };
        auto const& dependencies = AscensionCompatData::CoAAutomaticDependencies;
        for (AscensionCompatData::CoATalentEntry const* entry : cls->automaticTalents)
        {
            if (entry->SpecId)
                continue;
            auto const dependency = std::lower_bound(dependencies.begin(), dependencies.end(), entry->EntryId,
                [](AscensionCompatData::CoAAutomaticDependency const& value, uint32 id) { return value.EntryId < id; });
            if (dependency != dependencies.end() && dependency->EntryId == entry->EntryId)
                continue;
            for (uint32 spellId : entry->SpellIds)
                if (spellId && player->HasSpell(spellId))
                    carried.insert(spellId);
        }
        return [carried = std::move(carried)](uint32 spellId) { return carried.contains(spellId); };
    }

    static std::vector<AscensionCoATalentState::KnownEntry> SlotEntries(Player const* player, uint32 index)
    {
        if (index == ActiveSlot(player))
            return KnownTalentEntries(player);
        auto const* stored = player->FindPlayerSettings(SlotSetting(index));
        if (!stored || stored->empty() || !(*stored)[0].value)
            return {};
        std::vector<uint32> values;
        for (auto const& setting : *stored)
            values.push_back(setting.value);
        AscensionCoATalentState::SpecializationSlot slot;
        if (!AscensionCoATalentState::ParseSpecializationSlot(values, slot) || slot.ClassId != player->getClass())
            return {};
        return AscensionCoATalentState::SlotKnownEntries(slot, player->GetLevel(), CarriedSpells(player));
    }

    static void ReconcileRunemasterFists(Player* player, uint32 specializationId)
    {
        if (!player || player->getClass() != CLASS_SPIRIT_MAGE || !specializationId)
            return;

        auto const& entries = AscensionCompatData::CoATalentEntries;
        auto findEntry = [&entries](uint32 entryId)
        {
            return std::lower_bound(entries.begin(), entries.end(), entryId,
                [](AscensionCompatData::CoATalentEntry const& entry, uint32 id)
                {
                    return entry.EntryId < id;
                });
        };
        auto const fists = findEntry(4062);
        auto const zenith = findEntry(29521);
        if (fists == entries.end() || fists->EntryId != 4062 ||
            fists->ClassId != CLASS_SPIRIT_MAGE || fists->SpecId != 61 ||
            fists->SpellCount != 1 || fists->AECost || fists->TECost || fists->RequiredLevel != 10 ||
            fists->SpellIds != std::array<uint32, 3>{92153, 0, 0} ||
            zenith == entries.end() || zenith->EntryId != 29521 ||
            zenith->ClassId != CLASS_SPIRIT_MAGE || zenith->SpecId ||
            zenith->SpellCount != 1 || zenith->AECost != 1 || zenith->TECost || zenith->RequiredLevel ||
            zenith->SpellIds != std::array<uint32, 3>{712325, 0, 0})
            return;

        auto const& dependencies = AscensionCompatData::CoAAutomaticDependencies;
        auto const dependency = std::lower_bound(dependencies.begin(), dependencies.end(), uint32(4062),
            [](AscensionCompatData::CoAAutomaticDependency const& entry, uint32 id)
            {
                return entry.EntryId < id;
            });
        if (dependency == dependencies.end() || dependency->EntryId != 4062 ||
            dependency->RequiredEntryIds != std::array<uint32, 2>{29521, 0})
            return;

        if (!CanGrantAutomaticEntry(player, *fists, specializationId) && player->HasSpell(92153))
            player->removeSpell(92153, player->GetActiveSpecMask(), false);
    }

private:
    static ActiveBatch*& ActiveBatchSlot()
    {
        static thread_local ActiveBatch* slot = nullptr;
        return slot;
    }

    static ProgressionTables BuildProgressionTables()
    {
        if (AscensionCompatData::CoATalentEntries.empty())
            LOG_ERROR("coa", "The CoA class tables are built without talent data: talents will not work until a restart");
        ProgressionTables tables;
        for (AscensionCompatData::CoASelectableFreeEntry const& entry :
             AscensionCompatData::CoASelectableFreeEntries)
            tables.selectableFreeGroupByEntry.try_emplace(entry.EntryId, entry.GroupId);

        std::map<std::pair<uint8, uint32>, uint32> paidOwners;
        for (AscensionCompatData::CoATalentEntry const& entry : AscensionCompatData::CoATalentEntries)
        {
            if (entry.ClassId < MAX_CLASSES)
            {
                ClassProgressionIndex& cls = tables.byClass[entry.ClassId];
                cls.allTalents.push_back(&entry);
                bool const hasFreeGroup = tables.selectableFreeGroupByEntry.contains(entry.EntryId);
                if (entry.AECost || entry.TECost)
                    cls.paidTalents.push_back(&entry);
                else if (!hasFreeGroup)
                    cls.automaticTalents.push_back(&entry);
                else
                    cls.selectableFreeTalents.push_back(&entry);

                decltype(entry.SpellIds) seen{};
                for (std::size_t idx = 0; idx < entry.SpellIds.size(); ++idx)
                {
                    uint32 const spellId = entry.SpellIds[idx];
                    if (!spellId)
                        continue;
                    cls.entrySpells.insert(spellId);
                    bool duplicateInEntry = false;
                    for (std::size_t prev = 0; prev < idx; ++prev)
                        if (seen[prev] == spellId)
                        {
                            duplicateInEntry = true;
                            break;
                        }
                    seen[idx] = spellId;
                    if (!duplicateInEntry)
                        ++cls.spellOwnerCount[spellId];
                }
            }
            if (!entry.AECost && !entry.TECost)
                continue;
            for (uint32 spellId : entry.SpellIds)
            {
                if (!spellId)
                    continue;
                auto const [itr, inserted] = paidOwners.try_emplace({ entry.ClassId, spellId }, entry.EntryId);
                if (!inserted && itr->second != entry.EntryId)
                {
                    tables.sharedPaidEntries.insert(itr->second);
                    tables.sharedPaidEntries.insert(entry.EntryId);
                }
            }
        }

        for (AscensionCompatData::ClassSpell const& entry : AscensionCompatData::ClassSpells)
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].classSpells.push_back(&entry);
        for (AscensionCompatData::ClassSpell const& entry : AscensionCompatData::LegacyGeneratedClassSpells)
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].legacyClassSpells.push_back(&entry);
        for (AscensionLiveBaseline::Spell const& entry : AscensionLiveBaseline::Spells)
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].baselineSpells.push_back(&entry);
        for (AscensionLiveBaseline::Proficiency const& entry : AscensionLiveBaseline::Proficiencies)
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].baselineProficiencies.insert(entry.SpellId);
        for (AscensionCompatData::ClassSpell const& entry : AscensionCompatData::UnresolvedTrainerSpells)
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].unresolvedTrainerSpells.insert(entry.SpellId);
        for (AscensionProgression::Rank const& rank : AscensionProgression::Ranks)
        {
            if (rank.ClassId < MAX_CLASSES)
                tables.byClass[rank.ClassId].progressionRanks.push_back(&rank);
            tables.rankRequiredLevelBySpell.try_emplace(rank.SpellId, rank.RequiredLevel);
        }
        for (AscensionCompatData::TaughtAbility const& entry : AscensionCompatData::TaughtAbilities)
        {
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].taughtAbilities.push_back(&entry);
            tables.taughtParentSpells.insert(entry.ParentSpellId);
        }
        for (AscensionCompatData::TalentReplacement const& entry : AscensionCompatData::TalentReplacements)
        {
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].talentReplacements.push_back(&entry);
            tables.replacementParentSpells.insert(entry.ParentSpellId);
            tables.replacementOriginalRoots.insert(entry.OriginalSpellId);
        }
        for (AscensionCompatData::ProficiencyDefinition const& definition :
             AscensionCompatData::ProficiencyDefinitions)
            tables.proficiencySpells.insert(definition.SpellId);
        for (AscensionCompatData::TalentProficiency const& entry : AscensionCompatData::TalentProficiencies)
        {
            if (entry.ClassId < MAX_CLASSES)
                tables.byClass[entry.ClassId].talentProficienciesByProficiency[entry.ProficiencySpellId]
                    .push_back(entry.TalentSpellId);
            tables.talentProficiencySpells.insert(entry.TalentSpellId);
        }
        return tables;
    }

    static uint32 MissingAutomaticTalentSpell(Player const* player,
        AscensionCompatData::CoATalentEntry const& entry, uint32 specializationId)
    {
        if (!CanGrantAutomaticEntry(player, entry, specializationId))
            return 0;

        uint32 const spellId = entry.SpellIds[entry.SpellCount - 1];
        return spellId && !player->HasSpell(spellId) && CanLearn(spellId) ? spellId : 0;
    }

    static uint32 SynchronizeAutomaticTalents(Player* player, uint32 specializationId)
    {
        if (player->GetLevel() == 1)
            return 0;
        ClassProgressionIndex const* cls = ClassIndex(player->getClass());
        if (!cls)
            return 0;
        uint32 learned = 0;
        bool changed = true;
        for (std::size_t pass = 0; changed && pass < cls->automaticTalents.size(); ++pass)
        {
            changed = false;
            for (AscensionCompatData::CoATalentEntry const* entry : cls->automaticTalents)
            {
                uint32 const spellId = MissingAutomaticTalentSpell(player, *entry, specializationId);
                if (!spellId)
                    continue;

                player->learnSpell(spellId, false);
                ++learned;
                changed = true;
            }
        }
        return learned;
    }

    static void RemoveOrphanedAutomaticTalents(Player* player, uint32 specializationId)
    {
        ClassProgressionIndex const* cls = ClassIndex(player->getClass());
        if (!cls)
            return;

        auto const& dependencies = AscensionCompatData::CoAAutomaticDependencies;
        bool changed = true;
        for (std::size_t pass = 0; changed && pass < cls->automaticTalents.size(); ++pass)
        {
            changed = false;
            for (AscensionCompatData::CoATalentEntry const* entry : cls->automaticTalents)
            {
                auto const dependency = std::lower_bound(dependencies.begin(), dependencies.end(), entry->EntryId,
                    [](AscensionCompatData::CoAAutomaticDependency const& value, uint32 id)
                    {
                        return value.EntryId < id;
                    });
                if (dependency == dependencies.end() || dependency->EntryId != entry->EntryId)
                    continue;
                if (CanGrantAutomaticEntry(player, *entry, specializationId))
                    continue;

                for (uint32 spellId : entry->SpellIds)
                    if (spellId && player->HasSpell(spellId))
                    {
                        player->removeSpell(spellId, SPEC_MASK_ALL, false);
                        changed = true;
                    }
            }
        }
    }

  mutable std::mutex _stateLock;
  std::unordered_map<ObjectGuid, uint32> _tuningUpdates;
  std::unordered_map<uint32, uint32> _activeSpecializations;
  std::unordered_set<uint32> _proficiencySynchronizations;
  std::unordered_set<uint32> _advancementPending;
  std::unordered_set<uint32> _advancementSent;
  std::unordered_map<uint32, std::unordered_set<uint32>> _unclaimedRankGains;
  struct TalentRequest
  {
    bool Reset = false;
    std::vector<uint8> Upload;
  };

  void QueueTalentRequest(uint32 accountId, TalentRequest request)
  {
    std::lock_guard<std::mutex> lock(_stateLock);
    std::deque<TalentRequest>& queue = _pendingTalentRequests[accountId];
    if (queue.size() >= MAX_QUEUED_TALENT_REQUESTS)
    {
      LOG_WARN("coa", "Dropping talent request for account {}: its queue is full", accountId);
      return;
    }
    queue.push_back(std::move(request));
  }

  static constexpr std::size_t MAX_QUEUED_TALENT_REQUESTS = 8;
  std::unordered_map<uint32, std::deque<TalentRequest>> _pendingTalentRequests;
};

inline AscensionClassService::ProgressionBatchScope::ProgressionBatchScope(
    AscensionClassService& service, Player* player, bool syncProgressionOnExit)
    : _service(service), _player(player)
{
    if (!_player)
        return;

    uint32 const guid = _player->GetGUID().GetCounter();
    ActiveBatch* active = ActiveBatchSlot();
    if (active && active->guid == guid)
    {
        _batch = active;
        if (syncProgressionOnExit)
            _batch->runProgression = true;
        return;
    }

    _prev = active;
    _storage.guid = guid;
    _storage.runProgression = syncProgressionOnExit;
    _batch = &_storage;
    ActiveBatchSlot() = _batch;
    _ownsBatch = true;
}

inline AscensionClassService::ProgressionBatchScope::~ProgressionBatchScope()
{
    if (!_batch || _flushed)
        return;

    if (std::uncaught_exceptions() > 0)
    {
        _flushed = true;
        if (_ownsBatch)
            ActiveBatchSlot() = _prev;
        return;
    }

    try
    {
        Flush();
    }
    catch (std::exception const& ex)
    {
        LOG_ERROR("coa", "ProgressionBatchScope destructor flush threw an exception: {}", ex.what());
    }
    catch (...)
    {
        LOG_ERROR("coa", "ProgressionBatchScope destructor flush threw an unknown exception.");
    }
}

inline void AscensionClassService::ProgressionBatchScope::CancelProgressionSync()
{
    if (_ownsBatch && _batch)
        _batch->runProgression = false;
}

inline uint32 AscensionClassService::ProgressionBatchScope::Flush()
{
    if (!_batch || _flushed)
        return 0;

    _flushed = true;
    if (!_ownsBatch)
        return 0;

    uint32 granted = 0;
    {
        struct SlotRestore
        {
            ActiveBatch*& slot;
            ActiveBatch* prev;
            ~SlotRestore()
            {
                slot = prev;
            }
        } restore{ ActiveBatchSlot(), _prev };

        if (_batch->runProgression)
        {
            _batch->runProgression = false;
            granted = _service.SynchronizeProgression(_player);
        }
    }

    uint32 const activeSpec = _service.GetActiveSpecialization(_player);
    if (_batch->fistsDirty)
    {
        _batch->fistsDirty = false;
        ReconcileRunemasterFists(_player, activeSpec);
    }
    if (_batch->echoesDirty)
    {
        _batch->echoesDirty = false;
        SynchronizeAscensionRunemasterEchoes(_player, activeSpec);
    }
    if (_batch->taughtDirty)
    {
        _batch->taughtDirty = false;
        _service.SynchronizeTaughtAbilities(_player);
    }
    if (_batch->replacementsDirty)
    {
        _batch->replacementsDirty = false;
        _service.SynchronizeTalentReplacements(_player);
    }
    if (_batch->primalistDirty)
    {
        _batch->primalistDirty = false;
        RemoveAscensionPrimalistWeapons(_player);
    }
    if (_batch->proficienciesDirty)
    {
        _batch->proficienciesDirty = false;
        _service.SynchronizeProficiencies(_player);
    }
    if (_batch->actionButtonsDirty)
    {
        _batch->actionButtonsDirty = false;
        if (_player->IsInWorld())
            _player->SendActionButtons(1);
    }

    return granted;
}
} // namespace

bool IsAscensionPrimalistTameEligible(Player const* player)
{
    return player && CoAClassesConfig::Enabled() &&
        player->getClass() == CLASS_WILDWALKER && player->GetLevel() >= 10 && player->HasSpell(92148) &&
        AscensionClassService::Instance().GetActiveSpecialization(player) == 59;
}

bool IsAscensionPrimalistWeaponsEligible(Player const* player, bool allowUnconfirmed)
{
    return player && CoAClassesConfig::Enabled() &&
        player->getClass() == CLASS_WILDWALKER && player->GetLevel() >= 20 && player->HasSpell(537218) &&
        (AscensionClassService::Instance().GetActiveSpecialization(player) == 59 ||
            (allowUnconfirmed && !AscensionClassService::Instance().GetActiveSpecialization(player)));
}

uint32 GetAscensionActiveSpecialization(Player const* player)
{
    if (!player || !IsAscensionCustomClass(player))
        return 0;

    if (uint32 const active = AscensionClassService::Instance().GetActiveSpecialization(player))
        return active;

    return const_cast<Player*>(player)->GetPlayerSetting(ASCENSION_ACTIVE_SPEC_SETTING, 0).value;
}

bool SwitchAscensionSpecialization(Player* player, uint32 specializationId)
{
    return player && CoAClassesConfig::Enabled() &&
        AscensionClassService::Instance().SwitchSpecialization(player, specializationId);
}

void AddAscensionSpecializationSwitchGuard(AscensionSpecializationSwitchGuard guard)
{
    if (guard)
        SpecializationSwitchGuards().push_back(std::move(guard));
}

void AddAscensionSpecializationSlotSwitchGuard(AscensionSpecializationSwitchGuard guard)
{
    if (guard)
        SpecializationSlotSwitchGuards().push_back(std::move(guard));
}

std::string AscensionSpecializationSwitchRefusal(Player* player, uint32 activeSpecializationId,
    uint32 requestedSpecializationId)
{
    return SpecializationSwitchRefusal(player, activeSpecializationId, requestedSpecializationId);
}

void ClearAscensionSpecializationSlots(Player* player)
{
    if (player)
        AscensionClassService::Instance().ClearSlots(player);
}

void ResetAscensionTalents(Player* player)
{
    if (!player || !CoAClassesConfig::Enabled() ||
        !IsAscensionCustomClass(player))
        return;

    AscensionClassService& service = AscensionClassService::Instance();
    service.ResetPaidTalents(player);
    service.SendCharacterAdvancementKnownEntries(player);
}

uint32 ForgetAscensionClassTalents(Player* player)
{
    if (!player || !IsAscensionCustomClass(player))
        return 0;

    AscensionClassService::ClassProgressionIndex const* cls =
        AscensionClassService::ClassIndex(player->getClass());
    if (!cls)
        return 0;

    CoAActionBars::BatchScope actionBarBatch(player);
    AscensionClassService::ProgressionBatchScope batch(AscensionClassService::Instance(), player, false);
    uint32 removed = 0;
    for (AscensionCompatData::CoATalentEntry const* entry : cls->allTalents)
        for (uint32 spellId : entry->SpellIds)
            if (spellId && player->HasSpell(spellId))
            {
                player->removeSpell(spellId, SPEC_MASK_ALL, false);
                ++removed;
            }
    batch.Flush();

    for (uint32 const tree : { uint32(0), GetAscensionActiveSpecialization(player) })
        if (player->FindPlayerSettings(AscensionClassService::BuildSetting(player, tree)))
            AscensionClassService::StoreBuild(player, tree, {});
    return removed;
}

static AscensionCompatData::CoATalentEntry const* FindAscensionTalentEntry(uint32 entryId)
{
    auto const& entries = AscensionCompatData::CoATalentEntries;
    auto itr = std::lower_bound(entries.begin(), entries.end(), entryId,
        [](AscensionCompatData::CoATalentEntry const& entry, uint32 id) { return entry.EntryId < id; });
    return itr != entries.end() && itr->EntryId == entryId ? &*itr : nullptr;
}

uint32 GetAscensionTalentRank(Player const* player, uint32 entryId)
{
    AscensionCompatData::CoATalentEntry const* entry = FindAscensionTalentEntry(entryId);
    if (!player || !entry)
        return 0;

    return AscensionClassService::KnownRank(player, *entry);
}

bool RestoreAscensionSpecializationSignature(Player* player)
{
    if (!player || player->GetLevel() < 10 || !IsAscensionCustomClass(player) ||
        false)
        return false;

    uint32 const active = GetAscensionActiveSpecialization(player);
    auto const specialization = std::find_if(AscensionCompatData::CoASpecializations.begin(),
        AscensionCompatData::CoASpecializations.end(), [player, active](auto const& row)
        {
            return row.ClassId == player->getClass() && row.SpecId == active;
        });
    if (specialization == AscensionCompatData::CoASpecializations.end())
        return false;

    auto const* identity = FindAscensionTalentEntry(specialization->IdentityEntryId);
    if (!identity || player->GetLevel() < identity->RequiredLevel)
        return false;

    auto const* signature = FindAscensionTalentEntry(specialization->SignatureEntryId);
    if (!signature)
        return false;
    if (AscensionClassService::KnownRank(player, *signature))
        return true;

    auto known = AscensionClassService::KnownTalentEntries(player);
    if (std::none_of(known.begin(), known.end(),
        [identity](AscensionCoATalentState::KnownEntry const& item) { return item.EntryId == identity->EntryId; }))
        known.push_back({identity->EntryId, 1});
    known.push_back({signature->EntryId, 1});
    UpdateEntriesRefusal refusal;
    auto& service = AscensionClassService::Instance();
    if (!service.ApplyKnownEntriesUpload(player, known, refusal, active))
        return false;

    service.SaveSlot(player);
    service.SendCharacterAdvancementKnownEntries(player);
    return true;
}

std::vector<AscensionCoATalentState::KnownEntry> GetAscensionKnownTalentEntries(Player const* player)
{
    return player ? AscensionClassService::KnownTalentEntries(player) :
        std::vector<AscensionCoATalentState::KnownEntry>{};
}

uint32 SynchronizeAscensionTalentReplacements(Player* player)
{
    return player ? AscensionClassService::Instance().SynchronizeTalentReplacements(player) : 0;
}

bool SetAscensionTalentRank(Player* player, uint32 entryId, uint32 rank)
{
    AscensionCompatData::CoATalentEntry const* entry = FindAscensionTalentEntry(entryId);
    if (!player || !entry || !IsAscensionCustomClass(player) || entry->ClassId != player->getClass() ||
        rank > entry->SpellCount)
        return false;

    uint32 const freeChoiceGroup = AscensionClassService::GetSelectableFreeGroup(entryId);
    if (entry->AECost == 0 && entry->TECost == 0 && !freeChoiceGroup)
        return false;

    if (rank > 0 && entry->SpecId != 0 && entry->SpecId != GetAscensionActiveSpecialization(player))
        return false;

    uint32 const selectedSpellId = rank > 0 ? entry->SpellIds[rank - 1] : 0;
    if (rank > 0 && (!selectedSpellId || !sSpellMgr->GetSpellInfo(selectedSpellId)))
        return false;

    AscensionClassService::ProgressionBatchScope batch(AscensionClassService::Instance(), player, true);
    if (rank > 0 && freeChoiceGroup)
    {
        if (AscensionClassService::ClassProgressionIndex const* cls =
                AscensionClassService::ClassIndex(player->getClass()))
            for (AscensionCompatData::CoATalentEntry const* other : cls->selectableFreeTalents)
                if (other->SpecId == entry->SpecId && other->EntryId != entryId &&
                    AscensionClassService::GetSelectableFreeGroup(other->EntryId) == freeChoiceGroup)
                    for (uint32 spellId : other->SpellIds)
                        if (spellId && player->HasSpell(spellId))
                            player->removeSpell(spellId, SPEC_MASK_ALL, false);
    }

    AscensionClassService::SelectSharedEntryRank(player, *entry, rank);
    for (uint32 spellId : entry->SpellIds)
        if (spellId && player->HasSpell(spellId) &&
            !AscensionClassService::SharedSpellStillSelected(player, *entry, spellId))
            player->removeSpell(spellId, SPEC_MASK_ALL, false);

    if (rank > 0)
        player->learnSpell(selectedSpellId, false);

    batch.Flush();
    return true;
}

void BatchAscensionTalents(Player* player, std::function<void()> const& changes)
{
    if (!player || !IsAscensionCustomClass(player))
        return;
    AscensionClassService::ProgressionBatchScope batch(AscensionClassService::Instance(), player, false);
    changes();
    batch.Flush();
}

void CommitAscensionTalents(Player* player)
{
    if (!player || !IsAscensionCustomClass(player))
        return;
    AscensionClassService& service = AscensionClassService::Instance();
    service.SaveSlot(player);
    service.SendCharacterAdvancementKnownEntries(player);
}

bool IsAscensionCustomClassId(uint8 classId)
{
    return classId >= CLASS_BARBARIAN && classId <= CLASS_SPIRIT_MAGE;
}

std::vector<AscensionClassAbility> GetAscensionClassAbilities(uint8 classId)
{
    std::vector<AscensionClassAbility> abilities;
    if (!IsAscensionCustomClassId(classId))
        return abilities;

    for (auto const& grant : AscensionCompatData::ClassSpells)
        if (grant.ClassId == classId)
            abilities.push_back({ grant.SpellId, grant.SpellId, 0, grant.RequiredLevel });

    std::unordered_map<uint32, uint16> specializationOf;
    for (auto const& entry : AscensionCompatData::CoATalentEntries)
    {
        if (entry.ClassId != classId || !entry.SpellIds[0])
            continue;

        for (uint32 spellId : entry.SpellIds)
        {
            if (!spellId)
                continue;

            abilities.push_back({ spellId, entry.SpellIds[0], entry.SpecId, entry.RequiredLevel });
            specializationOf.emplace(spellId, entry.SpecId);
        }
    }

    for (auto const& rank : AscensionProgression::Ranks)
    {
        if (rank.ClassId != classId)
            continue;

        auto const specialization = specializationOf.find(rank.FirstSpellId);
        uint16 const specId = specialization != specializationOf.end() ? specialization->second : 0;
        abilities.push_back({ rank.SpellId, rank.FirstSpellId, specId, rank.RequiredLevel });
    }

    return abilities;
}

namespace
{
// Client requests, sent by the talent window as addon whispers to the player
// themselves: "COA1\t<op>[\t...]". Ops: q (send the state), r (unlearn the
// talents), i\t<guid> (inspect), l\t<roles> (the chosen Dungeon Finder
// roles, lfg::LfgRoles), j\t<roles>\t<dungeon,dungeon,...> (join the Dungeon
// Finder) and c\t<roles> (accept a role check), both only for a class the 3.3.5
// client gives no role at all and so refuses to queue, u\t<part>\t<parts>\t<hex> (the known-entries
// upload of CoA's CMSG_CHARACTER_ADVANCEMENT_KNOWN_ENTRIES).
class CoATalentRequests
{
public:
    static CoATalentRequests& Instance()
    {
        static CoATalentRequests instance;
        return instance;
    }

    // True when the message was one of ours.
    bool Handle(Player* player, std::string const& message)
    {
        std::string_view text(message);
        std::string_view const prefix = "COA1\t";
        if (text.substr(0, prefix.size()) != prefix || text.size() < prefix.size() + 1)
            return false;
        text.remove_prefix(prefix.size());

        std::vector<std::string_view> fields;
        for (std::size_t start = 0;;)
        {
            std::size_t const tab = text.find('\t', start);
            fields.push_back(text.substr(start, tab == std::string_view::npos ? tab : tab - start));
            if (tab == std::string_view::npos)
                break;
            start = tab + 1;
        }

        AscensionClassService& service = AscensionClassService::Instance();
        if (fields[0] == "q")
        {
            service.QueueCharacterAdvancementState(player);
            service.OnPlayerActiveMover(player);
        }
        else if (fields[0] == "r")
            service.QueueTalentReset(player->GetSession()->GetAccountId());
        else if (fields[0] == "i" && fields.size() == 2)
        {
            if (Optional<uint64> const raw = Acore::StringTo<uint64>(fields[1], 16))
                service.SendInspectResult(player, ObjectGuid(*raw));
        }
        else if (fields[0] == "l" && fields.size() == 2)
            ChooseLfgRoles(player, fields[1]);
        else if (fields[0] == "j" && fields.size() == 3)
        {
            if (uint8 const roles = ChooseLfgRoles(player, fields[1]); roles & AscensionDungeonRoles::Any)
                JoinLfg(player, roles, fields[2]);
        }
        else if (fields[0] == "c" && fields.size() == 2)
        {
            if (uint8 const roles = ChooseLfgRoles(player, fields[1]); roles & AscensionDungeonRoles::Any)
            {
                WorldPacket* packet = new WorldPacket(CMSG_LFG_SET_ROLES, 1);
                *packet << uint8(roles);
                player->GetSession()->QueuePacket(packet);
            }
        }
        else if (fields[0] == "u" && fields.size() == 4)
            AddUploadPart(player, fields[1], fields[2], fields[3]);
        return true;
    }

    void Forget(Player* player)
    {
        std::lock_guard<std::mutex> lock(_lock);
        _uploads.erase(player->GetGUID().GetCounter());
        _lfgRoles.erase(player->GetGUID().GetCounter());
    }

    uint8 LfgRoles(Player const* player)
    {
        std::lock_guard<std::mutex> lock(_lock);
        auto const itr = _lfgRoles.find(player->GetGUID().GetCounter());
        return itr != _lfgRoles.end() ? itr->second : 0;
    }

private:
    struct Upload
    {
        uint32 Parts = 0;
        uint32 Received = 0;
        std::string Hex;
    };

    static constexpr uint32 MAX_PARTS = 64;
    static constexpr std::size_t MAX_LFG_SLOTS = 50; // WorldPackets::LFG::LFGJoin

    // The choice, 0 when it is none or not valid.
    uint8 ChooseLfgRoles(Player* player, std::string_view text)
    {
        Optional<uint32> const roles = Acore::StringTo<uint32>(text);
        if (!roles || *roles > 0x0F)
            return 0;
        std::lock_guard<std::mutex> lock(_lock);
        _lfgRoles[player->GetGUID().GetCounter()] = uint8(*roles);
        return uint8(*roles);
    }

    // As if the client had sent it, so that every check of the core applies.
    void JoinLfg(Player* player, uint8 roles, std::string_view dungeonList)
    {
        std::vector<uint32> dungeons;
        for (std::string_view const text : Acore::Tokenize(dungeonList, ',', false))
        {
            Optional<uint32> const dungeon = Acore::StringTo<uint32>(text);
            if (!dungeon || dungeons.size() >= MAX_LFG_SLOTS)
                return;
            dungeons.push_back(*dungeon);
        }
        if (dungeons.empty())
            return;

        WorldPacket* packet = new WorldPacket(CMSG_LFG_JOIN, 4 + 2 + 1 + dungeons.size() * 4 + 4 + 1);
        *packet << uint32(roles) << uint8(0) << uint8(0) << uint8(dungeons.size());
        for (uint32 const dungeon : dungeons)
            *packet << dungeon;
        *packet << uint8(3) << uint8(0) << uint8(0) << uint8(0) << "";
        player->GetSession()->QueuePacket(packet);
    }

    void AddUploadPart(Player* player, std::string_view partText, std::string_view partsText, std::string_view hex)
    {
        Optional<uint32> const part = Acore::StringTo<uint32>(partText);
        Optional<uint32> const parts = Acore::StringTo<uint32>(partsText);
        if (!part || !parts || !*parts || *parts > MAX_PARTS || *part != 0 && *part > *parts || hex.size() % 2)
            return;

        std::vector<uint8> body;
        {
            std::lock_guard<std::mutex> lock(_lock);
            Upload& upload = _uploads[player->GetGUID().GetCounter()];
            if (*part == 1)
                upload = Upload{ *parts, 0, {} };
            if (upload.Parts != *parts || upload.Received + 1 != *part)
            {
                _uploads.erase(player->GetGUID().GetCounter());
                return;
            }
            upload.Hex.append(hex);
            if (++upload.Received < upload.Parts)
                return;
            std::string const all = std::move(upload.Hex);
            _uploads.erase(player->GetGUID().GetCounter());

            body.reserve(all.size() / 2);
            for (std::size_t index = 0; index + 1 < all.size(); index += 2)
            {
                Optional<uint32> const byte = Acore::StringTo<uint32>(std::string_view(all).substr(index, 2), 16);
                if (!byte)
                    return;
                body.push_back(uint8(*byte));
            }
        }
        AscensionClassService::Instance().QueueKnownEntriesUpload(player->GetSession()->GetAccountId(),
            std::move(body));
    }

    std::mutex _lock;
    std::unordered_map<uint32, Upload> _uploads;
    std::unordered_map<uint32, uint8> _lfgRoles;
};

class CoAClassServiceWorldScript : public WorldScript
{
public:
    CoAClassServiceWorldScript() : WorldScript("CoAClassServiceWorldScript", { WORLDHOOK_ON_LOAD_CUSTOM_DATABASE_TABLE }) { }

    // Before anything can create a character: SquidBots makes its first bots while the world still loads, and the
    // spells those learn build the progression tables, once, from the talent data.
    void OnLoadCustomDatabaseTable() override
    {
        if (!CoAClassesConfig::Enabled())
            return;
        AscensionCompatData::LoadCoATalentData();
        AscensionClassService::Instance().WarmupProgressionTables();
    }
};

class CoAClassServicePlayerScript : public PlayerScript
{
public:
    CoAClassServicePlayerScript()
        : PlayerScript("CoAClassServicePlayerScript", { PLAYERHOOK_ON_SEND_INITIAL_PACKETS_BEFORE_ADD_TO_MAP,
              PLAYERHOOK_ON_LOGIN, PLAYERHOOK_ON_SAVE, PLAYERHOOK_ON_LEVEL_CHANGED, PLAYERHOOK_ON_LEARN_SPELL,
              PLAYERHOOK_ON_FORGOT_SPELL, PLAYERHOOK_ON_AFTER_SPEC_SLOT_CHANGED, PLAYERHOOK_ON_LOGOUT,
              PLAYERHOOK_ON_UPDATE, PLAYERHOOK_ON_BEFORE_SEND_CHAT_MESSAGE }) { }

    void OnPlayerSendInitialPacketsBeforeAddToMap(Player* player, WorldPacket& /*data*/) override
    {
        if (!CoAClassesConfig::Enabled())
            return;
        AscensionClassService::Instance().PrepareTaughtAbilitiesBeforeMap(player);
        AscensionClassService::Instance().QueueCharacterAdvancementState(player);
    }

    void OnPlayerLogin(Player* player) override
    {
        if (CoAClassesConfig::Enabled())
        {
            AscensionClassService::Instance().OnPlayerLogin(player);
            AscensionClassService::LearnStockClassSpells(player);
        }
    }

    void OnPlayerSave(Player* player) override
    {
        if (CoAClassesConfig::Enabled() && IsAscensionCustomClass(player))
            AscensionClassService::Instance().SaveSlot(player);
    }

    // CoAClassBaseline.cpp keeps the proficiencies in step on level up.
    void OnPlayerLevelChanged(Player* player, uint8 /*oldLevel*/) override
    {
        if (!CoAClassesConfig::Enabled())
            return;
        AscensionClassService::Instance().SynchronizeProgression(player);
        AscensionClassService::LearnStockClassSpells(player);
        AscensionClassService::Instance().SendCharacterAdvancementKnownEntries(player);
    }

    void OnPlayerLearnSpell(Player* player, uint32 spellId) override
    {
        if (!CoAClassesConfig::Enabled())
            return;

        auto& service = AscensionClassService::Instance();
        if (IsAscensionCustomClass(player) &&
            std::find(CoASpecSlots::SWAP_SPELLS.begin(), CoASpecSlots::SWAP_SPELLS.end(), spellId) !=
                CoASpecSlots::SWAP_SPELLS.end())
            service.SendActiveSlot(player);

        AscensionClassService::ActiveBatch* batch = service.ActiveBatchFor(player);
        if (spellId == 712325 || spellId == 712389 || spellId == 521211)
        {
            if (batch)
                batch->echoesDirty = true;
            else
                SynchronizeAscensionRunemasterEchoes(player, service.GetActiveSpecialization(player));
        }

        if (service.AffectsTaughtAbilities(spellId))
        {
            if (batch)
                batch->taughtDirty = true;
            else
                service.SynchronizeTaughtAbilities(player);
        }

        service.OnRankLearned(player, spellId);

        if (service.AffectsTalentReplacements(spellId))
        {
            if (batch && !service.IsReplacementOriginalSpell(spellId))
                batch->replacementsDirty = true;
            else
                service.SynchronizeTalentReplacements(player);
        }

        if (service.AffectsProficiencies(spellId))
        {
            if (batch)
                batch->proficienciesDirty = true;
            else
                service.SynchronizeProficiencies(player);
        }
    }

    // The Primalist weapons (537218) are handled in CoAClassCoreScripts.cpp.
    void OnPlayerForgotSpell(Player* player, uint32 spellId) override
    {
        if (!CoAClassesConfig::Enabled())
            return;

        auto& service = AscensionClassService::Instance();
        AscensionClassService::ActiveBatch* batch = service.ActiveBatchFor(player);
        if (spellId == 712325)
        {
            if (batch)
                batch->fistsDirty = true;
            else
                AscensionClassService::ReconcileRunemasterFists(player, service.GetActiveSpecialization(player));
        }

        if (spellId == 712325 || spellId == 712389 || spellId == 521211)
        {
            if (batch)
                batch->echoesDirty = true;
            else
                SynchronizeAscensionRunemasterEchoes(player, service.GetActiveSpecialization(player));
        }

        if (service.AffectsTaughtAbilities(spellId))
        {
            if (batch)
                batch->taughtDirty = true;
            else
                service.SynchronizeTaughtAbilities(player);
        }

        if (service.AffectsTalentReplacements(spellId))
        {
            player->SetTemporarySpellReplacement(spellId, 0);
            if (batch && !service.IsReplacementOriginalSpell(spellId))
                batch->replacementsDirty = true;
            else
                service.SynchronizeTalentReplacements(player);
        }

        if (service.IsReplacementOriginalSpell(spellId))
        {
            if (batch)
                batch->taughtDirty = true;
            else
                service.SynchronizeTaughtAbilities(player);
        }

        if (service.AffectsProficiencies(spellId))
        {
            if (batch)
                batch->proficienciesDirty = true;
            else
                service.SynchronizeProficiencies(player);
        }
    }

    void OnPlayerAfterSpecSlotChanged(Player* player, uint8 /*newSlot*/) override
    {
        if (!CoAClassesConfig::Enabled())
            return;
        auto& service = AscensionClassService::Instance();
        AscensionClassService::ReconcileRunemasterFists(player, service.GetActiveSpecialization(player));
        service.SynchronizeTaughtAbilities(player);
        service.SynchronizeTalentReplacements(player);
        RemoveAscensionPrimalistWeapons(player);
    }

    void OnPlayerLogout(Player* player) override
    {
        AscensionClassService::Instance().OnPlayerLogout(player);
        CoATalentRequests::Instance().Forget(player);
    }

    // CoA sends the talent state when the client takes control of its
    // character (CMSG_SET_ACTIVE_MOVER); here it goes on the first update in
    // the world, and again whenever the talent window asks.
    void OnPlayerUpdate(Player* player, uint32 diff) override
    {
        if (!CoAClassesConfig::Enabled())
            return;
        auto& service = AscensionClassService::Instance();
        if (player->IsInWorld())
        {
            service.OnPlayerActiveMover(player);
            service.UpdateClassTuning(player, diff);
        }
        service.ProcessTalentRequests(player);
    }

    void OnPlayerBeforeSendChatMessage(Player* player, uint32& type, uint32& lang, std::string& msg) override
    {
        if (!CoAClassesConfig::Enabled() || type != CHAT_MSG_WHISPER || lang != LANG_ADDON)
            return;
        CoATalentRequests::Instance().Handle(player, msg);
    }
};

// Activate specialization slot N: CoA's spells 979993 and on (CoASpecSlots).
class spell_ascension_specialization_slot : public SpellScript
{
    PrepareSpellScript(spell_ascension_specialization_slot);

    uint32 _slot = 0;

    bool Load() override
    {
        Player* player = GetCaster()->ToPlayer();
        auto const& spells = CoASpecSlots::SWAP_SPELLS;
        auto const found = std::find(spells.begin(), spells.end(), GetSpellInfo()->Id);
        if (!player || !CoAClassesConfig::Enabled() || !IsAscensionCustomClass(player) || found == spells.end())
            return false;
        _slot = uint32(found - spells.begin());
        return true;
    }

    SpellCastResult CheckSlot()
    {
        Player* player = GetCaster()->ToPlayer();
        if (!player->HasSpell(CoASpecSlots::SWAP_SPELLS[_slot]))
            return SPELL_FAILED_NOT_KNOWN;
        if (player->IsInCombat())
            return SPELL_FAILED_AFFECTING_COMBAT;
        return SPELL_CAST_OK;
    }

    void SwitchSlot(SpellEffIndex index)
    {
        PreventHitDefaultEffect(index);
        Player* player = GetCaster()->ToPlayer();
        std::string error;
        if (!AscensionClassService::Instance().SwitchSlot(player, _slot, error))
        {
            ChatHandler(player->GetSession()).SendSysMessage(error);
            AscensionClassService::Instance().SendActiveSlot(player);
        }
    }

    void Register() override
    {
        OnCheckCast += SpellCheckCastFn(spell_ascension_specialization_slot::CheckSlot);
        OnEffectHitTarget += SpellEffectFn(spell_ascension_specialization_slot::SwitchSlot, EFFECT_0,
            SPELL_EFFECT_TALENT_SPEC_SELECT);
    }
};
}

uint8 AscensionDungeonRoles::Chosen(Player const* player)
{
    return CoATalentRequests::Instance().LfgRoles(player);
}

void AddCoAClassService()
{
    new CoAClassServiceWorldScript();
    new CoAClassServicePlayerScript();
    RegisterSpellScript(spell_ascension_specialization_slot);
}
