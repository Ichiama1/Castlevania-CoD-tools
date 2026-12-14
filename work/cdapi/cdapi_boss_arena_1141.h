X86_EXTERN_FUNC(__imp__sub_00307910);
X86_EXTERN_FUNC(__imp__sub_003079F0);

namespace {
struct CdApiBossArena1141 {
    uint32_t actor, bossId, ending, gauge;
    int32_t map, room, lastHp, maxHp;
    bool started;
};

CdApiBossArena1141 bossArena{};

void CaptureArena1141() {
    wchar_t value[2]{};
    if (GetEnvironmentVariableW(L"CDAPI_BAG_CAPTURE", value, 2) != 1 || value[0] != L'1') return;
    CdApiArenaEventV1 events[kArenaHistory]{};
    unsigned count=0;
    uint32_t cursor=0;
    while (count<kArenaHistory &&
           CdApiReadArenaEventV1(cursor, &events[count], sizeof(events[count])) == CDAPI_OK) {
        cursor = events[count++].sequence;
    }
    WriteCdApiCapture(L"cdapi-arena.tmp", L"cdapi-arena.bin", events, count*sizeof(*events));
}

void BeginCdApiBossArena1141(uint32_t actor, uint32_t id, int32_t map, int32_t room, int32_t hp) {
    if (!bossArena.actor && hp>0) bossArena = {actor, id, 0, 0, map, room, hp, hp, false};
}

void UpdateCdApiBossArena1141(X86Context& ctx, uint8_t* base) {
    if (!bossArena.actor) return;
    if (!bossArena.started) {
        if (!PublishCdApiArenaEvent(CDAPI_ARENA_STARTED, bossArena.map, bossArena.room, bossArena.bossId))
            return;
        bossArena.started = true;
        bossArena.gauge = CallBagNative(ctx, base, __imp__sub_00307910, bossArena.actor, bossArena.maxHp);
        CaptureArena1141();
    }
    if (!bossArena.ending) {
        const auto map = int8_t(X86_MEM8(0xB234F4)), room = int8_t(X86_MEM8(0xB234F5));
        if (map != bossArena.map || room != bossArena.room)
            bossArena.ending = CDAPI_ARENA_LEFT;
        else {
            const auto health = X86_MEMF32(bossArena.actor+0x1C);
            const int32_t hp = health > 0.f ? int32_t(health) : 0;
            const auto visibleHp = hp > bossArena.maxHp ? bossArena.maxHp : hp;
            if (bossArena.gauge && visibleHp != bossArena.lastHp)
                CallBagNative(ctx, base, __imp__sub_003079F0, bossArena.gauge, visibleHp);
            bossArena.lastHp = visibleHp;
            if (!hp) bossArena.ending = CDAPI_ARENA_BOSS_DEFEATED;
        }
    }
    if (bossArena.ending && PublishCdApiArenaEvent(
        bossArena.ending, bossArena.map, bossArena.room, bossArena.bossId)) {
        bossArena = {};
        CaptureArena1141();
    }
}
}

void CdApiBossRemoving1141(uint8_t* base, uint32_t actor) {
    if (!bossArena.actor || actor != bossArena.actor || bossArena.ending) return;
    const auto map = int8_t(X86_MEM8(0xB234F4)), room = int8_t(X86_MEM8(0xB234F5));
    const bool defeated = map == bossArena.map && room == bossArena.room &&
        !(X86_MEM32(0xB23410)&0x8000u) && X86_MEMF32(actor+0x1C) <= 0.f;
    bossArena.ending = defeated ? CDAPI_ARENA_BOSS_DEFEATED : CDAPI_ARENA_LEFT;
}
