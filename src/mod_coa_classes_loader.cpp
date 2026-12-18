/*
 * mod-coa-classes: Conquest of Azeroth classes for the FTA core.
 * AzerothCore module loader.
 */

void AddCoAClassCoreScripts();
void AddCoAClassEngineRules();
void AddAscensionBarbarianCompletionScripts();
void AddAscensionBarbarianEventScripts();
void AddAscensionBarbarianAbilityScripts();

void Addmod_coa_classesScripts()
{
    AddCoAClassCoreScripts();
    AddCoAClassEngineRules();

    // Barbarian
    AddAscensionBarbarianCompletionScripts();
    AddAscensionBarbarianEventScripts();
    AddAscensionBarbarianAbilityScripts();
}
