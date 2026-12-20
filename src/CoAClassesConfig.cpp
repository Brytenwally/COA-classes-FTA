#include "CoAClassesConfig.h"
#include "Config.h"

namespace
{
    bool _enabled = true;
    bool _stockClassesDisabled = true;
}

bool CoAClassesConfig::Enabled()
{
    return _enabled;
}

bool CoAClassesConfig::StockClassesDisabled()
{
    return _stockClassesDisabled;
}

void CoAClassesConfig::Load()
{
    _enabled = sConfigMgr->GetOption<bool>("CoAClasses.Enable", true);
    _stockClassesDisabled = sConfigMgr->GetOption<bool>("CoAClasses.DisableStockClasses", true);
}
