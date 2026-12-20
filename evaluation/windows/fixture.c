/* Offline test fixture for the pinned holdout. No game or arbitrary inputs.
   Reproduce the public RED4ext v1 callback ABI for a Windows console test. */
typedef unsigned long DWORD;
typedef unsigned short WCHAR;
typedef void *HANDLE;
typedef _Bool BOOL8;
typedef BOOL8 (*Callback)(void *);
typedef struct { Callback enter, update, exit; } State;
typedef struct { BOOL8 (*add)(HANDLE, unsigned, const State *); } Registry;
typedef struct { void *runtime, *logger, *hooking; Registry *states; void *scripts; } SDK;
typedef BOOL8 (*MainFn)(HANDLE, unsigned char, const SDK *);
typedef unsigned (*SupportsFn)(void);
typedef void (*AddFn)(HANDLE, const WCHAR *);
_Static_assert(sizeof(void *) == 8 && sizeof(State) == 24 && sizeof(SDK) == 40, "Win64 only");
__declspec(dllimport) HANDLE CreateFileW(const WCHAR *, DWORD, DWORD, void *, DWORD, DWORD, HANDLE);
__declspec(dllimport) int WriteFile(HANDLE, const void *, DWORD, DWORD *, void *);
__declspec(dllimport) __declspec(noreturn) void ExitProcess(unsigned);
__declspec(dllimport) HANDLE LoadLibraryW(const WCHAR *);
__declspec(dllimport) void *GetProcAddress(HANDLE, const char *);
__declspec(dllimport) int FreeLibrary(HANDLE);
__declspec(dllimport) DWORD GetFileAttributesW(const WCHAR *);
__declspec(dllimport) int CopyFileW(const WCHAR *, const WCHAR *, int);
__declspec(dllimport) int SetCurrentDirectoryW(const WCHAR *);
#define ROOT L"C:\\NCTrial\\"
#define PLUGIN ROOT L"red4ext\\plugins\\input_loader\\"
#define EXISTS(name) (GetFileAttributesW(ROOT name) != 0xffffffffu)
#define OUT(s) emit(s, sizeof(s) - 1)
static HANDLE dll, transcript;
static State state;
static unsigned registrations;
static void emit(const char *s, DWORD len) {
    DWORD written = 0;
    if (!WriteFile(transcript, s, len, &written, 0) || written != len) ExitProcess(30);
}
static BOOL8 capture(HANDLE owner, unsigned phase, const State *cb) {
    ++registrations;
    if (owner != dll || !cb || phase != 0 || cb->enter || cb->update || !cb->exit) ExitProcess(31);
    state = *cb;
    OUT("REG 0 001\n");
    return 1;
}
void mainCRTStartup(void) {
    if (!SetCurrentDirectoryW(ROOT L"bin\\x64")) ExitProcess(32);
    transcript = CreateFileW(ROOT L"events.txt", 0x40000000u, 0, 0, 1, 0x80, 0);
    if (transcript == (HANDLE)-1) ExitProcess(40);
    OUT("HOST\n");
    if (!EXISTS(L"run.fixture")) ExitProcess(0);
    dll = LoadLibraryW(PLUGIN L"input_loader.dll");
    if (!dll) ExitProcess(33);
    SupportsFn supports = (SupportsFn)GetProcAddress(dll, "Supports");
    MainFn entry = (MainFn)GetProcAddress(dll, "Main");
    AddFn add = (AddFn)GetProcAddress(dll, "Add");
    if (!supports || !entry || !add || !GetProcAddress(dll, "Query")) ExitProcess(34);
    const unsigned api = supports();
    if (api == 0) OUT("API 0\n");
    else if (api == 1) OUT("API 1\n");
    else ExitProcess(41);
    Registry registry = {capture};
    SDK sdk = {0, 0, 0, &registry, 0};
    if (!entry(dll, 0, &sdk) || registrations != 1) ExitProcess(35);
    OUT("LOADED\n");
    if (EXISTS(L"late.xml") && !CopyFileW(ROOT L"late.xml", ROOT L"r6\\config\\inputUserMappings.xml", 0))
        ExitProcess(36);
    if (EXISTS(L"extra.xml")) add(dll, ROOT L"extra.xml");
    if (EXISTS(L"red4ext\\plugins\\input_loader\\extra.xml")) add(dll, L"extra.xml");
    if (EXISTS(L"r6\\cache\\inputContexts.xml") || EXISTS(L"r6\\cache\\inputUserMappings.xml"))
        ExitProcess(37);
    OUT("PRE_EXIT\n");
    if (!state.exit(0) || registrations != 1) ExitProcess(38);
    OUT("DONE\n");
    if (!entry(dll, 1, &sdk) || !FreeLibrary(dll)) ExitProcess(39);
    OUT("UNLOADED\n");
    ExitProcess(0);
}
