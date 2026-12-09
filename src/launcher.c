#include <windows.h>
#include <stdio.h>
#include <string.h>

static int file_exists(const char *p) {
    return GetFileAttributesA(p) != INVALID_FILE_ATTRIBUTES;
}

int WINAPI WinMain(HINSTANCE hInst, HINSTANCE hPrev, LPSTR lpCmdLine, int nShow) {
    char dir[MAX_PATH];
    GetModuleFileNameA(NULL, dir, MAX_PATH);
    char *p = strrchr(dir, '\\');
    if (p) *p = '\0'; else strcpy(dir, ".");

    char py[MAX_PATH * 2], script[MAX_PATH * 2];
    snprintf(py, sizeof(py), "%s\\runtime\\pythonw.exe", dir);
    snprintf(script, sizeof(script), "%s\\gui.pyw", dir);

    if (!file_exists(script)) {
        MessageBoxW(NULL, L"找不到 gui.pyw。\n请确认整个文件夹完整解压，不要单独移动 exe。",
                    L"标准影票", MB_ICONERROR);
        return 1;
    }

    HINSTANCE r;
    if (file_exists(py)) {
        r = ShellExecuteA(NULL, "open", py, script, dir, SW_SHOWNORMAL);
    } else {
        r = ShellExecuteA(NULL, "open", "pythonw.exe", script, dir, SW_SHOWNORMAL);
    }
    if ((INT_PTR)r <= 32) {
        MessageBoxW(NULL, L"启动失败：找不到 runtime\\pythonw.exe。\n请确认整个文件夹完整解压。",
                    L"标准影票", MB_ICONERROR);
        return 2;
    }
    return 0;
}
