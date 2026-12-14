#include "cdapi.h"

namespace {
constexpr unsigned kArenaHistory = 16;
CdApiArenaEventV1 arenaHistory[kArenaHistory]{};
uint32_t arenaSequence = 0, arenaLock = 0;

bool PublishCdApiArenaEvent(uint32_t kind, int32_t map, int32_t room, uint32_t boss) {
    if (__atomic_exchange_n(&arenaLock, 1u, __ATOMIC_ACQUIRE)) return false;
    const auto sequence = ++arenaSequence;
    arenaHistory[(sequence-1) % kArenaHistory] = {sequence, kind, map, room, boss};
    __atomic_store_n(&arenaLock, 0u, __ATOMIC_RELEASE);
    return true;
}
}

extern "C" __declspec(dllexport) uint32_t CdApiReadArenaEventV1(
    uint32_t after, CdApiArenaEventV1* output, uint32_t size) {
    if (!output || size != sizeof(*output)) return CDAPI_INVALID_ARGUMENT;
    if (__atomic_exchange_n(&arenaLock, 1u, __ATOMIC_ACQUIRE)) return CDAPI_BUSY;
    const bool available = after < arenaSequence;
    if (available) {
        const auto oldest = arenaSequence > kArenaHistory ? arenaSequence-kArenaHistory+1 : 1;
        const auto next = after+1 < oldest ? oldest : after+1;
        *output = arenaHistory[(next-1) % kArenaHistory];
    }
    __atomic_store_n(&arenaLock, 0u, __ATOMIC_RELEASE);
    return available ? CDAPI_OK : CDAPI_NOT_FOUND;
}
