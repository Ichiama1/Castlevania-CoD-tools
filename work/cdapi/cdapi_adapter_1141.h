#define CDAPI_FREESTANDING
#include "cdapi_snapshot.h"
#include "cdapi_content_ids.h"
#include "cdapi_arena_events.h"
#include "cdapi_devils_1141.h"
#undef CDAPI_FREESTANDING
#ifdef CDAPI_EXTENSIONS
#include "cdapi_gameplay_1141.h"
#include "cdapi_encounters_1141.h"
void CdApiExtensionsFrame(const CdApiSnapshotV1&,X86Context&,uint8_t*);
void CdApiBindGameplay(X86Context* ctx,uint8_t* base,bool active) {
    gameplayCtx=ctx; gameplayBase=base; playingNow=active;
}
#endif

extern "C" {
__declspec(dllimport) void* __stdcall CreateFileW(const wchar_t*, uint32_t, uint32_t, void*, uint32_t, uint32_t, void*);
__declspec(dllimport) int __stdcall CloseHandle(void*);
__declspec(dllimport) uint32_t __stdcall GetEnvironmentVariableW(const wchar_t*, wchar_t*, uint32_t);
__declspec(dllimport) int __stdcall WriteFile(void*, const void*, uint32_t, uint32_t*, void*);
__declspec(dllimport) int __stdcall MoveFileExW(const wchar_t*, const wchar_t*, uint32_t);
}

