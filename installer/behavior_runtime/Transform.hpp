#pragma once
// Declarative XML operators for managed trials and standalone ports. No paths from the
// model are opened unless bound to an allowlisted literal in the input DLL.
#include <RED4ext/Api/ApiVersion.hpp>
#include <RED4ext/Api/v1/EMainReason.hpp>
#include <RED4ext/Api/v1/PluginInfo.hpp>
#include <RED4ext/Api/v1/Runtime.hpp>
#include "Registration.hpp"
#include <RED4ext/Api/v1/Version.hpp>
#include <RED4ext/Common.hpp>
#include <libxml/parser.h>
#include <libxml/tree.h>
#include <algorithm>
#include <dlfcn.h>
#include <unistd.h>
#include <CommonCrypto/CommonDigest.h>
#include <sys/xattr.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <mach-o/dyld.h>
#include <sstream>
#include <map>
#include <cstdlib>
#include <filesystem>
#include <memory>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace nc {
namespace fs = std::filesystem;
namespace api = RED4ext::v1;
using Doc = std::unique_ptr<xmlDoc, decltype(&xmlFreeDoc)>;
enum class Action { ignore, replace, append, append_children };
struct Route {
    std::vector<std::string> sources;
    std::string destination;
    std::vector<std::string> tags;
};
struct Plan {
    unsigned stage, event;
    std::string directory, extension;
    bool recursive, dynamicFirst;
    std::string root, identity, option;
    Action duplicate, enabled;
    std::vector<Route> routes;
};
const Plan& plan();
static std::vector<Doc> docs;
static std::vector<fs::path> extras;
static fs::path base;
// The macOS loader passes the handle returned by dlopen. Resolve a symbol
// from that module, never the process executable or the working directory.
static fs::path moduleFile(api::PluginHandle module) {
    if (!module) return {};
    auto query=dlsym(module,"Query");
    Dl_info info{};
    if (!query || !dladdr(query,&info) || !info.dli_fname) return {};
    auto path=fs::path(info.dli_fname);
    if (!path.is_absolute() || fs::is_symlink(path) || !fs::is_regular_file(path)) return {};
    return fs::canonical(path);
}
static fs::path moduleRoot(const fs::path& file) {
    for (auto dir=file.parent_path(); !dir.empty() && dir!=dir.root_path(); dir=dir.parent_path()) {
        if (dir.filename()=="plugins" && dir.parent_path().filename()=="red4ext")
            return dir.parent_path().parent_path();
    }
    return {};
}
static bool safe(const fs::path& p) {
    auto rel = fs::weakly_canonical(p).lexically_relative(base);
    if (rel.empty() || rel.is_absolute() || rel.begin()->string()=="..") return false;
    fs::path prefix = base;
    for (const auto& part: p.lexically_relative(base)) {
        if (part=="..") return false;
        prefix /= part;
        if (fs::is_symlink(prefix)) return false;
    }
    return true;
}
static Doc read(const fs::path& p) {
    if (!safe(p) || !fs::is_regular_file(p) || fs::file_size(p)>8*1024*1024)
        return Doc(nullptr,xmlFreeDoc);
    std::ifstream stream(p,std::ios::binary);
    std::string data((std::istreambuf_iterator<char>(stream)),std::istreambuf_iterator<char>());
    if (data.find('\0')!=std::string::npos || data.find("<!DOCTYPE")!=std::string::npos ||
        data.find("<!ENTITY")!=std::string::npos) return Doc(nullptr,xmlFreeDoc);
    Doc d(xmlReadMemory(data.data(),int(data.size()),nullptr,"UTF-8",
                        XML_PARSE_NONET|XML_PARSE_NOBLANKS|XML_PARSE_NOERROR|XML_PARSE_NOWARNING),xmlFreeDoc);
    if (d && (d->intSubset || d->extSubset || !xmlDocGetRootElement(d.get()) ||
              !xmlStrEqual(xmlDocGetRootElement(d.get())->name,BAD_CAST plan().root.c_str()))) d.reset();
    return d;
}
static std::string attribute(xmlNodePtr n, const std::string& name) {
    xmlChar* v = xmlGetProp(n,BAD_CAST name.c_str());
    std::string out = v ? reinterpret_cast<const char*>(v) : "";
    xmlFree(v);
    return out;
}
static void transform(const fs::path& p) {
    auto src = read(p);
    if (!src) return;
    for (auto n = xmlDocGetRootElement(src.get())->children; n; n=n->next) {
        if (n->type!=XML_ELEMENT_NODE) continue;
        for (size_t i=0; i<docs.size(); ++i) {
            const auto& tags = plan().routes[i].tags;
            if (std::find(tags.begin(),tags.end(),reinterpret_cast<const char*>(n->name))==tags.end()) continue;
            auto doc = docs[i].get();
            auto parent = xmlDocGetRootElement(doc);
            auto old = parent->children;
            for (;old;old=old->next) {
                if (old->type==XML_ELEMENT_NODE && xmlStrEqual(old->name,n->name) &&
                    attribute(old,plan().identity)==attribute(n,plan().identity)) break;
            }
            auto v = attribute(n,plan().option);
            bool enabled = v=="1" || v=="true" || v=="yes";
            auto op = old ? (enabled ? plan().enabled : plan().duplicate) : Action::append;
            if (op==Action::replace) { xmlUnlinkNode(old); xmlFreeNode(old); }
            if (op==Action::replace || op==Action::append) xmlAddChild(parent,xmlDocCopyNode(n,doc,1));
            if (op==Action::append_children)
                for (auto c=n->children;c;c=c->next) xmlAddChild(old,xmlDocCopyNode(c,doc,1));
            break;
        }
    }
}
static std::map<std::string,std::string> baseline;
static std::string transaction;
static constexpr auto receipt="io.nightcity.cache-write.v1";
static std::string attr(const fs::path& file,const char* name) {
    char value[1024];
    const auto n=getxattr(file.c_str(),name,value,sizeof(value),0,XATTR_NOFOLLOW);
    return n>0 ? std::string(value,n) : "";
}
static std::string fingerprint(const void* bytes,size_t n) {
    unsigned char hash[CC_SHA256_DIGEST_LENGTH];
    CC_SHA256(bytes,static_cast<CC_LONG>(n),hash);
    std::string result;
    constexpr auto hex="0123456789abcdef";
    for (auto c:hash) {result+=hex[c>>4];result+=hex[c&15];}
    return result;
}
static fs::path installedModule;
static std::string binding;
static bool exactHex(const std::string& value,size_t n) {
    return value.size()==n && value.find_first_not_of("0123456789abcdef")==std::string::npos;
}
static std::string identity(const fs::path& path) {
    struct stat info{};
    if (lstat(path.c_str(),&info)!=0 || S_ISLNK(info.st_mode)) return {};
    return std::to_string(info.st_dev)+":"+std::to_string(info.st_ino);
}
struct InstallLock {
    int fd=-1;
    InstallLock() {
#ifdef NC_MANUAL_PORT
        const auto path=installedModule;
#else
        const auto path=base/".cp2077-mod-installer"/"lock";
#endif
        if (!safe(path) || !fs::is_regular_file(path)) return;
        int handle=open(path.c_str(),O_RDONLY|O_CLOEXEC|O_NOFOLLOW);
        if (handle<0) return;
        if (flock(handle,LOCK_EX|LOCK_NB)==0) fd=handle;
        else close(handle);
    }
    InstallLock(const InstallLock&)=delete;
    ~InstallLock() {if (fd>=0) close(fd);}
};
static bool matches(const fs::path& file,const std::string& expected) {
    if (!safe(file) || !exactHex(expected,64) || !fs::is_regular_file(file)) return false;
    const auto size=fs::file_size(file);
    if (!size || size>8*1024*1024) return false;
    std::ifstream input(file,std::ios::binary);
    std::string bytes(size,'\0');
    return input.read(bytes.data(),size) && input.peek()==std::char_traits<char>::eof() &&
           fingerprint(bytes.data(),bytes.size())==expected;
}
static std::string logPath() {
    return "red4ext/logs/"+installedModule.stem().string()+".log";
}
#ifdef NC_MANUAL_PORT
// Standalone builds use a fixed layout. They never interpret manager receipts.
// Only the two generated caches and the module's own status log are writable.
static bool authorize() {
    const auto owner=fs::path("red4ext/plugins")/NC_MANUAL_PORT/(std::string(NC_MANUAL_PORT)+".dylib");
    return installedModule==base/owner && safe(installedModule) &&
           plan().directory=="r6/input" && plan().routes.size()==2 &&
           baseline.contains("r6/cache/inputContexts.xml") &&
           baseline.contains("r6/cache/inputUserMappings.xml") &&
           baseline.contains(logPath()) && baseline.size()==3;
}
static bool manualBaseline() {
    baseline.clear();
    for (const auto& path: {std::string("r6/cache/inputContexts.xml"),
                            std::string("r6/cache/inputUserMappings.xml"),logPath()}) {
        const auto dest=base/path;
        if (!safe(dest)) return false;
        if (!fs::exists(dest)) {baseline[path]="-"; continue;}
        if (!fs::is_regular_file(dest) || fs::hard_link_count(dest)!=1 || fs::file_size(dest)>8*1024*1024)
            return false;
        std::ifstream input(dest,std::ios::binary);
        if (!input) return false;
        std::string bytes((std::istreambuf_iterator<char>(input)),std::istreambuf_iterator<char>());
        if (input.bad() || fs::file_size(dest)!=bytes.size()) return false;
        baseline[path]=fingerprint(bytes.data(),bytes.size());
    }
    return authorize();
}
#else
static bool authorize() {
    if (binding.empty() || attr(installedModule,"io.nightcity.cache-plan.v2")!=binding ||
        binding.back()!='\n' || binding.find('\0')!=std::string::npos) return false;
    baseline.clear();
    std::istringstream input(binding);
    std::string rootId,hostId,host,owner,libraryHash,journalHash;
    if (!std::getline(input,transaction) || !exactHex(transaction,32) ||
        !std::getline(input,rootId) || rootId.empty() || rootId!=identity(base) ||
        !std::getline(input,hostId) || hostId.empty() || !std::getline(input,host) ||
        !std::getline(input,owner) || !std::getline(input,libraryHash) ||
        !std::getline(input,journalHash)) return false;
    char exec[PATH_MAX];
    uint32_t length=sizeof(exec);
    if (_NSGetExecutablePath(exec,&length)!=0) return false;
    auto executable=fs::canonical(exec);
    if (!safe(executable) || executable.lexically_relative(base).string()!=host ||
        identity(executable)!=hostId || installedModule.lexically_relative(base).string()!=owner ||
        !matches(installedModule,libraryHash) ||
        !matches(base/".cp2077-mod-installer"/transaction/"journal.json",journalHash)) return false;
    std::string line;
    while (std::getline(input,line)) {
        auto sep=line.find('\t');
        if (sep==std::string::npos) return false;
        const auto hash=line.substr(sep+1);
        if ((hash!="-" && !exactHex(hash,64)) || !baseline.emplace(line.substr(0,sep),hash).second)
            return false;
    }
    if (baseline.size()!=plan().routes.size()+baseline.contains(logPath())) return false;
    for (const auto& route:plan().routes) if (!baseline.contains(route.destination)) return false;
    return true;
}
#endif
static bool writable(const fs::path& dest,const std::string& rel) {
    if (!safe(dest) || !baseline.contains(rel)) return false;
    if (!fs::exists(dest)) return baseline.at(rel)=="-";
    if (!fs::is_regular_file(dest) || fs::file_size(dest)>8*1024*1024) return false;
    std::ifstream input(dest,std::ios::binary);
    if (!input) return false;
    std::string data((std::istreambuf_iterator<char>(input)),std::istreambuf_iterator<char>());
    if (input.bad() || fs::file_size(dest)!=data.size()) return false;
    auto hash=fingerprint(data.data(),data.size());
#ifdef NC_MANUAL_PORT
    return fs::hard_link_count(dest)==1 && hash==baseline.at(rel);
#else
    return hash==baseline.at(rel) || attr(dest,receipt)==transaction+"|"+rel+"|"+hash;
#endif
}
static bool commitOutput(const fs::path& dest,const std::string& rel,const void* data,size_t length) {
    if (!data || !length || length>8*1024*1024 || !writable(dest,rel)) return false;
#ifndef NC_MANUAL_PORT
    const auto marker=transaction+"|"+rel+"|"+fingerprint(data,length);
#endif
    auto tmp=dest.string()+".XXXXXX";
    const int fd=mkstemp(tmp.data());
    if (fd<0) return false;
    bool written=write(fd,data,length)==static_cast<ssize_t>(length) &&
#ifndef NC_MANUAL_PORT
        fsetxattr(fd,receipt,marker.data(),marker.size(),0,0)==0 &&
#endif
        fsync(fd)==0;
    if (close(fd)==0 && written && writable(dest,rel) && rename(tmp.c_str(),dest.c_str())==0) {
#ifdef NC_MANUAL_PORT
        baseline[rel]=fingerprint(data,length);
#endif
        return true;
    }
    unlink(tmp.c_str());
    return false;
}
static bool save(xmlDocPtr doc,const fs::path& dest,const std::string& rel) {
    xmlChar *memory=nullptr;
    int length=0;
    xmlDocDumpFormatMemoryEnc(doc,&memory,&length,"UTF-8",1);
    std::unique_ptr<xmlChar,decltype(xmlFree)> owned(memory,xmlFree);
    return length>0 && commitOutput(dest,rel,memory,static_cast<size_t>(length));
}
// Keep the latest status
// bounded and omit paths, XML text, transaction identifiers and user names.
static bool statusLog(bool written) {
    auto rel=logPath();
    if (!baseline.contains(rel)) return true;
    auto path=base/rel;
    if (!safe(path)) return false;
    fs::create_directories(path.parent_path());
    std::string text="authorized\ncallback-registered\n";
    if (written) text+="cache-written "+std::to_string(plan().routes.size())+"\n";
    return commitOutput(path,rel,text.data(),text.size());
}
static bool dispatch(RED4ext::CGameApplication*) try {
    InstallLock lock;
    if (lock.fd<0 || !authorize()) return false;
    const auto& op=plan();
    fs::path dir = base/op.directory;
    if (!safe(dir) || docs.size()!=op.routes.size()) return false;
    fs::create_directories(dir);
    auto dynamic=[](){for(const auto& file:extras) transform(file);};
    if (op.dynamicFirst) dynamic();
    size_t count=0;
    auto visit=[&](const auto& range){
        for (const auto& f:range) {
            if (++count>2048) throw std::runtime_error("directory limit");
            if (f.path().extension()==op.extension) transform(f.path());
        }
    };
    if (op.recursive) visit(fs::recursive_directory_iterator(dir));
    else visit(fs::directory_iterator(dir));
    if (!op.dynamicFirst) dynamic();
#ifdef NC_MANUAL_PORT
    transform(installedModule.parent_path()/"LocalOverrides.xml");
#endif
    if (baseline.contains(logPath()) && !writable(base/logPath(),logPath())) return false;
    for (const auto& route:op.routes)
        if (!writable(base/route.destination,route.destination)) return false;
    for (size_t i=0;i<docs.size();++i) {
        auto dest=base/op.routes[i].destination;
        if (!safe(dest)) return false;
        fs::create_directories(dest.parent_path());
        if (!save(docs[i].get(),dest,op.routes[i].destination)) return false;
    }
    return statusLog(true);
} catch (...) {return false;}
static void enqueue(api::PluginHandle caller,const wchar_t* p) noexcept {
    try {
        if (!p || extras.size()>=256) return;
        fs::path file(p);
        if (file.is_relative()) {
            const auto module=moduleFile(caller);
            if (module.empty() || moduleRoot(module)!=base || !safe(module)) return;
            for (const auto& part:file) if (part=="..") return;
            file=module.parent_path()/file;
        }
        if (file.is_absolute() && safe(file)) extras.emplace_back(file);
    } catch (...) {}
}
}

