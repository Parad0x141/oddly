// Copyright (c) 2026 Cyril Bouvier (parad0x141)
// SPDX-License-Identifier: MIT
//
// OddlyCheats.cpp : the door from the page menu in out/ to the cheat flags
// of the two games. The engine keeps its own CheatController, which listens
// for the key sequences of the retail games. This file gives the page a
// second, quieter way to the very same flags, so the drawer can turn them
// on and off without replaying a code. It is first party code and it changes
// no engine file at all.
//
// Both games are linked into the single relive.wasm. Abe's Oddysee keeps its
// symbols in namespace AO while Abe's Exoddus sits at global scope, so every
// entry below names the game it belongs to and the flag it flips. The ids are
// the contract with out/app.js: they are stable and they never move.

#include "../AliveLibCommon/FunctionFwd.hpp"

#include "../AliveLibAO/CheatController.hpp"
#include "../AliveLibAO/Map.hpp"
#include "../AliveLibAE/MainMenu.hpp"
#include "../AliveLibAE/Map.hpp"

namespace {

// The game a cheat belongs to. Only one of the two is ever running, and the
// page asks about the ids of the one it launched.
constexpr s32 kGameOddysee = 0;
constexpr s32 kGameExoddus = 1;

struct OddlyCheatEntry final
{
    s32 id;
    s32 game;
    bool bNeedsMenuCamera;   // upstream flips these on camera 1 only
};

// Listed in the order the drawer shows them.
constexpr OddlyCheatEntry kCheatTable[] = {
    {1, kGameOddysee, false},   // FartGas
    {2, kGameOddysee, false},   // VoiceLocks
    {3, kGameOddysee, true},    // MovieSelect
    {4, kGameOddysee, true},    // LevelSelect
    {5, kGameExoddus, true},    // MovieSelect
    {6, kGameExoddus, true},    // LevelSelect
};

constexpr s32 kCheatCount = static_cast<s32>(sizeof(kCheatTable) / sizeof(kCheatTable[0]));

const OddlyCheatEntry* FindEntry(s32 id)
{
    for (s32 i = 0; i < kCheatCount; i++)
    {
        if (kCheatTable[i].id == id)
        {
            return &kCheatTable[i];
        }
    }
    return nullptr;
}

// The menu camera of the game the cheat belongs to. Upstream only flips the
// menu cheats while the map sits on camera 1, so the page greys them out
// anywhere else instead of promising something that would do nothing.
bool OnMenuCamera(s32 game)
{
    if (game == kGameOddysee)
    {
        return AO::gMap_507BA8.field_4_current_camera == 1;
    }
    return gMap_5C3030.field_4_current_camera == 1;
}

s32 ReadFlag(s32 id)
{
    switch (id)
    {
        case 1:
            return AO::sEnableFartGasCheat_507704;
        case 2:
            return AO::sVoiceCheat_507708;
        case 3:
            return AO::sEnableCheatFMV_50770C;
        case 4:
            return AO::sEnableCheatLevelSelect_507710;
        case 5:
            return sEnableCheatFMV_5C1BEC;
        case 6:
            return sEnableCheatLevelSelect_5C1BEE;
        default:
            return 0;
    }
}

void WriteFlag(s32 id, s32 value)
{
    switch (id)
    {
        case 1:
            AO::sEnableFartGasCheat_507704 = static_cast<s16>(value);
            break;
        case 2:
            AO::sVoiceCheat_507708 = static_cast<s16>(value);
            break;
        case 3:
            AO::sEnableCheatFMV_50770C = static_cast<s16>(value);
            break;
        case 4:
            AO::sEnableCheatLevelSelect_507710 = static_cast<s16>(value);
            break;
        case 5:
            sEnableCheatFMV_5C1BEC = static_cast<s8>(value);
            break;
        case 6:
            sEnableCheatLevelSelect_5C1BEE = static_cast<s8>(value);
            break;
        default:
            break;
    }
}

} // namespace

// The whole API is plain ints on purpose: the page calls it through cwrap,
// and every call fails soft on a bad id instead of touching anything.
extern "C" {

s32 Oddly_CheatCount()
{
    return kCheatCount;
}

s32 Oddly_CheatIdAt(s32 index)
{
    if (index < 0 || index >= kCheatCount)
    {
        return 0;
    }
    return kCheatTable[index].id;
}

// 0 for Abe's Oddysee, 1 for Abe's Exoddus, and 1 for an unknown id. The
// value is negative for an unknown id so a caller can tell the two apart.
s32 Oddly_CheatGame(s32 id)
{
    const OddlyCheatEntry* entry = FindEntry(id);
    return entry ? entry->game : -1;
}

// Nonzero when a toggle would actually do something right now.
s32 Oddly_CheatAvailable(s32 id)
{
    const OddlyCheatEntry* entry = FindEntry(id);
    if (!entry)
    {
        return 0;
    }
    if (entry->bNeedsMenuCamera && !OnMenuCamera(entry->game))
    {
        return 0;
    }
    return 1;
}

// Nonzero when the cheat is on.
s32 Oddly_CheatActive(s32 id)
{
    return FindEntry(id) ? (ReadFlag(id) != 0) : 0;
}

// Flip it. Returns 1 when the flag really changed, and 0 when the id is
// unknown or the guard refused, which is the same answer Oddly_CheatAvailable
// would have given.
s32 Oddly_CheatToggle(s32 id)
{
    if (!Oddly_CheatAvailable(id))
    {
        return 0;
    }
    const s32 before = ReadFlag(id);
    // Same truthiness as the upstream callbacks: a zero flag turns on, and
    // anything else turns off.
    WriteFlag(id, before == 0 ? 1 : 0);
    return ReadFlag(id) != before ? 1 : 0;
}

} // extern "C"
