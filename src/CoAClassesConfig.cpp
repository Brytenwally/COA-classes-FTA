#include "CoAClassesConfig.h"
#include "Config.h"
#include "Define.h"

namespace
{
    bool _enabled = true;
    bool _stockClassesDisabled = true;
    uint32 _autoProgression = 1;
    bool _classBalance = true;
}

bool CoAClassesConfig::Enabled()
{
    return _enabled;
}

bool CoAClassesConfig::StockClassesDisabled()
{
    return _stockClassesDisabled;
}

bool CoAClassesConfig::AutoProgression()
{
    return _autoProgression != 0;
}

bool CoAClassesConfig::AutoProgressionStockClasses()
{
    return _autoProgression == 2;
}

bool CoAClassesConfig::ClassBalance()
{
    return _classBalance;
}

void CoAClassesConfig::Load()
{
    _enabled = sConfigMgr->GetOption<bool>("CoAClasses.Enable", true);
    _stockClassesDisabled = sConfigMgr->GetOption<bool>("CoAClasses.DisableStockClasses", true);
    _autoProgression = sConfigMgr->GetOption<uint32>("CoAClasses.AutoProgression", 1);
    _classBalance = sConfigMgr->GetOption<bool>("CoAClasses.ClassBalance", true);
}
