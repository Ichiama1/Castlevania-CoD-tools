#include "shared_actions.h"

unsigned g_cdmfGroundPower=0;

namespace {
constexpr uint32_t kActionCount = AureaActions::kOriginalActions;
constexpr uint32_t kAxeFirst = 0xF3;
constexpr uint32_t kAxeMotion = 0x2A1;
constexpr uint32_t kAttackButton = 0x400;
constexpr unsigned kEventSize = 48;
constexpr unsigned kEventsPerMove = 64;
constexpr unsigned kAxeEventCount = 32;

uint32_t vanillaActions = 0;
uint32_t cdmfActions = 0;
CatalogEntry* activeWeapon = nullptr;
uint32_t cdmfActionCapacity = 0;
uint32_t lastAction=0, lastHit=0;
float prior[3]{}, lastAge=-1;
uint32_t groundAction = 0;
unsigned groundFired = 0;
float previousAge = 0;
constexpr int kBeforeContact = 6;
constexpr int kAfterContact = 7;

void CopyEvent(uint8_t* base, uint32_t from, uint32_t to) {
    for (unsigned offset=0; offset<kEventSize; offset+=4)
        X86_MEM32(to+offset) = X86_MEM32(from+offset);
}

void EventWindow(uint8_t* base, uint32_t event, int begin, int end) {
    X86_MEM16(event)=uint16_t(begin);
    X86_MEM16(event+2)=uint16_t(end);
}

void DisableEvent(uint8_t* base, uint32_t event) {
    EventWindow(base,event,32767,32767);
}

bool MakeAction(uint8_t* base, uint32_t original, uint32_t action, unsigned moveIndex, const WeaponDeclaration& weapon) {
    const auto& move=weapon.timing[moveIndex];
    CopyEvent(base,original,action);
    X86_MEM32(action+4)=weapon.motionFirst+moveIndex;
    unsigned count=0;
    bool foundChain=false, foundReturn=false;
    for (unsigned i=0; i<kAxeEventCount; ++i) {
        const auto from=original+(i+1)*kEventSize;
        const auto button=X86_MEM32(from+8);
        const auto next=X86_MEM16(from+16);
        const auto op=X86_MEM16(from+18);
        const auto flag=X86_MEM32(from+28);
        if (op==0x10 && flag==0x40200) continue;
        const bool damage=op==0x10 && flag==0x41000;
        const bool sound=op==0x15 && flag==0xBB;
        const bool impactEffect=op==0x10 && flag==0x2000800;
        const bool armContact=op==0x10 && (flag==0x40400 || flag==0x40800);
        const auto repeat=(damage || sound || impactEffect || armContact) ? move.impacts : 1;
        for (unsigned h=0; h<repeat; ++h) {
            if (count==kEventsPerMove-1) return false;
            const auto to=action+(++count)*kEventSize;
            CopyEvent(base,from,to);
            if (damage) {
                EventWindow(base,to,move.hit[h]-kBeforeContact,move.hit[h]+kAfterContact);
            } else if (sound) {
                EventWindow(base,to,move.hit[h]-5,move.hit[h]-5);
            } else if (impactEffect) {
                EventWindow(base,to,move.hit[h],move.hit[h]+2);
            } else if (armContact) {
                EventWindow(base,to,move.hit[h]-kBeforeContact,move.hit[h]-kBeforeContact);
            } else if (op==0x10 && flag==0x40100) {
                EventWindow(base,to,move.hit[0]-7,move.hit[move.impacts-1]+7);
            } else if (op==0x15 && flag==0xBC) {
                EventWindow(base,to,move.duration-6,move.duration-6);
            } else if (button==kAttackButton && next==0xF5) {
                foundChain=true;
                if (moveIndex+1==weapon.motionCount) DisableEvent(base,to);
                else {
                    EventWindow(base,to,move.holdStart,move.holdEnd);
                    X86_MEM16(to+16)=uint16_t(kActionCount+moveIndex);
                    X86_MEMF32(to+36)=.07f;
                }
            } else if (button==0x2000 || button==0x20001 || (!button && next==0x80)) {
                DisableEvent(base,to);
            } else if (!button && next==0x7F) {
                X86_MEM16(to)=move.duration-1;
                foundReturn=true;
            } else if (op==1 && X86_MEM16(from)>move.duration) {
                EventWindow(base,to,move.duration-9,move.duration-2);
            }
        }
    }
    // The donor disables its collider after frame 24. Rebuild its inactive
    // windows around each individual authored strike, including rearming.
    const auto gate=original+14*kEventSize;
    if (X86_MEM16(gate+18)!=0x10 || X86_MEM32(gate+28)!=0x40200) return false;
    int inactiveFrom=0;
    for (unsigned h=0; h<=move.impacts; ++h) {
        const int inactiveTo=h<move.impacts ? move.hit[h]-kBeforeContact-1 : move.duration;
        if (inactiveFrom<=inactiveTo) {
            if (count==kEventsPerMove-1) return false;
            const auto to=action+(++count)*kEventSize;
            CopyEvent(base,gate,to);
            EventWindow(base,to,inactiveFrom,inactiveTo);
        }
        if (h<move.impacts) inactiveFrom=move.hit[h]+kAfterContact+1;
    }
    X86_MEM32(action)=count;
    return foundChain && foundReturn;
}

float Sine(float angle) {
    constexpr float pi=3.14159265f;
    while (angle>pi) angle-=2*pi;
    while (angle<-pi) angle+=2*pi;
    if (angle>pi/2) angle=pi-angle;
    if (angle<-pi/2) angle=-pi-angle;
    const float square=angle*angle;
    return angle*(1-square*(1.f/6-square*(1.f/120-square/5040)));
}

bool SpawnGroundImpact(X86Context& ctx,uint8_t* base,unsigned point,unsigned power,const WeaponDeclaration& weapon) {
    const auto actor=X86_MEM32(0xB41394);
    const float yaw=X86_MEMF32(0xB412C8);
    if (!actor || !(yaw>=-6.29f && yaw<=6.29f)) return false;
    const float sn=Sine(yaw),cs=Sine(yaw+1.57079633f);
    const float x=weapon.groundPoints[point][0],forward=weapon.groundPoints[point][1];
    const float originX=X86_MEMF32(0xB412AC)+x*cs+forward*sn;
    const float originZ=X86_MEMF32(0xB412B4)-x*sn+forward*cs;
    const float floor=X86_MEMF32(0xB412B0);
    auto call=ctx;
    call.esp-=320;
    const auto position=call.esp+48;
    X86_MEMF32(position)=originX;
    X86_MEMF32(position+4)=floor-6;
    X86_MEMF32(position+8)=originZ;
    X86_MEMF32(position+12)=1;
    X86_MEM32(call.esp)=0;
    X86_MEM32(call.esp+4)=actor;
    X86_MEM32(call.esp+8)=position;
    X86_MEM32(call.esp+12)=0x4476C8; // The native thump's upward normal.
    g_cdmfGroundPower=power;
    __imp__sub_002A15E0(call,base);
    g_cdmfGroundPower=0;
    return true;
}

void PlayGroundImpacts(X86Context& ctx,uint8_t* base,uint32_t action,unsigned move,const CatalogEntry& entry) {
    const auto& weapon = entry.weapon;
    const float age=60.f*X86_MEMF32(ctx.esi+0x28);
    if (action!=groundAction || age<previousAge) groundFired=0;
    groundAction=action;
    previousAge=age;
    if (move!=3 && move!=5) return;
    const auto& timing=weapon.timing[move];
    const unsigned first=move==3 ? 1 : 0;
    for (unsigned hit=first; hit<timing.impacts; ++hit) {
        if ((groundFired&(1u<<hit)) || age<timing.hit[hit] || age>timing.hit[hit]+8) continue;
        const unsigned point=move==3 ? 0 : hit+1;
        if (SpawnGroundImpact(ctx,base,point,move==3 ? 1 : hit+1,weapon)) {
            groundFired|=1u<<hit;
            X86_MEM32(entry.probe+16)|=1u<<point;
        }
    }
}
uint32_t MoveIndex(const WeaponDeclaration& weapon, uint32_t action) {
    const auto first = weapon.profile == kAxeProfile ? kAxeFirst : AureaActions::kFirstSwordAttack;
    if (action == first) return 0;
    if (action >= kActionCount && action-kActionCount < weapon.motionCount-1)
        return action-kActionCount+1;
    return weapon.motionCount;
}

bool BuildCdmfActions(X86Context& ctx, uint8_t* base, uint32_t current, const WeaponDeclaration& weapon) {
    const bool axe = weapon.profile == kAxeProfile;
    const auto first = axe ? kAxeFirst : AureaActions::kFirstSwordAttack;
    const auto originalMotion = axe ? kAxeMotion : 0xB63;
    const auto stock = X86_MEM32(current + first*4);
    if (stock < 0x10000 || X86_MEM32(stock) != kAxeEventCount || X86_MEM32(stock+4) != originalMotion)
        return false;
    const auto pointerBytes = (kActionCount + weapon.motionCount - 1)*4;
    const auto actionBytes = axe ? kEventsPerMove*kEventSize : AureaActions::kActionBytes;
    const auto moveBytes = pointerBytes + actionBytes*weapon.motionCount;
    const auto groundBytes = axe ? 0 : AureaActions::GroundActionsBytes(base, current);
    if (!axe && !groundBytes) return false;
    if (cdmfActionCapacity < moveBytes+groundBytes) {
        const auto storage = CallGame(ctx, base, __imp__sub_00014CD0, moveBytes+groundBytes);
        if (!storage) return false;
        cdmfActions = storage;
        cdmfActionCapacity = moveBytes+groundBytes;
    }
    for (unsigned i=0; i<kActionCount; ++i)
        X86_MEM32(cdmfActions+i*4)=X86_MEM32(current+i*4);
    for (unsigned i=0; i<weapon.motionCount; ++i) {
        const auto action = cdmfActions+pointerBytes+actionBytes*i;
        if (axe) {
            if (!MakeAction(base, stock, action, i, weapon)) return false;
        } else {
            for (unsigned offset=0; offset<actionBytes; offset+=4)
                X86_MEM32(action+offset) = X86_MEM32(stock+offset);
            const auto& timing = weapon.timing[i];
            AureaActions::ReplaceAttackEvents(base, action, i, timing.hit[0], timing.duration, weapon.motionFirst);
        }
        const auto slot = i ? kActionCount+i-1 : first;
        X86_MEM32(cdmfActions+slot*4) = action;
    }
    if (!axe)
        AureaActions::AddGroundStrongAttacks(base, current, cdmfActions, cdmfActions+moveBytes);
    return true;
}

void ApplySwordImpactRadius(X86Context& ctx, uint8_t* base, const CatalogEntry& entry, uint32_t move, float age) {
    if (move < 4 || move > 6) return;
    const auto impact = entry.weapon.timing[move].hit[0];
    if (age < impact-1 || age > impact+5) return;
    const auto radius = ctx.esp+12;
    if (move == 6) {
        const auto center = X86_MEM32(ctx.esp+8);
        if (!center) return;
        X86_MEMF32(center) = X86_MEMF32(0xB412AC);
        X86_MEMF32(center+4) = X86_MEMF32(0xB412B0)+130.f;
        X86_MEMF32(center+8) = X86_MEMF32(0xB412B4);
        X86_MEMF32(radius) = 730.f;
    } else {
        X86_MEMF32(radius) *= move == 4 ? 1.25f : 1.5f;
    }
    X86_MEM32(entry.probe+20) |= 1u << (move-4);
}
}

