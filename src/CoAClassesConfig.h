#ifndef COA_CLASSES_CONFIG_H
#define COA_CLASSES_CONFIG_H

namespace CoAClassesConfig
{
    // CoAClasses.Enable, read when the config loads.
    bool Enabled();
    // CoAClasses.DisableStockClasses: new characters can't pick classes 1 to 11.
    bool StockClassesDisabled();
    // CoAClasses.AutoProgression: higher spell ranks are learned on level up.
    bool AutoProgression();
    void Load();
}

#endif
