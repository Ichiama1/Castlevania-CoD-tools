#pragma once
// Win64 subset used by the freestanding port compiler.
struct CdApiFindData {
    uint32_t attributes, creation[2], access[2], modified[2], sizeHigh, sizeLow, reserved[2];
    wchar_t name[260], alternate[14];
};
static_assert(sizeof(CdApiFindData) == 592);
extern "C" {
#define CDAPI_WIN __declspec(dllimport) __stdcall
CDAPI_WIN uint32_t GetModuleFileNameW(void*, wchar_t*, uint32_t);
CDAPI_WIN uint32_t GetCurrentThreadId();
CDAPI_WIN uint32_t GetLastError();
CDAPI_WIN uint32_t GetFileAttributesW(const wchar_t*);
CDAPI_WIN int CreateDirectoryW(const wchar_t*, void*);
CDAPI_WIN void* FindFirstFileW(const wchar_t*, CdApiFindData*);
CDAPI_WIN int FindNextFileW(void*, CdApiFindData*);
CDAPI_WIN int FindClose(void*);
CDAPI_WIN void* LoadLibraryExW(const wchar_t*,void*,uint32_t);
CDAPI_WIN void* GetProcAddress(void*, const char*);
CDAPI_WIN int FreeLibrary(void*);
CDAPI_WIN void* CreateFileW(const wchar_t*,uint32_t,uint32_t,void*,uint32_t,uint32_t,void*);
CDAPI_WIN int GetFileSizeEx(void*, int64_t*);
CDAPI_WIN int ReadFile(void*,void*,uint32_t,uint32_t*,void*);
CDAPI_WIN int WriteFile(void*,const void*,uint32_t,uint32_t*,void*);
CDAPI_WIN int CloseHandle(void*);
CDAPI_WIN int FlushFileBuffers(void*);
CDAPI_WIN int MoveFileExW(const wchar_t*,const wchar_t*,uint32_t);
CDAPI_WIN int DeleteFileW(const wchar_t*);
CDAPI_WIN uint32_t GetTempFileNameW(const wchar_t*,const wchar_t*,uint32_t,wchar_t*);
CDAPI_WIN void OutputDebugStringA(const char*);
#undef CDAPI_WIN
}
