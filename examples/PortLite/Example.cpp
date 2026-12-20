// Offline preview fixture. Select this folder in the Mac ports panel.
#include <Windows.h>

int main() {
    DWORD pixelCount = 54;
    Sleep(27);
    auto parentPid = GetCurrentProcessId();
    return pixelCount > 0 && parentPid > 0 ? 0 : 1;
}