namespace {
void WriteCdApiCapture(const wchar_t* temporary, const wchar_t* path, const void* data, uint32_t size) {
    auto* file = CreateFileW(temporary, 0x40000000u, 0, nullptr, 2, 0x80, nullptr);
    if (file == reinterpret_cast<void*>(~uintptr_t(0))) return;
    uint32_t written = 0;
    const bool ok = WriteFile(file, data, size, &written, nullptr);
    CloseHandle(file);
    if (ok && written == size) MoveFileExW(temporary, path, 1);
}

// Diagnostic capture is opt-in. It reads the same public API as an in-process consumer.
void CaptureCdApiSnapshot() {
    static int enabled = -1;
    if (enabled < 0) {
        wchar_t value[2]{};
        enabled = GetEnvironmentVariableW(L"CDAPI_CAPTURE", value, 2) == 1 && value[0] == L'1';
    }
    static unsigned ticks = 0;
    if (!enabled || ++ticks % 30u) return;
    CdApiSnapshotV1 snapshot;
    if (CdApiReadSnapshotV1(&snapshot, sizeof(snapshot)) != CDAPI_OK) return;
    WriteCdApiCapture(L"cdapi-snapshot-v1.tmp", L"cdapi-snapshot-v1.bin", &snapshot, sizeof(snapshot));
    static CdApiDevilRosterV1 roster;
    if (CdApiReadDevilRosterV1(&roster, sizeof(roster)) == CDAPI_OK) {
        WriteCdApiCapture(L"cdapi-devils.tmp", L"cdapi-devils.bin", &roster, sizeof(roster));
        static CdApiDevilEventV1 events[kDevilEventCapacity];
        unsigned count=0;
        uint32_t cursor=0;
        while (count<kDevilEventCapacity &&
               CdApiReadDevilEventV1(cursor, &events[count], sizeof(events[count])) == CDAPI_OK)
            cursor=events[count++].sequence;
        WriteCdApiCapture(L"cdapi-devil-events.tmp", L"cdapi-devil-events.bin", events, count*sizeof(*events));
    }

    static bool capturedSkills = false;
    if (!capturedSkills) {
        static CdApiDevilSkillV1 skills[kDevilSkillTableCapacity];
        unsigned count = 0;
        for (unsigned skill = 1; skill < kDevilSkillTableCapacity; ++skill) {
            if (CdApiReadDevilSkillV1(skill, &skills[count], sizeof(*skills)) == CDAPI_OK) ++count;
        }
        if (count) {
            WriteCdApiCapture(L"cdapi-devil-skills.tmp", L"cdapi-devil-skills.bin", skills, count*sizeof(*skills));
            static CdApiDevilEvolutionRuleV1 routes[kDevilFormCapacity*kDevilRuleCapacity];
            unsigned routeCount=0;
            for (unsigned form=1; form<kDevilFormCapacity; ++form) {
                for (unsigned i=0; i<kDevilRuleCapacity; ++i) {
                    if (CdApiReadDevilEvolutionRuleV1(form,i,&routes[routeCount],sizeof(*routes))!=CDAPI_OK) break;
                    ++routeCount;
                }
            }
            WriteCdApiCapture(L"cdapi-devil-evolution.tmp", L"cdapi-devil-evolution.bin",
                              routes, routeCount*sizeof(*routes));
            capturedSkills = true;
        }
    }

    struct IdentityCapture {
        uint32_t nativeId;
        CdApiContentIdV1 id;
    };
    static_assert(sizeof(IdentityCapture) == 68);
    IdentityCapture ids[CDAPI_CATALOG_CAPACITY_V1];
    unsigned count = 0;
    for (unsigned i = 0; i < snapshot.catalog_count; ++i) {
        const uint32_t item = snapshot.custom_weapons[i].item_id;
        CdApiContentIdV1 id;
        if (CdApiReadContentIdV1(CDAPI_CONTENT_WEAPON, item, &id) != CDAPI_OK) continue;
        uint32_t resolved = 0;
        const auto length = cdapi_detail::IdLength(id.value);
        if (CdApiResolveContentIdV1(CDAPI_CONTENT_WEAPON, id.value, length, &resolved) == CDAPI_OK &&
            resolved == item)
            ids[count++] = {item, id};
    }
    WriteCdApiCapture(L"cdapi-content-v1.tmp", L"cdapi-content-v1.bin", ids, count * sizeof(*ids));
}

void ReadCdApiPlayer(uint8_t* base, CdApiSnapshotV1& snapshot) {
    const auto scene = X86_MEM32(0xB23410);
    if (scene & 0x8000) snapshot.flags |= CDAPI_LOADING;
    if (scene & 0x20000) snapshot.flags |= CDAPI_CUTSCENE;
    if (X86_MEM32(0xB25518)) snapshot.flags |= CDAPI_MENU_OPEN;
    snapshot.map_id = int8_t(X86_MEM8(0xB234F4));
    snapshot.room_id = int8_t(X86_MEM8(0xB234F5));
    const auto player = X86_MEM32(0xB41394);
    if ((snapshot.flags & CDAPI_LOADING) || player < 0x10000 ||
        (X86_MEM8(player+0xEE) & 0x18) != 0x18) return;
    const auto index = int16_t(X86_MEM16(player+0x144));
    if (index < 0 || index >= 128 || X86_MEM16(player+0x146+index*2) != 2) return;
    snapshot.flags |= CDAPI_PLAYER_ACTIVE;
    snapshot.equipped_weapon_id = X86_MEM32(0xB2CD64);
    constexpr uint32_t attributes = 0xB2CCC0;
    snapshot.hp = int32_t(X86_MEM32(attributes+6*4));
    snapshot.max_hp = int32_t(X86_MEM32(attributes+5*4));
    snapshot.mp = int32_t(X86_MEM32(attributes+32*4));
    snapshot.max_mp = int32_t(X86_MEM32(attributes+31*4));
    snapshot.experience = int32_t(X86_MEM32(attributes+3*4));
    snapshot.gold = int32_t(X86_MEM32(0xB35204));
    const auto actor = X86_MEM32(player);
    if (actor < 128) {
        const auto record = 0xB4129Cu + actor*0x1210u;
        const float x = X86_MEMF32(record+0x10), y = X86_MEMF32(record+0x14);
        const float z = X86_MEMF32(record+0x18), yaw = X86_MEMF32(record+0x2C);
        if (__builtin_isfinite(x) && __builtin_isfinite(y) &&
            __builtin_isfinite(z) && __builtin_isfinite(yaw)) {
            snapshot.flags |= CDAPI_PLAYER_POSITION_VALID;
            snapshot.x = x; snapshot.y = y; snapshot.z = z; snapshot.yaw = yaw;
        }
    }
    constexpr uint32_t weaponInventory = 0xB2A350;
    constexpr unsigned weaponInventorySlots = 0x15C / 4;
    static_assert(weaponInventorySlots <= CDAPI_BAG_CAPACITY_V1);
    for (unsigned i = 0; i < weaponInventorySlots; ++i) {
        const auto slot = weaponInventory+i*4;
        const auto item = X86_MEM16(slot), quantity = X86_MEM16(slot+2);
        if (item && quantity) snapshot.weapon_bag[snapshot.bag_count++] = {item, quantity};
    }
}

void PublishCdApiFrame(uint8_t* base, void (*fillCatalog)(CdApiSnapshotV1&) = nullptr, X86Context* gameCtx = nullptr) {
    CdApiSnapshotV1 snapshot{};
    ReadCdApiPlayer(base, snapshot);
    PublishCdApiDevils1141(base, snapshot.flags);
    if (fillCatalog) fillCatalog(snapshot);
    PublishCdApiSnapshot(snapshot);
#ifdef CDAPI_EXTENSIONS
    if (gameCtx) UpdateCdApiBossArena1141(*gameCtx,base);
    if (gameCtx && snapshot.revision) CdApiExtensionsFrame(snapshot,*gameCtx,base);
#endif
    CaptureCdApiSnapshot();
}
}
