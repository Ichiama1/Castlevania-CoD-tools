#pragma once
void CdApiObservedHit(uint8_t*,uint32_t,uint32_t,float);
struct CdApiNativeHit {
    uint8_t* base;
    uint32_t actor,type;
    float before;
    CdApiNativeHit(uint8_t* memory,uint32_t target):base(memory),actor(target),type(0),before(0) {
        if (actor && X86_MEM16(actor)==2) {
            type=X86_MEM16(actor+2);
            before=X86_MEMF32(actor+0x1C);
        } else actor=0;
    }
    void finish() {
        if (actor) CdApiObservedHit(base,actor,type,before);
    }
};
