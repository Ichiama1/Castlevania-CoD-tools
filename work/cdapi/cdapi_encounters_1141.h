#pragma once
X86_EXTERN_FUNC(__imp__sub_0005FEC0);
X86_EXTERN_FUNC(__imp__sub_0008AFD0);
X86_EXTERN_FUNC(__imp__sub_00359ED0);
extern "C" __declspec(dllimport) uint32_t __stdcall GetEnvironmentVariableW(const wchar_t*,wchar_t*,uint32_t);
const char* CdApiGameplayOwner();
namespace {
void WriteCdApiCapture(const wchar_t*,const wchar_t*,const void*,uint32_t);
uint32_t CallBagNative(X86Context& frame,uint8_t* base,void (*fn)(X86Context&,uint8_t*),uint32_t a,uint32_t b=0) {
    auto ctx=frame;
    ctx.esp-=0x400;
    X86_MEM32(ctx.esp)=0;
    X86_MEM32(ctx.esp+4)=a;
    X86_MEM32(ctx.esp+8)=b;
    fn(ctx,base);
    return ctx.eax;
}
struct Spawned { uint32_t handle,actor; const char* owner; bool removing; int32_t map,room; uint32_t damagePercent; };
Spawned spawned[32]{};
uint32_t nextHandle=1;
CdApiHitV2 hits[32]{};
uint32_t hitSequence;
Spawned* ownedActor(uint32_t handle) {
    auto base=gameplayBase;
    for (auto& slot : spawned)
        if (slot.actor && slot.handle==handle && slot.owner==CdApiGameplayOwner() && !slot.removing &&
            slot.map==X86_MEM8(0xB234F4) && slot.room==X86_MEM8(0xB234F5)) return &slot;
    return nullptr;
}
}
#include "cdapi_boss_arena_1141.h"
void CdApiObservedHit(uint8_t* base,uint32_t actor,uint32_t type,float before) {
    const auto after=X86_MEMF32(actor+0x1C);
    if (!__builtin_isfinite(before) || !__builtin_isfinite(after) || after>=before || after<0) return;
    uint32_t handle=0;
    for (const auto& slot : spawned) if (slot.actor==actor) { handle=slot.handle; break; }
    auto seq=++hitSequence;
    hits[(seq-1)%32]={seq,type,handle,X86_MEM8(0xB234F4),X86_MEM8(0xB234F5),before,after};
}
uint32_t NativeReadHit(uint32_t after,CdApiHitV2* out,uint32_t size) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!out || size!=sizeof(*out)) return CDAPI_INVALID_ARGUMENT;
    if (after>=hitSequence) return CDAPI_NOT_FOUND;
    auto oldest=hitSequence>32 ? hitSequence-31 : 1;
    auto next=after+1<oldest ? oldest : after+1;
    *out=hits[(next-1)%32];
    return CDAPI_OK;
}

