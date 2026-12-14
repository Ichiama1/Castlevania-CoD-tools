namespace {
constexpr unsigned kDevilEventCapacity = 32;
constexpr unsigned kDevilSkillTableCapacity = 112;
CdApiDevilSkillV1 devilSkills[kDevilSkillTableCapacity]{};
unsigned devilSkillCount = 0;
constexpr unsigned kDevilFormCapacity = 59, kDevilRuleCapacity = 8;
CdApiDevilEvolutionRuleV1 devilRules[kDevilFormCapacity][kDevilRuleCapacity]{};
unsigned devilRuleCounts[kDevilFormCapacity]{};
static_assert(sizeof(CdApiDevilEvolutionRuleV1) == 16);
static_assert(sizeof(CdApiDevilSkillV1) == 12);
static_assert(sizeof(CdApiDevilV1) == 84);
static_assert(sizeof(CdApiDevilRosterV1) == 4968);
static_assert(sizeof(CdApiDevilEventV1) == 24);
CdApiDevilRosterV1 devilRoster{}, devilScratch{};
CdApiDevilEventV1 devilEvents[kDevilEventCapacity]{};
uint32_t devilEventSequence=0, devilLock=0;
bool devilRosterContinuous=false;

bool LockCdApiDevils() { return !__atomic_exchange_n(&devilLock, 1u, __ATOMIC_ACQUIRE); }
void UnlockCdApiDevils() { __atomic_store_n(&devilLock, 0u, __ATOMIC_RELEASE); }

void WriteDevilEvent(uint32_t kind, uint32_t id, uint32_t value=0, uint32_t previous=0, uint32_t slot=0) {
    const auto sequence = ++devilEventSequence;
    devilEvents[(sequence-1)%kDevilEventCapacity] = {sequence,kind,id,value,previous,slot};
}

void CompareDevils(const CdApiDevilRosterV1& next) {
    if (next.active_id != devilRoster.active_id) {
        if (devilRoster.active_id) WriteDevilEvent(CDAPI_DEVIL_DISMISSED, devilRoster.active_id);
        if (next.active_id) WriteDevilEvent(CDAPI_DEVIL_SUMMONED, next.active_id);
    }
    for (unsigned i=0; i<next.count; ++i) {
        const auto& devil = next.devils[i];
        for (unsigned j=0; j<devilRoster.count; ++j) {
            const auto& before = devilRoster.devils[j];
            if (before.id != devil.id) continue;
            if (before.form_id != devil.form_id)
                WriteDevilEvent(CDAPI_DEVIL_FORM_CHANGED,devil.id,devil.form_id,before.form_id);
            if (before.selected_skill_id != devil.selected_skill_id)
                WriteDevilEvent(CDAPI_DEVIL_SKILL_SELECTED,devil.id,devil.selected_skill_id,before.selected_skill_id);
            for (unsigned k=0; k<5; ++k) {
                if (before.crystals[k] != devil.crystals[k]) {
                    WriteDevilEvent(CDAPI_DEVIL_CRYSTALS_CHANGED,devil.id,devil.crystals[k],before.crystals[k],k);
                }
            }
            for (unsigned k=0; k<CDAPI_DEVIL_SKILL_CAPACITY_V1; ++k) {
                if (before.learned_skill_ids[k] != devil.learned_skill_ids[k]) {
                    WriteDevilEvent(CDAPI_DEVIL_LEARNED_SLOT_CHANGED,devil.id,
                        devil.learned_skill_ids[k],before.learned_skill_ids[k],k);
                }
            }
            break;
        }
    }
}

bool IsDevilGuestAddress(uint32_t address, uint32_t length) {
    const uint32_t physical = address & 0x7FFFFFFFu;
    return physical >= 0x10000 && physical < 0x4000000 && length <= 0x4000000-physical;
}

void ReadDevilEvolutionRules1141(uint8_t* base, uint32_t asset, uint32_t size, uint32_t headerEnd) {
    for (unsigned form=1; form<kDevilFormCapacity && 8+form*4<=headerEnd; ++form) {
        const auto entry=X86_MEM32(asset+4+form*4);
        if (entry<headerEnd || entry>size-4) continue;
        const auto offset=X86_MEM32(asset+entry);
        if (offset<headerEnd || offset>size-4) continue;
        const auto count=X86_MEM32(asset+offset);
        if (count>kDevilRuleCapacity || count>(size-offset-4)/6) continue;
        for (unsigned i=0; i<count; ++i) {
            const auto row=asset+offset+4+i*6;
            const auto mask=X86_MEM16(row), target=X86_MEM16(row+2), required=X86_MEM16(row+4);
            if (!mask || (mask&~31u) || !target || !required) continue;
            devilRules[form][devilRuleCounts[form]++]={form,target,mask,required};
        }
    }
}

void ReadDevilTables1141(uint8_t* base) {
    if (devilSkillCount) return;
    // The native resource index is a hash table with linked entries.
    constexpr uint32_t resourceKey = 0x929;
    uint32_t node = X86_MEM32(0x99A454+(resourceKey&0x7f)*4);
    for (unsigned i=0; i<128 && IsDevilGuestAddress(node,16); ++i, node=X86_MEM32(node)) {
        if (X86_MEM32(node+4) != resourceKey) continue;
        const auto asset = X86_MEM32(node+8), size = X86_MEM32(node+12);
        if (size < 8 || !IsDevilGuestAddress(asset,size)) return;
        const auto table = X86_MEM32(asset), end = X86_MEM32(asset+4);
        if (table < 8 || end <= table || end > size || (end-table)%8) return;
        const auto count = (end-table)/8;
        if (count > kDevilSkillTableCapacity) return;
        for (unsigned id=1; id<count; ++id) {
            const auto row = asset+table+id*8;
            devilSkills[id] = {id, X86_MEM16(row+4), int16_t(X86_MEM16(row+6))};
        }
        ReadDevilEvolutionRules1141(base,asset,size,table);
        devilSkillCount = count;
        return;
    }
}

void PublishCdApiDevils1141(uint8_t* base, uint32_t flags) {
    if (flags & CDAPI_LOADING) return;
    if (!(flags & CDAPI_PLAYER_ACTIVE)) {
        devilRosterContinuous=false;
        return;
    }
    const auto count = X86_MEM32(0xB35208);
    if (!count || count > CDAPI_DEVIL_CAPACITY_V1+1 || !LockCdApiDevils()) return;
    ReadDevilTables1141(base);
    auto& next = devilScratch;
    const auto previousCount = next.count;
    next.count = next.active_id = 0;
    next.revision=devilRoster.revision+1;
    for (unsigned i=1; i<count; ++i) {
        const auto record = 0xB2CCBC + i*0x238u;
        const auto id = X86_MEM32(record+8), form = X86_MEM32(record+4);
        if (!id || !form) continue;
        auto& devil = next.devils[next.count++];
        devil = {id,form,X86_MEM32(record+0xEC),int32_t(X86_MEM32(record+0x1C)),{},{}};
        for (unsigned k=0; k<5; ++k) devil.crystals[k] = int32_t(X86_MEM32(record+0xA8+k*4));
        for (unsigned k=0; k<CDAPI_DEVIL_SKILL_CAPACITY_V1; ++k)
            devil.learned_skill_ids[k] = X86_MEM32(record+0xBC+k*4);
    }
    for (unsigned i=next.count; i<previousCount; ++i) next.devils[i] = {};
    // Same gates used by the native active companion accessor.
    if (!(X86_MEM32(0xB00F14)&3) && !(X86_MEM32(0xB00F18)&0x201)) {
        const auto actor = X86_MEM32(0xB00EF4);
        if (IsDevilGuestAddress(actor,0x12C)) {
            const auto data = X86_MEM32(actor+0x128);
            if (IsDevilGuestAddress(data,4)) {
                const auto active = X86_MEM32(data);
                for (unsigned i=0; i<next.count; ++i)
                    if (next.devils[i].id == active) next.active_id = active;
            }
        }
    } else {
        // The native accessor is gated while a summon transition is under way.
        next.active_id = devilRosterContinuous ? devilRoster.active_id : 0;
    }
    if (devilRosterContinuous) CompareDevils(next);
    devilRosterContinuous=true;
    devilRoster=next;
    UnlockCdApiDevils();
}
}

