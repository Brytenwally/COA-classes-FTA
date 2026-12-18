#include "CoAClassesConfig.h"
#include "Config.h"

namespace
{
    bool _enabled = true;
}

bool CoAClassesConfig::Enabled()
{
    return _enabled;
}

void CoAClassesConfig::Load()
{
    _enabled = sConfigMgr->GetOption<bool>("CoAClasses.Enable", true);
}