void CdApiEncounterRemoving(uint8_t* base,uint32_t actor) {
    CdApiBossRemoving1141(base,actor);
    for (auto& slot : spawned) if (slot.actor==actor) slot={};
}
uint32_t NativeSpawn(uint32_t type,float x,float y,float z,uint32_t boss,uint32_t* handle) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!handle || boss>1 || type>=endNewEnemy ||
        !__builtin_isfinite(x) || !__builtin_isfinite(y) || !__builtin_isfinite(z)) return CDAPI_INVALID_ARGUMENT;
    if (boss && bossArena.actor) return CDAPI_BUSY;
    auto base=gameplayBase;
    auto row=nativeCall(__imp__sub_0005FEC0,2,type);
    // Standalone configuration verified for the skeleton constructor only.
    auto templateRow=nativeCall(__imp__sub_0005FEC0,2,7);
    if (!row || !templateRow || X86_MEM16(row)!=type ||
        X86_MEM32(row+8)!=X86_MEM32(templateRow+8)) return CDAPI_NOT_FOUND;
    if (X86_MEM8(templateRow+0x22)!=3 || !X86_MEM32(templateRow+0x2C)) return CDAPI_NOT_READY;
    // Refresh shared template resources after a room unload/reload.
    if (CdApiFormRow(2,type)) {
        for (unsigned i=0x20;i<0x60;i+=4) X86_MEM32(row+i)=X86_MEM32(templateRow+i);
        if (X86_MEM32(row+4)&0x200) boss=1;
        if (boss && bossArena.actor) return CDAPI_BUSY;
    }
    if (X86_MEM8(row+0x22)!=3 || !X86_MEM32(row+0x2C)) return CDAPI_NOT_READY;
    Spawned* slot=nullptr;
    for (auto& entry : spawned) if (!entry.actor) { slot=&entry; break; }
    if (!slot || !nextHandle) return CDAPI_CAPACITY_EXCEEDED;
    const auto pos=gameplayCtx->esp-0x100, config=pos+0x40;
    for (unsigned i=0; i<0x80; i+=4) X86_MEM32(pos+i)=0;
    X86_MEMF32(pos)=x; X86_MEMF32(pos+4)=y; X86_MEMF32(pos+8)=z;
    X86_MEMF32(pos+12)=1; X86_MEMF32(pos+28)=1;
    X86_MEM32(config)=type<<16|2;
    X86_MEM32(config+4)=0x1010AC|(boss ? 0x200 : 0);
    X86_MEM32(config+12)=2;
    X86_MEMF32(config+0x14)=140; X86_MEMF32(config+0x18)=400;
    X86_MEMF32(config+0x1C)=21.f; X86_MEM32(config+0x2C)=0x10000;
    X86_MEMF32(config+0x30)=1; X86_MEMF32(config+0x34)=1;
    auto actor=nativeCall(__imp__sub_0008AFD0,pos,config);
    if (!actor || actor==~0u) return CDAPI_NOT_READY;
    *slot={nextHandle++,actor,CdApiGameplayOwner(),false,X86_MEM8(0xB234F4),X86_MEM8(0xB234F5),100};
    if (boss) BeginCdApiBossArena1141(actor,type,slot->map,slot->room,int32_t(X86_MEMF32(actor+0x1C)));
    *handle=slot->handle;
    return CDAPI_OK;
}
uint32_t NativeEnemyHP(uint32_t handle,float* hp) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!hp) return CDAPI_INVALID_ARGUMENT;
    auto slot=ownedActor(handle);
    if (!slot) return CDAPI_NOT_FOUND;
    auto base=gameplayBase;
    *hp=X86_MEMF32(slot->actor+0x1C);
    return CDAPI_OK;
}
uint32_t NativeRemove(uint32_t handle) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    auto slot=ownedActor(handle);
    if (!slot) return CDAPI_NOT_FOUND;
    slot->removing=true;
    nativeCall(__imp__sub_00359ED0,slot->actor);
    return CDAPI_OK;
}
uint32_t NativeDamagePercent(uint32_t handle,uint32_t percent) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (percent>1000) return CDAPI_INVALID_ARGUMENT;
    auto slot=ownedActor(handle);
    if (!slot) return CDAPI_NOT_FOUND;
    slot->damagePercent=percent;
    return CDAPI_OK;
}
uint32_t CdApiComputedDamage(uint32_t actor,uint32_t amount) {
    if (!actor || int32_t(amount)<=0) return amount;
    for (const auto& slot : spawned) {
        if (slot.actor!=actor || slot.removing || slot.damagePercent==100) continue;
        const uint64_t scaled=uint64_t(amount)*slot.damagePercent/100;
        const uint32_t result=scaled>0x7fffffff ? 0x7fffffff : uint32_t(scaled);
        wchar_t enabled[2]{};
        if (GetEnvironmentVariableW(L"CDAPI_BAG_CAPTURE",enabled,2)==1 && enabled[0]==L'1') {
            const uint32_t sample[]={slot.handle,amount,result};
            WriteCdApiCapture(L"cdapi-damage.tmp",L"cdapi-damage.bin",sample,sizeof(sample));
        }
        return result;
    }
    return amount;
}