extern "C" __declspec(dllexport) uint32_t CdApiReadDevilRosterV1(CdApiDevilRosterV1* out, uint32_t size) {
    if (!out || size != sizeof(*out)) return CDAPI_INVALID_ARGUMENT;
    if (!LockCdApiDevils()) return CDAPI_BUSY;
    const bool ready = devilRoster.revision != 0;
    if (ready) *out = devilRoster;
    UnlockCdApiDevils();
    return ready ? CDAPI_OK : CDAPI_NOT_READY;
}

#ifdef CDAPI_EXTENSIONS
uint32_t CdApiReadMenuSkill(uint32_t,CdApiDevilSkillV1*);
#endif
extern "C" __declspec(dllexport) uint32_t CdApiReadDevilSkillV1(uint32_t id, CdApiDevilSkillV1* out, uint32_t size) {
    if (!out || size != sizeof(*out) || !id) return CDAPI_INVALID_ARGUMENT;
#ifdef CDAPI_EXTENSIONS
    if (id>=128 && id<160) return CdApiReadMenuSkill(id,out);
#endif
    if (!LockCdApiDevils()) return CDAPI_BUSY;
    const auto result = !devilSkillCount ? CDAPI_NOT_READY :
        id >= devilSkillCount || !devilSkills[id].type ? CDAPI_NOT_FOUND : CDAPI_OK;
    if (result == CDAPI_OK) *out = devilSkills[id];
    UnlockCdApiDevils();
    return result;
}

extern "C" __declspec(dllexport) uint32_t CdApiReadDevilEvolutionRuleV1(
    uint32_t form, uint32_t index, CdApiDevilEvolutionRuleV1* out, uint32_t size) {
    if (!out || size != sizeof(*out) || !form) return CDAPI_INVALID_ARGUMENT;
    if (!LockCdApiDevils()) return CDAPI_BUSY;
    const auto result=!devilSkillCount ? CDAPI_NOT_READY :
        form>=kDevilFormCapacity || index>=devilRuleCounts[form] ? CDAPI_NOT_FOUND : CDAPI_OK;
    if (result==CDAPI_OK) *out=devilRules[form][index];
    UnlockCdApiDevils();
    return result;
}

extern "C" __declspec(dllexport) uint32_t CdApiReadDevilEventV1(uint32_t after, CdApiDevilEventV1* out, uint32_t size) {
    if (!out || size != sizeof(*out)) return CDAPI_INVALID_ARGUMENT;
    if (!LockCdApiDevils()) return CDAPI_BUSY;
    const bool available = after<devilEventSequence;
    if (available) {
        const auto oldest = devilEventSequence>kDevilEventCapacity ? devilEventSequence-kDevilEventCapacity+1 : 1;
        const auto next = after+1<oldest ? oldest : after+1;
        *out = devilEvents[(next-1)%kDevilEventCapacity];
    }
    UnlockCdApiDevils();
    return available ? CDAPI_OK : CDAPI_NOT_FOUND;
}