void UpdateCdmfAction(X86Context& ctx, uint8_t* base) {
    constexpr uint32_t controller = 0xB41200;
    if (ctx.esi != controller) return;
    auto current = X86_MEM32(controller+0x20);
    auto* equipped = FindWeapon(X86_MEM32(0xB2CD64));
    if (equipped && (!equipped->loaded || !equipped->weapon.motionCount)) equipped = nullptr;
    if (current == cdmfActions && activeWeapon && activeWeapon != equipped) {
        current = vanillaActions;
        X86_MEM32(controller+0x20) = current;
        if (X86_MEM32(controller+0x24) >= kActionCount)
            X86_MEM32(controller+0x24) = 0x7F;
        activeWeapon = nullptr;
    }
    if (!equipped || !current) return;
    if (current != cdmfActions) {
        activeWeapon = nullptr;
        if (!BuildCdmfActions(ctx, base, current, equipped->weapon)) return;
        activeWeapon = equipped;
        vanillaActions = current;
        groundAction = groundFired = lastAction = 0;
        lastAge = -1;
        X86_MEM32(activeWeapon->probe) = cdmfActions;
        X86_MEM32(controller+0x20) = cdmfActions;
        return;
    }
    const auto id = X86_MEM32(controller+0x24);
    const auto& weapon = activeWeapon->weapon;
    const auto move = MoveIndex(weapon, id);
    if (move < weapon.motionCount) {
        X86_MEM32(activeWeapon->probe+4) |= 1u << move;
        X86_MEM32(activeWeapon->probe+8) = weapon.motionFirst+move;
        if (weapon.profile == kAxeProfile) PlayGroundImpacts(ctx, base, id, move, *activeWeapon);
    }
    X86_MEM32(activeWeapon->probe+12) = id;
}

