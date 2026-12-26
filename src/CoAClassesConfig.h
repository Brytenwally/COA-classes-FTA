#ifndef COA_CLASSES_CONFIG_H
#define COA_CLASSES_CONFIG_H

namespace CoAClassesConfig
{
    // CoAClasses.Enable, read when the config loads.
    bool Enabled();
    // CoAClasses.DisableStockClasses: new characters can't pick classes 1 to 11.
    bool StockClassesDisabled();
    // CoAClasses.AutoProgression 1 or 2: CoA classes learn their trainer's spells on level up.
    bool AutoProgression();
    // CoAClasses.AutoProgression 2: so do the stock classes (1 to 11).
    bool AutoProgressionStockClasses();
    // CoAClasses.ClassBalance: the hidden damage and healing adjustments of each class and specialization.
    bool ClassBalance();
    void Load();
}

#endif
