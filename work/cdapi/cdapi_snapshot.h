#include "cdapi.h"

#ifndef CDAPI_DEBUG_OUTPUT
extern "C" __declspec(dllimport) void __stdcall OutputDebugStringA(const char*);
#define CDAPI_DEBUG_OUTPUT OutputDebugStringA
#endif

static_assert(sizeof(CdApiSnapshotV1) == 1132);

namespace {
CdApiSnapshotV1 cdapiSnapshot{};
uint32_t cdapiSnapshotLock = 0;

bool TryLockCdApi() {
    return !__atomic_exchange_n(&cdapiSnapshotLock, 1u, __ATOMIC_ACQUIRE);
}

void UnlockCdApi() {
    __atomic_store_n(&cdapiSnapshotLock, 0u, __ATOMIC_RELEASE);
}

void PublishCdApiSnapshot(CdApiSnapshotV1& snapshot) {
    if (!TryLockCdApi()) return;
    snapshot.struct_size = sizeof(snapshot);
    snapshot.abi_version = CDAPI_ABI_V1;
    snapshot.revision = cdapiSnapshot.revision + 1u;
    cdapiSnapshot = snapshot;
    UnlockCdApi();
}
}

extern "C" __declspec(dllexport) uint32_t CdApiGetAbiVersion() {
    return CDAPI_ABI_V1;
}

extern "C" __declspec(dllexport) uint32_t CdApiReadSnapshotV1(CdApiSnapshotV1* output, uint32_t size) {
    if (!output || size != sizeof(*output)) return CDAPI_INVALID_ARGUMENT;
    if (!TryLockCdApi()) return CDAPI_BUSY;
    const bool ready = cdapiSnapshot.struct_size != 0;
    if (ready) *output = cdapiSnapshot;
    UnlockCdApi();
    return ready ? CDAPI_OK : CDAPI_NOT_READY;
}

extern "C" __declspec(dllexport) uint32_t CdApiLogV1(uint32_t level, const char* message, uint32_t length) {
    if (level > CDAPI_LOG_ERROR || !message || !length || length > 512) return CDAPI_INVALID_ARGUMENT;
    const char* prefixes[] = {"[CDAPI INFO] ", "[CDAPI WARN] ", "[CDAPI ERROR] "};
    char line[544];
    unsigned end = 0;
    for (const char* p = prefixes[level]; *p; ++p) line[end++] = *p;
    for (unsigned i = 0; i < length; ++i) {
        if (!message[i]) return CDAPI_INVALID_ARGUMENT;
        line[end++] = message[i] == '\r' || message[i] == '\n' ? ' ' : message[i];
    }
    line[end++] = '\n';
    line[end] = 0;
    CDAPI_DEBUG_OUTPUT(line);
    return CDAPI_OK;
}