// The game supplies the current center from the weapon's animated attachment.
// Sweep only between consecutive centers inside the same contact window.
void SweepCdmfBlade(X86Context& ctx,uint8_t* base) {
    constexpr uint32_t controller = 0xB41200;
    if (!activeWeapon || X86_MEM32(0xB2CD64)!=activeWeapon->weapon.item ||
        X86_MEM32(controller+0x20)!=cdmfActions || X86_MEM32(controller+0x2C)!=ctx.edi) return;
    const auto& weapon = activeWeapon->weapon;
    const auto action = X86_MEM32(controller+0x24);
    const auto index = MoveIndex(weapon, action);
    if (index >= weapon.motionCount) return;
    const float age = X86_MEMF32(controller+0x28)*60.f;
    if (weapon.profile == kSwordProfile) {
        ApplySwordImpactRadius(ctx, base, *activeWeapon, index, age);
        return;
    }
    const auto& move=weapon.timing[index];
    unsigned hit=0;
    for (;hit<move.impacts;++hit)
        if (age>=move.hit[hit]-kBeforeContact && age<=move.hit[hit]+kAfterContact) break;
    if (hit==move.impacts) return;
    const auto center=X86_MEM32(ctx.esp+8);
    if (!center) return;
    float position[3]{X86_MEMF32(center),X86_MEMF32(center+4),X86_MEMF32(center+8)};
    float radius=58.f; // Width of the crescent and the attached ribbon in native units.
    if (action==lastAction && hit==lastHit && age>lastAge && age-lastAge<=4.f) {
        float d2=0;
        for (unsigned axis=0;axis<3;++axis) {
            const float delta=position[axis]-prior[axis];
            d2+=delta*delta;
        }
        if (d2<180.f*180.f) {
            for (unsigned axis=0;axis<3;++axis)
                X86_MEMF32(center+axis*4)=.5f*(position[axis]+prior[axis]);
            radius+=.5f*__builtin_sqrtf(d2);
        }
    }
    for (unsigned axis=0;axis<3;++axis) prior[axis]=position[axis];
    lastAge=age;
    lastAction=action;
    lastHit=hit;
    X86_MEMF32(ctx.esp+12)=radius;
    X86_MEM32(activeWeapon->probe+20)|=1u << (index*4+hit);
}
