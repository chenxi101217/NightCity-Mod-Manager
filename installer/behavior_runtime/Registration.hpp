#pragma once
#include <RED4ext/Api/v1/Sdk.hpp>
#include <array>
#include <cstddef>

namespace nc {
using Callback = bool(*)(RED4ext::CGameApplication*);
struct Registration {
    unsigned stage;
    std::array<int,3> slots;
};

// A single Add may register several phases. Keep that group intact and
// abort immediately if the SDK rejects a registration.
template<std::size_t N, std::size_t M>
bool registerEvents(RED4ext::v1::PluginHandle handle, const RED4ext::v1::Sdk* sdk,
                    const std::array<Registration,N>& plan,
                    const std::array<Callback,M>& callbacks) {
    if (!handle || !sdk || !sdk->gameStates || !sdk->gameStates->Add || !N || !M) return false;
    std::array<bool,M> used{};
    for (auto& entry:plan) {
        if (entry.stage>3) return false;
        bool any=false;
        for (int n:entry.slots) {
            if (n==-1) continue;
            if (n<0 || static_cast<std::size_t>(n)>=M || !callbacks[n] || used[n]) return false;
            any=true;
            used[n]=true;
        }
        if (!any) return false;
    }
    for (bool valid:used) if (!valid) return false;
    auto resolve=[&](int n) -> Callback {return n<0 ? nullptr : callbacks[n];};
    for (auto& entry:plan) {
        auto& s=entry.slots;
        RED4ext::v1::GameState event{resolve(s[0]),resolve(s[1]),resolve(s[2])};
        if (!sdk->gameStates->Add(handle,static_cast<RED4ext::EGameStateType>(entry.stage),&event))
            return false;
    }
    return true;
}
} // namespace nc
