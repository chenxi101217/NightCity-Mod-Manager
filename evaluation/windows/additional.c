/* Separate five-case runner. Keep the build 40 observation host unchanged. */
#define mainCRTStartup originalFixture
#include "fixture.c"
#undef mainCRTStartup
#define CACHE ROOT L"r6\\cache\\"
#define OTHER ROOT L"red4ext\\plugins\\other\\"

void mainCRTStartup(void) {
    if (!SetCurrentDirectoryW(ROOT L"bin\\x64")) ExitProcess(32);
    transcript = CreateFileW(ROOT L"events.txt", 0x40000000u, 0, 0, 1, 0x80, 0);
    if (transcript == (HANDLE)-1 || !EXISTS(L"run.fixture")) ExitProcess(40);
    OUT("HOST\n");
    dll = LoadLibraryW(PLUGIN L"input_loader.dll");
    if (!dll) ExitProcess(33);
    SupportsFn supports = (SupportsFn)GetProcAddress(dll, "Supports");
    MainFn entry = (MainFn)GetProcAddress(dll, "Main");
    AddFn add = (AddFn)GetProcAddress(dll, "Add");
    if (!supports || supports()!=0 || !entry || !add || !GetProcAddress(dll, "Query")) ExitProcess(34);
    OUT("API 0\n");
    Registry registry = {capture};
    SDK sdk = {0, 0, 0, &registry, 0};
    if (!entry(dll, 0, &sdk) || registrations != 1) ExitProcess(35);
    OUT("LOADED\n");
    if (EXISTS(L"peer.fixture")) {
        HANDLE peer = LoadLibraryW(OTHER L"Peer.dll");
        if (!peer || peer == dll || !GetProcAddress(peer, "FixtureIdentity")) ExitProcess(51);
        if (EXISTS(L"parent.fixture")) {
            add(peer, L"../extra.xml");
            OUT("PEER_PARENT\n");
        } else {
            add(peer, L"extra.xml");
            OUT("PEER_RELATIVE\n");
        }
        if (!FreeLibrary(peer)) ExitProcess(52);
    }
    if (EXISTS(L"old.fixture")) {
        if (!CopyFileW(CACHE L"inputContexts.xml", ROOT L"before-context.xml", 1) ||
            !CopyFileW(CACHE L"inputUserMappings.xml", ROOT L"before-map.xml", 1)) ExitProcess(53);
        OUT("OLD_PRESENT\n");
    } else if (EXISTS(L"r6\\cache\\inputContexts.xml") || EXISTS(L"r6\\cache\\inputUserMappings.xml"))
        ExitProcess(37);
    if (!EXISTS(L"r6\\cache")) OUT("NO_DIRECTORY\n");
    OUT("PRE_EXIT\n");
    const BOOL8 completed = state.exit(0);
    if (!completed || registrations != 1) ExitProcess(38);
    OUT("DONE\n");
    if (EXISTS(L"mutated.xml")) {
        if (!CopyFileW(CACHE L"inputContexts.xml", ROOT L"first-context.xml", 1) ||
            !CopyFileW(CACHE L"inputUserMappings.xml", ROOT L"first-map.xml", 1) ||
            !CopyFileW(ROOT L"mutated.xml", ROOT L"r6\\input\\edit.xml", 0)) ExitProcess(54);
        /* The fixture models loader removal. The plugin supplies the completion bit. */
        if (completed) state.exit = 0;
        if (state.exit) ExitProcess(55);
        OUT("COMPLETION_CONSUMED\n");
    }
    if (!entry(dll, 1, &sdk) || !FreeLibrary(dll)) ExitProcess(39);
    OUT("UNLOADED\n");
    ExitProcess(0);
}
