// Standalone partial state-machine probe. No plugin exports or resource access.
#include "Registration.hpp"
#include <iostream>
#include <cstddef>
#include <string>
#include <vector>
using std::size_t;
namespace api=RED4ext::v1;
struct Counter {
    int reset,step,limit;
    int value=0,observations=0;
    bool initialised=false;
    void observe(int event) {
        if (event==reset) {
            value=0;
            initialised=true;
            ++observations;
        } else if (initialised && event==step && value<limit) {
            ++value;
            ++observations;
        }
    }
};
template<size_t N> struct Flag {
    std::array<int,N> actions;
    int value=-1;
    void observe(int event) {if (actions[event]>=0) value=actions[event];}
};
template<int ID> bool notify(RED4ext::CGameApplication*);
#include "Events.inc"
template<int ID> bool notify(RED4ext::CGameApplication*) {
    for (auto& flag:flags) flag.observe(ID);
    for (auto& counter:counters) counter.observe(ID);
    std::cout<<"EVENT "<<ID<<' '<<results[ID];
    for (auto& flag:flags) std::cout<<" F"<<flag.value;
    for (auto& c:counters) std::cout<<" C"<<c.value<<'/'<<c.observations;
    std::cout<<'\n';
    return results[ID];
}
static int identity;
static auto token=reinterpret_cast<api::PluginHandle>(&identity);
static std::vector<std::pair<unsigned,api::GameState>> captured;
static bool refuse=false;
static bool capture(api::PluginHandle h,RED4ext::EGameStateType t,api::GameState* cb) {
    if (h!=token || !cb || captured.size()>=8) return false;
    captured.emplace_back(unsigned(t),*cb);
    return !refuse;
}
int main(int argc,char** argv) {
    if (argc!=2) return 2;
    const bool consume=std::string(argv[1])=="loader";
    if (!consume && std::string(argv[1])!="direct") return 2;
    api::GameStates states{capture};
    api::Sdk sdk{};
    sdk.gameStates=&states;
    refuse=true;
    if (nc::registerEvents(token,&sdk,registrations,callbacks) || captured.size()!=1) return 10;
    captured.clear();
    refuse=false;
    if (!nc::registerEvents(token,&sdk,registrations,callbacks)) return 11;
    for (auto& [stage,c]:captured)
        std::cout<<"REG "<<stage<<' '<<!!c.OnEnter<<!!c.OnUpdate<<!!c.OnExit<<'\n';
    std::string op;
    size_t requests=0;
    while (std::cin>>op) {
        if (++requests>8192 || op.size()!=2 || op[0]<'0' || op[0]>'3' || op[1]<'0' || op[1]>'2')
            return 12;
        for (auto& [stage,c]:captured) {
            if (stage!=unsigned(op[0]-'0')) continue;
            auto slot=std::array{&c.OnEnter,&c.OnUpdate,&c.OnExit}[op[1]-'0'];
            // RED4ext macOS 0.3.0 StateSystem::Run removes only completed slots.
            if (*slot && (*slot)(nullptr) && consume) *slot=nullptr;
        }
    }
    return 0;
}
