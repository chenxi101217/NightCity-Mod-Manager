/* Native ABI harness for locally generated, constrained candidates only.
   This process never loads user-supplied DLLs or native third-party plugins. */
#include <RED4ext/Api/v1/Sdk.hpp>
#include <RED4ext/Api/v1/PluginInfo.hpp>
#include <RED4ext/Api/v1/EMainReason.hpp>
#include <array>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <filesystem>
#include <iostream>
#include <string>
#include <vector>

namespace api = RED4ext::v1;
struct Registration { unsigned state; api::GameState callbacks; };
static std::vector<Registration> captured;
static void* token = nullptr;
static bool invalid = false;
static bool capture(api::PluginHandle h, RED4ext::EGameStateType state, api::GameState* cb) {
    if (h != token || !cb || captured.size() >= 32 || unsigned(state) > 3) {
        invalid = true;
        return false;
    }
    captured.push_back({unsigned(state), *cb});
    return true;
}
template<typename T> T symbol(const char* name) {
    auto p = dlsym(token, name);
    if (!p) { std::cerr << "Missing export " << name << '\n'; std::exit(3); }
    return reinterpret_cast<T>(p);
}
int main(int argc, char** argv) {
    if ((argc != 2 && argc != 3) || !std::filesystem::path(argv[1]).is_absolute()) return 2;
    token = dlopen(argv[1], RTLD_LAZY | RTLD_GLOBAL);
    if (!token) { std::cerr << dlerror() << '\n'; return 2; }
    const auto version = symbol<uint32_t(*)()>("Supports")();
    if (version > 1) return 4;
    api::PluginInfo info{};
    symbol<void(*)(api::PluginInfo*)>("Query")(&info);
    if (!info.name || !info.author || !*info.name || !*info.author) return 5;
    auto entry = symbol<bool(*)(api::PluginHandle, api::EMainReason, const api::Sdk*)>("Main");
    api::GameStates states{capture};
    api::Sdk sdk{};
    sdk.gameStates = &states;
    if (!entry(token, api::EMainReason::Load, &sdk) || invalid) return 6;
    for (const auto& [type, cb] : captured) {
        std::cout << "REG " << type << ' ' << !!cb.OnEnter << !!cb.OnUpdate << !!cb.OnExit << '\n';
    }
    const auto initial = captured.size();
    std::cout << "LOADED" << std::endl;
    std::string command;
    while (std::getline(std::cin, command)) {
        if (command == "unload") {
            if (!entry(token, api::EMainReason::Unload, &sdk) || invalid || captured.size()!=initial) return 7;
            if (dlclose(token)) return 8;
            std::cout << "UNLOADED" << std::endl;
            return 0;
        }
        if (command.starts_with("peer ")) {
            if (argc!=3 || !std::filesystem::path(argv[2]).is_absolute()) return 13;
            auto peer=dlopen(argv[2], RTLD_LAZY | RTLD_GLOBAL);
            if (!peer || peer==token) return 14;
            auto query=dlsym(peer,"Query");
            if (!query || query==dlsym(token,"Query")) return 15;
            auto file=std::filesystem::path(command.substr(5)).wstring();
            symbol<void(*)(api::PluginHandle, const wchar_t*)>("Add")(peer,file.c_str());
            if (dlclose(peer)) return 16;
        } else if (command.starts_with("path ")) {
            auto file = std::filesystem::path(command.substr(5)).wstring();
            symbol<void(*)(api::PluginHandle, const wchar_t*)>("Add")(token, file.c_str());
        } else if (command.size()==2 && command[0]>='0' && command[0]<='3' &&
                   command[1]>='0' && command[1]<='2') {
            for (size_t i=0;i<initial;++i) {
                if (captured[i].state != unsigned(command[0]-'0')) continue;
                const auto phase=command[1]-'0';
                auto member=std::array{&api::GameState::OnEnter,&api::GameState::OnUpdate,
                                       &api::GameState::OnExit}[phase];
                auto action=captured[i].callbacks.*member;
                if (!action) continue;
                const bool complete=action(nullptr);
                if (invalid || captured.size()!=initial) return 11;
                if (complete) captured[i].callbacks.*member=nullptr;
                // Treat failure of an XML entry/exit as a failed test, even
                // though the loader itself would keep the callback registered.
                else if (phase!=1) return 9;
            }
        } else return 10;
        if (invalid || captured.size()!=initial) return 11;
        std::cout << "DONE" << std::endl;
    }
    return 12;
}