RED4EXT_C_EXPORT uint32_t RED4EXT_CALL Supports() {return RED4EXT_API_VERSION_1;}
RED4EXT_C_EXPORT void RED4EXT_CALL Query(RED4ext::v1::PluginInfo* info) {
#ifdef NC_MANUAL_PORT
    info->name=L"Night City XML Input (experimental)";
#else
    info->name=L"Local behavior candidate";
#endif
    info->author=L"Night City Mod Manager contributors";
    info->version=RED4EXT_V1_SEMVER(0,1,0);
    info->runtime=RED4EXT_V1_RUNTIME_VERSION_INDEPENDENT;
    info->sdk=RED4EXT_V1_SDK_VERSION_CURRENT;
}
RED4EXT_C_EXPORT bool RED4EXT_CALL Main(RED4ext::v1::PluginHandle handle,
    RED4ext::v1::EMainReason reason,const RED4ext::v1::Sdk* sdk) try {
    using namespace nc;
    docs.clear();
    extras.clear();
    if (reason==api::EMainReason::Unload) return true;
    if (!sdk || !sdk->gameStates || !sdk->gameStates->Add) return false;
    installedModule=moduleFile(handle);
    base=moduleRoot(installedModule);
    if (base.empty() || !safe(installedModule)) return false;
    InstallLock lock;
    if (lock.fd<0) return false;
#ifdef NC_MANUAL_PORT
    if (!manualBaseline()) return false;
#else
    binding=attr(installedModule,"io.nightcity.cache-plan.v2");
    if (!authorize()) return false;
#endif
    for (const auto& route:plan().routes) {
        Doc d(nullptr,xmlFreeDoc);
        for (const auto& src:route.sources) if ((d=read(base/src))) break;
        if (!d) return false;
        docs.push_back(std::move(d));
    }
    if (plan().event>2) return false;
    if (baseline.contains(logPath()) && !writable(base/logPath(),logPath())) return false;
    Registration registration{plan().stage,{-1,-1,-1}};
    registration.slots[plan().event]=0;
    if (!registerEvents(handle,sdk,std::array{registration},std::array<Callback,1>{dispatch})) return false;
    // Once registered, the loader owns a callback into this image. A log I/O
    // failure must never turn successful registration into a failed load.
    try { (void)statusLog(false); } catch (...) {}
    return true;
} catch (...) {return false;}
