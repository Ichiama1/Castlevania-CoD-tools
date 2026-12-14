#pragma once
#include "cdapi_gameplay.h"
X86_EXTERN_FUNC(__imp__sub_00336860);
X86_EXTERN_FUNC(__imp__sub_002F74F0);
X86_EXTERN_FUNC(__imp__sub_002F6230);
X86_EXTERN_FUNC(__imp__sub_00335D30);
X86_EXTERN_FUNC(__imp__sub_003370D0);
X86_EXTERN_FUNC(__imp__sub_00333870);
X86_EXTERN_FUNC(__imp__sub_00333840);
X86_EXTERN_FUNC(__imp__sub_00333C00);
X86_EXTERN_FUNC(__imp__sub_00333DE0);
X86_EXTERN_FUNC(__imp__sub_003331C0);
X86_EXTERN_FUNC(__imp__sub_00333090);

bool CdApiGameplayContext();
namespace {
X86Context* gameplayCtx;
uint8_t* gameplayBase;
bool playingNow;
bool canUseGameplay() {
    return CdApiGameplayContext() && playingNow && gameplayCtx && gameplayCtx->esp >= 0x11000;
}
using NativeFn = void (*)(X86Context&,uint8_t*);
uint32_t callFrom(X86Context ctx,uint8_t* base,NativeFn fn,uint32_t a=0,uint32_t b=0,uint32_t c=0) {
    ctx.esp -= 0x400;
    X86_MEM32(ctx.esp) = 0;
    X86_MEM32(ctx.esp+4) = a;
    X86_MEM32(ctx.esp+8) = b;
    X86_MEM32(ctx.esp+12) = c;
    fn(ctx,base);
    return ctx.eax;
}
uint32_t nativeCall(NativeFn fn,uint32_t a=0,uint32_t b=0,uint32_t c=0) {
    return callFrom(*gameplayCtx,gameplayBase,fn,a,b,c);
}
// The 1.14.1 category table and the dispatch of sub_00336270.
// Category 9 has no inventory span.
struct Bag { uint32_t category, first, slots, offset; };
constexpr Bag bags[] = {{1,1,87,0},{2,88,34,0x15c},{3,122,29,0x1e4},{4,151,27,0x258},
    {5,178,35,0x2c4},{6,213,8,0x350},{7,221,48,0x370},{8,269,21,0x430},{10,318,32,0x484}};
constexpr uint32_t gearCategories[] = {1,3,2,4,4,4};
constexpr uint32_t gearAttributes[] = {41,43,42,44,45,46};
const Bag* bagFor(uint32_t id) {
    for (const auto& bag : bags) if (id>=bag.first && id-bag.first<bag.slots) return &bag;
    return nullptr;
}
uint32_t equipped(uint32_t slot) {
    auto base = gameplayBase;
    return X86_MEM32(0xB2CCC0+4*gearAttributes[slot]);
}
uint32_t quantity(const Bag& bag,uint32_t id) {
    auto base = gameplayBase;
    for (unsigned i=0; i<bag.slots; ++i) {
        auto p = 0xB2A350+bag.offset+i*4;
        if (X86_MEM16(p)==id) return X86_MEM16(p+2);
    }
    return 0;
}
bool tableReady(const Bag& bag) {
    auto base = gameplayBase;
    const auto tables = X86_MEM32(0xB23E30);
    return IsDevilGuestAddress(tables,52) && IsDevilGuestAddress(X86_MEM32(tables+4*bag.category),88);
}
constexpr unsigned firstNewForm=61, endNewForm=93;
struct FormBinding { uint32_t baseForm, row, reserved; };
FormBinding formBindings[endNewForm-firstNewForm]{};
constexpr unsigned firstNewEnemy=256,endNewEnemy=288;
FormBinding enemyBindings[endNewEnemy-firstNewEnemy]{};
CdApiDevilEvolutionRuleV1 addedRules[endNewForm]{};
}
uint32_t CdApiBaseForm(uint32_t id) {
    return id>=firstNewForm && id<endNewForm ? formBindings[id-firstNewForm].baseForm : 0;
}
uint32_t CdApiFormRow(uint32_t category,uint32_t id) {
    if (category==2 && id>=firstNewEnemy && id<endNewEnemy) return enemyBindings[id-firstNewEnemy].row;
    return category==3 && CdApiBaseForm(id) ? formBindings[id-firstNewForm].row : 0;
}
const char* CdApiGameplayOwner();
X86_EXTERN_FUNC(__imp__sub_0005FEC0);
X86_EXTERN_FUNC(__imp__sub_00014CD0);
uint32_t DeclareDevilForm(const CdApiDevilModuleV2& mod) {
    auto& entry=formBindings[mod.form_id-firstNewForm];
    if (entry.baseForm) return CDAPI_CONFLICT;
    unsigned len=0;
    while (len<CDAPI_CONTENT_ID_CAPACITY_V1 && mod.form_key[len]) ++len;
    auto status=CdApiRegisterContentIdV1(CDAPI_CONTENT_INNOCENT_DEVIL,mod.form_key,len,mod.form_id);
    if (!status) entry.baseForm=mod.template_form;
    return status;
}
uint32_t cloneRow(uint8_t* base,uint32_t row,uint32_t source,uint32_t stats,uint32_t id,uint32_t kind) {
    for (unsigned i=0;i<96;i+=4) X86_MEM32(row+i)=X86_MEM32(source+i);
    for (unsigned i=0;i<0xA4;i+=4) X86_MEM32(row+96+i)=X86_MEM32(stats+i);
    X86_MEM32(row)=id; X86_MEM32(row+0x1C)=row+96;
    if (kind==CDAPI_CONTENT_INNOCENT_DEVIL) X86_MEM32(row+96+0x54)=id;
    if (kind==CDAPI_CONTENT_BOSS) { X86_MEM32(row+4)|=0x200; X86_MEM32(row+96)|=0x200; }
    return row;
}
void CdApiEnsureExtensions();
uint32_t CdApiLookupRow(X86Context& ctx,uint8_t* base,uint32_t category,uint32_t id) {
    if (category!=3 || id<firstNewForm || id>=endNewForm) return CdApiFormRow(category,id);
    CdApiEnsureExtensions();
    auto& entry=formBindings[id-firstNewForm];
    if (entry.row || !entry.baseForm) return entry.row;
    auto src=callFrom(ctx,base,__imp__sub_0005FEC0,3,entry.baseForm);
    if (!IsDevilGuestAddress(src,96) || X86_MEM32(src)!=entry.baseForm) return 0;
    auto stats=X86_MEM32(src+0x1C);
    if (!IsDevilGuestAddress(stats,0xA4)) return 0;
    auto row=callFrom(ctx,base,__imp__sub_00014CD0,96+0xA4);
    if (!row) return 0;
    return entry.row=cloneRow(base,row,src,stats,id,CDAPI_CONTENT_INNOCENT_DEVIL);
}
uint32_t NativeRegisterType(uint32_t kind,const char* key,uint32_t id,uint32_t templateId) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!key) return CDAPI_INVALID_ARGUMENT;
    bool companion=kind==CDAPI_CONTENT_INNOCENT_DEVIL;
    if (companion) {
        if (id<firstNewForm || id>=endNewForm || !templateId || templateId>=kDevilFormCapacity)
            return CDAPI_INVALID_ARGUMENT;
    } else if ((kind!=CDAPI_CONTENT_ENEMY && kind!=CDAPI_CONTENT_BOSS) ||
               id<firstNewEnemy || id>=endNewEnemy || templateId!=7) return CDAPI_INVALID_ARGUMENT;
    unsigned length=0;
    while (length<CDAPI_CONTENT_ID_CAPACITY_V1 && key[length]) ++length;
    const char* owner=CdApiGameplayOwner();
    unsigned prefix=0;
    while (owner[prefix] && prefix<length && key[prefix]==owner[prefix]) ++prefix;
    if (owner[prefix] || prefix>=length || key[prefix]!=':' || !cdapi_detail::ValidContentId(key,length))
        return CDAPI_INVALID_ARGUMENT;
    auto& entry=companion ? formBindings[id-firstNewForm] : enemyBindings[id-firstNewEnemy];
    uint32_t category=companion ? 3 : 2;
    if (entry.baseForm || nativeCall(__imp__sub_0005FEC0,category,id)) return CDAPI_CONFLICT;
    auto base=gameplayBase;
    auto source=nativeCall(__imp__sub_0005FEC0,category,templateId);
    if (!source || X86_MEM16(source)!=templateId) return CDAPI_NOT_FOUND;
    auto stats=X86_MEM32(source+0x1C);
    if (!IsDevilGuestAddress(stats,0xA4)) return CDAPI_NOT_READY;
    if (!entry.reserved) entry.reserved=nativeCall(__imp__sub_00014CD0,96+0xA4);
    if (!entry.reserved) return CDAPI_CAPACITY_EXCEEDED;
    auto result=CdApiRegisterContentIdV1(kind,key,length,id);
    if (result) return result;
    entry.baseForm=templateId;
    entry.row=cloneRow(gameplayBase,entry.reserved,source,stats,id,kind);
    return CDAPI_OK;
}
uint32_t NativeInventory(CdApiInventoryV2* out,uint32_t size) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!out || size != sizeof(*out)) return CDAPI_INVALID_ARGUMENT;
    auto base = gameplayBase;
    for (unsigned slot=0; slot<6; ++slot) out->equipped[slot]=equipped(slot);
    out->count=0;
    for (auto& bag : bags) for (unsigned i=0; i<bag.slots; ++i) {
        auto p = 0xB2A350+bag.offset+i*4;
        auto id = X86_MEM16(p), n = X86_MEM16(p+2);
        if (id && n) out->entries[out->count++]={bag.category,id,n};
    }
    return CDAPI_OK;
}
// Confirm the summoned actor and the roster agree before charging an ability.
uint32_t NativeCompanion(uint32_t* id,uint32_t* form,uint32_t cost) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    auto base=gameplayBase;
    if ((X86_MEM32(0xB00F14)&3) || (X86_MEM32(0xB00F18)&0x201)) return CDAPI_BUSY;
    auto actor=X86_MEM32(0xB00EF4);
    if (!actor) { *id=*form=0; return CDAPI_OK; }
    if (!IsDevilGuestAddress(actor,0x12C) || X86_MEM16(actor)!=3) return CDAPI_NOT_READY;
    auto data=X86_MEM32(actor+0x128);
    if (!IsDevilGuestAddress(data,4)) return CDAPI_NOT_READY;
    const auto instance=X86_MEM32(data), count=X86_MEM32(0xB35208);
    if (!instance || count>CDAPI_DEVIL_CAPACITY_V1+1) return CDAPI_NOT_READY;
    for (unsigned i=1;i<count;++i) {
        auto row=0xB2CCBC+i*0x238;
        if (X86_MEM32(row+8)!=instance) continue;
        *form=X86_MEM32(row+4); *id=instance;
        if (*form!=X86_MEM16(actor+2)) return CDAPI_BUSY;
        if (cost) {
            int32_t hearts=int32_t(X86_MEM32(row+0x1C));
            if (hearts<int32_t(cost)) return CDAPI_NOT_READY;
            nativeCall(__imp__sub_00335D30,instance,6,hearts-cost);
            if (X86_MEM32(row+0x1C)!=uint32_t(hearts)-cost) return CDAPI_NOT_READY;
        }
        return CDAPI_OK;
    }
    return CDAPI_NOT_READY;
}
// Learned commands occupy attributes 0x2E..0x39 of each roster record.
void TeachMenuCommands(uint8_t* base,const CdApiDevilModuleV2& mod) {
    auto count=X86_MEM32(0xB35208);
    if (count>CDAPI_DEVIL_CAPACITY_V1+1) return;
    for (unsigned i=1;i<count;++i) {
        auto row=0xB2CCBC+i*0x238;
        if (!X86_MEM32(row+8) || X86_MEM32(row+4)!=mod.form_id) continue;
        for (unsigned j=0;j<mod.command_count;++j) {
            auto id=mod.commands[j].command_id;
            uint32_t freeSlot=0;
            bool learned=false;
            for (unsigned k=0;k<12;++k) {
                auto slot=row+0xBC+4*k;
                auto existing=X86_MEM32(slot);
                if (existing==id) { learned=true; break; }
                if (!existing && !freeSlot) freeSlot=slot;
            }
            if (!learned && freeSlot) X86_MEM32(freeSlot)=id;
        }
    }
}
uint32_t NativeMenuAvailable(uint32_t expected,uint32_t cost) {
    uint32_t id=0,form=0;
    if (NativeCompanion(&id,&form,0) || !id || form!=expected) return 0;
    auto base=gameplayBase;
    auto count=X86_MEM32(0xB35208);
    for (unsigned i=1;i<count;++i) {
        auto row=0xB2CCBC+i*0x238;
        if (X86_MEM32(row+8)==id) return int32_t(X86_MEM32(row+0x1C))>=int32_t(cost);
    }
    return 0;
}
const CdApiMenuCommandV2* CdApiMenuEntry(unsigned);
uint32_t CdApiMenuCost(unsigned);
uint32_t CdApiSkillField(uint32_t id,uint32_t field) {
    if (!CdApiMenuEntry(id)) return 0;
    if (field<2) return 0x7400+2*(id-128)+field;
    if (field==2) return 1;
    return field==3 ? CdApiMenuCost(id) : 0;
}
uint32_t CdApiSkillIcon(uint32_t id) {
    if (id<128 || id>=160) return id;
    auto* c=CdApiMenuEntry(id);
    return c ? c->icon_skill : 0;
}
uint32_t CdApiSkillText(X86Context& ctx,uint8_t* base,uint32_t token) {
    static uint32_t strings[64]{};
    unsigned index=token-0x7400;
    if (strings[index]) return strings[index];
    auto* c=CdApiMenuEntry(128+index/2);
    if (!c) return 0;
    auto s=(index&1) ? c->description : c->label;
    unsigned n=0;
    while (s[n]) ++n;
    auto dst=callFrom(ctx,base,__imp__sub_00014CD0,n+1);
    if (dst) {
        for (unsigned i=0;i<=n;++i) X86_MEM8(dst+i)=s[i];
        strings[index]=dst;
    }
    return dst;
}
uint32_t NativeChangeItem(uint32_t item,int32_t delta) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    const auto bag = bagFor(item);
    if (!bag || !delta || delta < -32767 || delta > 32767) return CDAPI_INVALID_ARGUMENT;
    if (!tableReady(*bag)) return CDAPI_NOT_READY;
    const int32_t before = quantity(*bag,item);
    auto after = before + delta;
    if (after < 0) return CDAPI_NOT_FOUND;
    if (after > int32_t(nativeCall(__imp__sub_002F74F0,item,7))) return CDAPI_CAPACITY_EXCEEDED;
    nativeCall(__imp__sub_00336860,item,uint32_t(delta));
    return int32_t(quantity(*bag,item))==after ? CDAPI_OK : CDAPI_CAPACITY_EXCEEDED;
}
uint32_t NativeEquip(uint32_t slot,uint32_t item) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (slot>=6) return CDAPI_INVALID_ARGUMENT;
    auto previous = equipped(slot);
    const auto bag = bagFor(item ? item : previous);
    if (!item && !previous) return CDAPI_OK;
    if (!bag || bag->category != gearCategories[slot]) return CDAPI_INVALID_ARGUMENT;
    if (!tableReady(*bag)) return CDAPI_NOT_READY;
    if (previous == item) return CDAPI_OK;
    if (item && !quantity(*bag,item)) return CDAPI_NOT_FOUND;
    if (previous && bagFor(previous)!=bag) return CDAPI_CONFLICT;
    if (previous && quantity(*bag,previous)>=nativeCall(__imp__sub_002F74F0,previous,7))
        return CDAPI_CAPACITY_EXCEEDED;
    if (previous && !quantity(*bag,previous) && (!item || quantity(*bag,item)>1)) {
        auto base=gameplayBase;
        if (X86_MEM16(0xB2A350+bag->offset+4*(bag->slots-1))) return CDAPI_CAPACITY_EXCEEDED;
    }
    auto player = nativeCall(__imp__sub_00333870);
    if (!player || !nativeCall(__imp__sub_00333840,player)) return CDAPI_NOT_READY;
    nativeCall(__imp__sub_00335D30,0,gearAttributes[slot],item);
    nativeCall(__imp__sub_003370D0,0);
    if (slot==CDAPI_WEAPON_SLOT) {
        if (!nativeCall(__imp__sub_00333C00,player,0x10010)) nativeCall(__imp__sub_00333DE0,player,0,0);
        nativeCall(__imp__sub_003331C0,0);
        nativeCall(__imp__sub_00333090,0);
    }
    if (item) nativeCall(__imp__sub_00336860,item,~0u);
    if (previous) nativeCall(__imp__sub_00336860,previous,1);
    return CDAPI_OK;
}
uint32_t NativeUnlock(uint32_t item,uint32_t* value) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    auto bag=bagFor(item);
    if (!value || !bag) return CDAPI_INVALID_ARGUMENT;
    if (!tableReady(*bag)) return CDAPI_NOT_READY;
    auto key=nativeCall(__imp__sub_002F74F0,item,10);
    if (!key) return CDAPI_NOT_FOUND;
    *value=nativeCall(__imp__sub_002F6230,key);
    return CDAPI_OK;
}
uint32_t NativeProgress(uint32_t* unlocks) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!unlocks) return CDAPI_INVALID_ARGUMENT;
    *unlocks = (nativeCall(__imp__sub_002F6230,0x30008003) ? CDAPI_TREVOR : 0) |
               (nativeCall(__imp__sub_002F6230,0x30008004) ? CDAPI_CRAZY : 0) |
               (nativeCall(__imp__sub_002F6230,0x30008006) ? CDAPI_MOAI_BONUS : 0);
    return CDAPI_OK;
}
uint32_t NativeMapRooms(uint32_t map,uint8_t* rooms,uint32_t capacity,uint32_t* count) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!count || (!rooms && capacity) || map>127) return CDAPI_INVALID_ARGUMENT;
    auto base=gameplayBase;
    constexpr uint32_t table=0x55BA00;
    const uint32_t origin=(X86_MEM32(table+4)&1) ? 0 : table;
    const auto groups=origin+X86_MEM32(table+12);
    const auto n=X86_MEM16(table+10);
    if (!n || n>32 || !IsDevilGuestAddress(groups,n*8)) return CDAPI_NOT_READY;
    for (unsigned i=0; i<n; ++i) {
        auto p=groups+8*i;
        if (X86_MEM8(p)!=map) continue;
        auto length=X86_MEM8(p+1);
        auto records=origin+X86_MEM32(p+4);
        if (!length || length>127 || !IsDevilGuestAddress(records,length*24)) return CDAPI_NOT_READY;
        *count=length;
        if (rooms && capacity<length) return CDAPI_CAPACITY_EXCEEDED;
        if (rooms) for (unsigned j=0;j<length;++j) rooms[j]=X86_MEM8(records+24*j+8);
        return CDAPI_OK;
    }
    *count=0;
    return CDAPI_NOT_FOUND;
}
uint32_t NativeEvolutionRule(const CdApiDevilEvolutionRuleV1* rule) {
    if (!canUseGameplay()) return CDAPI_NOT_READY;
    if (!rule || !rule->from_form_id || rule->from_form_id>=endNewForm ||
        !rule->crystal_mask || rule->crystal_mask>31 || !rule->required_crystals ||
        rule->required_crystals>999) return CDAPI_INVALID_ARGUMENT;
    if (!devilSkillCount) return CDAPI_NOT_READY;
    auto source=CdApiBaseForm(rule->from_form_id),target=CdApiBaseForm(rule->to_form_id);
    if (!source) source=rule->from_form_id;
    if (!target) target=rule->to_form_id;
    if (source>=kDevilFormCapacity) return CDAPI_INVALID_ARGUMENT;
    bool compatible=false;
    for (unsigned i=0; i<devilRuleCounts[source]; ++i)
        compatible |= devilRules[source][i].to_form_id==target;
    if (!compatible) return CDAPI_INVALID_ARGUMENT;
    auto& entry=addedRules[rule->from_form_id];
    if (entry.from_form_id) return CDAPI_CONFLICT;
    entry=*rule;
    return CDAPI_OK;
}
uint32_t CdApiEvolutionChoice(uint8_t* base,uint32_t id) {
    const auto count=X86_MEM32(0xB35208);
    if (!id || count>kDevilFormCapacity+1) return 0;
    for (unsigned i=1; i<count; ++i) {
        const auto row=0xB2CCBC+i*0x238u;
        if (X86_MEM32(row+8)!=id) continue;
        auto form=X86_MEM32(row+4);
        if (form>=endNewForm || !addedRules[form].from_form_id) return 0;
        auto& rule=addedRules[form];
        uint32_t total=0;
        for (unsigned k=0; k<5; ++k)
            if (rule.crystal_mask & (1u<<k)) total+=X86_MEM32(row+0xA8+4*k);
        return total>=rule.required_crystals ? rule.to_form_id : 0;
    }
    return 0;
}
