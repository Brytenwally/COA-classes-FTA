#pragma once
#include <array>
#include <cstdint>

namespace GuardianStandards
{
struct Contract
{
    std::uint32_t spell;
    std::uint32_t creature;
    std::uint32_t field;
};
inline constexpr std::array<Contract, 14> Contracts =
{{
    {691722, 50053, 691728},
    {691725, 50055, 691727},
    {691962, 220871, 691963},
    {706805, 50153, 692015},
    {800346, 60065, 691759},
    {800319, 50057, 800315},
    {803931, 60057, 692670},
    {803932, 60058, 692671},
    {803933, 60059, 692672},
    {803934, 60060, 692673},
    {803935, 60061, 692674},
    {803936, 60062, 692675},
    {803937, 60063, 692676},
    {803938, 60064, 692677}
}};
}
