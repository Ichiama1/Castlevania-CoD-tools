#define CDAPI_FREESTANDING
#include "../cdapi/cdapi.h"
#undef CDAPI_FREESTANDING
#include "../cdapi/content_id_format.h"

X86_EXTERN_FUNC(__imp__sub_00014CD0);
X86_EXTERN_FUNC(__imp__sub_00036970);
X86_EXTERN_FUNC(__imp__sub_00336860);
X86_EXTERN_FUNC(__imp__sub_002A15E0);

struct CdmfFindData {
    uint32_t fields[11];
    wchar_t name[260], alternate[14];
};
static_assert(sizeof(CdmfFindData) == 592);

extern "C" {
__declspec(dllimport) void* __stdcall CreateFileW(const wchar_t*, uint32_t, uint32_t,
                                                void*, uint32_t, uint32_t, void*);
__declspec(dllimport) int __stdcall ReadFile(void*, void*, uint32_t, uint32_t*, void*);
__declspec(dllimport) int __stdcall GetFileSizeEx(void*, int64_t*);
__declspec(dllimport) int __stdcall CloseHandle(void*);
__declspec(dllimport) void __stdcall OutputDebugStringA(const char*);
__declspec(dllimport) void* __stdcall FindFirstFileW(const wchar_t*, CdmfFindData*);
__declspec(dllimport) int __stdcall FindNextFileW(void*, CdmfFindData*);
__declspec(dllimport) int __stdcall FindClose(void*);
}

namespace {
constexpr uint32_t kDAR = 0x82734927;
constexpr uint32_t kDeclaration = 0x43444D46;
constexpr unsigned kWeaponCount = 87;
constexpr unsigned kRowBytes = 0xC8;
constexpr uint32_t kWeaponInventory = 0xB2A350;
constexpr unsigned kWeaponInventorySlots = 0x15C / 4;
constexpr unsigned kAxeMoves = 6, kSwordMoves = 8;
constexpr unsigned kMaxWeapons = 9, kMaxDeclarations = 32;
constexpr uint32_t kAxeProfile = 1, kSwordProfile = 2;

struct MoveTiming {
    uint16_t duration, holdStart, holdEnd, impacts;
    uint16_t hit[4];
};

struct WeaponDeclaration {
    char magic[4];
    uint32_t version, item, templateIndex;
    uint32_t modelSlot, iconSlot;
    uint32_t model, modelTexture, auxiliary, icon, iconTexture;
    uint32_t nameId, descriptionId, modelBytes, iconBytes, grant;
    uint32_t motionFirst, motionCount, attack;
    char modelFile[32], iconFile[32], name[32], description[96];
    MoveTiming timing[kSwordMoves];
    float groundPoints[4][2];
    uint32_t profile;
    char contentId[CDAPI_CONTENT_ID_CAPACITY_V1];
};
constexpr unsigned kLegacyTimingEnd = 364, kLegacyBytes = 396, kDeclarationV3Bytes = 432;
static_assert(__builtin_offsetof(WeaponDeclaration, contentId) == kDeclarationV3Bytes);
static_assert(sizeof(WeaponDeclaration) == kDeclarationV3Bytes + CDAPI_CONTENT_ID_CAPACITY_V1);
struct CatalogEntry {
    WeaponDeclaration weapon;
    uint32_t row, donor, icon, text, probe;
    bool loaded;
    bool identityPublished;
};
CatalogEntry catalog[kMaxWeapons]{};
unsigned weaponCount = 0;
uint32_t publishedTable = 0;
const void* const invalidHandle = reinterpret_cast<void*>(~uintptr_t(0));

uint32_t U32(const uint8_t* p) {
    return uint32_t(p[0]) | uint32_t(p[1]) << 8 | uint32_t(p[2]) << 16 | uint32_t(p[3]) << 24;
}

bool ReadPrefix(const wchar_t* path, uint8_t* buffer, uint32_t bytes, uint32_t& size) {
    auto* file = CreateFileW(path, 0x80000000u, 1, nullptr, 3, 0x80, nullptr);
    if (file == invalidHandle) return false;
    int64_t length = 0;
    uint32_t read = 0;
    const bool ok = GetFileSizeEx(file, &length) && length >= bytes && length <= 16 * 1024 * 1024 &&
                    ReadFile(file, buffer, bytes, &read, nullptr) && read == bytes;
    CloseHandle(file);
    if (ok) size = uint32_t(length);
    return ok;
}

bool IsDar(const uint8_t* data, uint32_t length) {
    return U32(data) == kDAR && U32(data + 8) == length && U32(data + 20) == 32;
}

template <unsigned N>
bool ValidText(const char (&value)[N]) {
    for (unsigned i = 0; i < N; ++i) {
        if (!value[i]) return i != 0;
        if ((value[i] < 32 || value[i] > 126) && value[i] != '\n') return false;
    }
    return false;
}

bool AssetPath(const char (&name)[32], wchar_t (&path)[48]) {
    constexpr wchar_t prefix[] = L"assets/data/";
    for (unsigned i = 0; i < 12; ++i) path[i] = prefix[i];
    for (unsigned i = 0; i < 32; ++i) {
        const char c = name[i];
        path[12+i] = c;
        if (!c) return i > 4 && name[i-4] == '.' && name[i-3] == 'd' &&
                                  name[i-2] == 'a' && name[i-1] == 'r';
        if (!((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '-' ||
              c == '_' || (c == '.' && i > 0 && name[i-1] != '.'))) return false;
    }
    return false;
}

bool CheckPack(const char (&name)[32], uint32_t length, const uint32_t* ids,
               const uint32_t* types, unsigned required) {
    wchar_t path[48];
    uint8_t raw[640];
    uint32_t size;
    if (!AssetPath(name, path) || !ReadPrefix(path, raw, sizeof(raw), size) ||
        size != length || !IsDar(raw, size)) return false;
    const auto count = U32(raw + 16);
    if (count != required) return false;
    uint32_t seen = 0;
    uint32_t end = (32 + 16 * count + 127) & ~127u;
    for (unsigned index = 0; index < count; ++index) {
        const uint32_t at = 32 + index * 16;
        const auto id = U32(raw + at);
        const auto type = U32(raw + at + 4);
        const auto offset = U32(raw + at + 8);
        const auto bytes = U32(raw + at + 12);
        if (offset > size - at) return false;
        const auto start = at + offset;
        if (start < end || start % 128 || !bytes || bytes > size-start) return false;
        end = start + bytes;
        for (unsigned j = 0; j < index; ++j)
            if (U32(raw + 32 + 16*j) == id) return false;
        for (unsigned j = 0; j < required; ++j) {
            if (id != ids[j]) continue;
            if (type != types[j]) return false;
            seen |= 1u << j;
        }
    }
    return seen == (1u << required)-1;
}

struct LegacyIdentity {
    uint32_t item;
    char file[32], model[32], icon[32], id[CDAPI_CONTENT_ID_CAPACITY_V1];
};

constexpr LegacyIdentity kLegacyIdentities[] = {
    {0x179, "cdmf-aurea.dar", "playespadaoriginal.dar", "embgiconespadaoriginal.dar", "cdmf:aurea"},
    {0x17A, "cdmf-vigilia.dar", "playvigilia.dar", "embgiconvigilia.dar", "cdmf:vigilia"},
    {0x17B, "cdmf-vesper.dar", "playvesper.dar", "embgiconvesper.dar", "cdmf:vesper"},
};

bool ReadContentId(const char (&file)[32], WeaponDeclaration& weapon) {
    using cdapi_detail::IdLength;
    using cdapi_detail::SameText;
    const auto length = IdLength(weapon.contentId);
    if (weapon.version == 4 && !cdapi_detail::ValidContentId(weapon.contentId, length))
        return false;
    for (const auto& known : kLegacyIdentities) {
        const bool sameItem = weapon.item == known.item;
        const bool sameId = SameText(known.id, weapon.contentId, length);
        if (!sameItem && !sameId) continue;
        const bool legacyVigilia = known.item == 0x17A &&
            SameText(file, "cdmf-items.dar", sizeof("cdmf-items.dar") - 1);
        const bool knownPack = (legacyVigilia || SameText(file, known.file, IdLength(known.file))) &&
            SameText(weapon.modelFile, known.model, IdLength(known.model)) &&
            SameText(weapon.iconFile, known.icon, IdLength(known.icon));
        if (weapon.version == 4) return knownPack && sameItem && sameId;
        if (knownPack && sameItem)
            for (unsigned i = 0; i < sizeof(known.id); ++i) weapon.contentId[i] = known.id[i];
        return true;
    }
    return true;
}

bool ReadDeclaration(const wchar_t* path, const char (&file)[32], WeaponDeclaration& weapon) {
    uint8_t raw[640];
    uint32_t size;
    if (!ReadPrefix(path, raw, sizeof(raw), size) ||
        !IsDar(raw, size) || U32(raw+16) != 1 || U32(raw+32) != 1 ||
        U32(raw+36) != kDeclaration || U32(raw+40) != 96 ||
        U32(raw+128) != 0x464D4443) return false;
    auto* target = reinterpret_cast<uint8_t*>(&weapon);
    const auto version = U32(raw+132);
    const auto bytes = U32(raw+44);
    if (version == 2 && bytes == kLegacyBytes) {
        for (unsigned i=0; i<kLegacyTimingEnd; ++i) target[i] = raw[128+i];
        auto* ground = reinterpret_cast<uint8_t*>(weapon.groundPoints);
        for (unsigned i=0; i<sizeof(weapon.groundPoints); ++i) ground[i] = raw[128+kLegacyTimingEnd+i];
        weapon.profile = weapon.motionCount ? kAxeProfile : 0;
    } else if ((version == 3 && bytes == kDeclarationV3Bytes) ||
               (version == 4 && bytes == sizeof(weapon))) {
        for (unsigned i=0; i<bytes; ++i) target[i] = raw[128+i];
    } else {
        return false;
    }
    if (weapon.item < 0x179 || weapon.item > 0x18F ||
        weapon.templateIndex >= kWeaponCount || weapon.modelSlot < 0x51E ||
        weapon.modelSlot > 0x52F || weapon.iconSlot < 0x51E || weapon.iconSlot > 0x52F ||
        weapon.modelSlot == weapon.iconSlot || weapon.grant > 1 ||
        weapon.nameId < 0x7000 || weapon.nameId > 0x70FF ||
        weapon.descriptionId < 0x7000 || weapon.descriptionId > 0x70FF ||
        weapon.nameId == weapon.descriptionId ||
        weapon.attack > 500 ||
        !ValidText(weapon.name) || !ValidText(weapon.description) || !ReadContentId(file, weapon))
        return false;
    uint32_t modelKeys[3+kSwordMoves] = {weapon.model,weapon.modelTexture};
    uint32_t modelTypes[3+kSwordMoves] = {14,2};
    unsigned modelCount = 2;
    if (weapon.auxiliary) modelKeys[modelCount++] = weapon.auxiliary;
    if (weapon.motionCount) {
        if ((weapon.profile != kAxeProfile && weapon.profile != kSwordProfile) ||
            weapon.motionCount != (weapon.profile == kAxeProfile ? kAxeMoves : kSwordMoves) ||
            weapon.motionFirst<0x3D00 || weapon.motionFirst>0x3E00-weapon.motionCount) return false;
        for (unsigned i=0; i<weapon.motionCount; ++i) {
            const auto& move=weapon.timing[i];
            if (!move.impacts || move.impacts>3 || !move.duration || move.duration>=254 ||
                move.holdStart>move.holdEnd || move.holdEnd>move.duration) return false;
            if (weapon.profile == kSwordProfile &&
                (move.impacts != 1 || move.hit[0] < 9 || move.hit[0] >= move.duration - 2 ||
                 move.holdStart != move.hit[0] || move.holdEnd != move.duration - 2)) return false;
            for (unsigned h=0; h<move.impacts; ++h)
                if (!move.hit[h] || move.hit[h]>move.holdStart ||
                    (weapon.profile == kAxeProfile && move.hit[h]==move.holdStart) ||
                    (h && move.hit[h]<=move.hit[h-1]))
                    return false;
            modelKeys[modelCount]=weapon.motionFirst+i;
            modelTypes[modelCount++]=18;
        }
        if (weapon.profile == kAxeProfile &&
            (!weapon.auxiliary || weapon.timing[3].impacts!=2 || weapon.timing[5].impacts!=3)) return false;
        for (const auto& point : weapon.groundPoints)
            for (float coordinate : point)
                if (!(coordinate>=-800.f && coordinate<=800.f)) return false;
    } else if (weapon.motionFirst || weapon.profile) {
        return false;
    }
    const uint32_t iconKeys[] = {weapon.icon,weapon.iconTexture};
    uint32_t keys[5+kSwordMoves] = {iconKeys[0],iconKeys[1]};
    for (unsigned i=0; i<modelCount; ++i) keys[i+2] = modelKeys[i];
    for (unsigned i=0; i<modelCount+2; ++i) {
        if (keys[i] < 0x3D00 || keys[i] > 0x3DFF) return false;
        for (unsigned j=0; j<i; ++j)
            if (keys[i] == keys[j]) return false;
    }
    const uint32_t iconTypes[] = {4,2};
    return CheckPack(weapon.modelFile, weapon.modelBytes, modelKeys, modelTypes, modelCount) &&
           CheckPack(weapon.iconFile, weapon.iconBytes, iconKeys, iconTypes, 2);
}

uint32_t CallGame(X86Context& ctx, uint8_t* base, void (*fn)(X86Context&,uint8_t*),
                  uint32_t arg, uint32_t second=0) {
    auto call = ctx;
    call.esp -= 256;
    X86_MEM32(call.esp) = 0;
    X86_MEM32(call.esp + 4) = arg;
    X86_MEM32(call.esp + 8) = second;
    fn(call, base);
    return call.eax;
}

uint32_t MakePath(X86Context& ctx, uint8_t* base, const char (&name)[32]) {
    const auto addr = CallGame(ctx, base, __imp__sub_00014CD0, 4+5+32);
    if (!addr) return 0;
    X86_MEM32(addr) = 0;
    constexpr char prefix[] = "data\\";
    for (unsigned i=0; i<5; ++i) X86_MEM8(addr+4+i) = prefix[i];
    for (unsigned i=0; i<32; ++i) X86_MEM8(addr+9+i) = name[i];
    return addr;
}
bool HasResource(const WeaponDeclaration& weapon, uint32_t id) {
    return id && (id == weapon.model || id == weapon.modelTexture || id == weapon.auxiliary ||
                  id == weapon.icon || id == weapon.iconTexture ||
                  (id >= weapon.motionFirst && id - weapon.motionFirst < weapon.motionCount));
}

bool Conflicts(const WeaponDeclaration& a, const WeaponDeclaration& b) {
    if (a.item == b.item || a.modelSlot == b.modelSlot || a.modelSlot == b.iconSlot ||
        a.iconSlot == b.modelSlot || a.iconSlot == b.iconSlot ||
        a.nameId == b.nameId || a.nameId == b.descriptionId ||
        a.descriptionId == b.nameId || a.descriptionId == b.descriptionId) return true;
    const uint32_t ids[] = {a.model, a.modelTexture, a.auxiliary, a.icon, a.iconTexture};
    for (auto id : ids) if (HasResource(b, id)) return true;
    for (unsigned i = 0; i < a.motionCount; ++i)
        if (HasResource(b, a.motionFirst + i)) return true;
    return false;
}

void ReadCatalog() {
    static WeaponDeclaration declarations[kMaxDeclarations]{};
    bool conflict[kMaxDeclarations]{};
    unsigned count = 0;
    CdmfFindData data{};
    auto* scan = FindFirstFileW(L"assets/data/cdmf-*.dar", &data);
    if (scan == invalidHandle) return;
    bool overflow = false;
    do {
        if (data.fields[0] & 0x10) continue;
        char name[32]{};
        unsigned i = 0;
        while (i < sizeof(name)-1 && data.name[i] && data.name[i] <= 127) {
            name[i] = char(data.name[i]);
            ++i;
        }
        wchar_t path[48]{};
        if (data.name[i] || !AssetPath(name, path)) continue;
        if (count == kMaxDeclarations) { overflow = true; break; }
        declarations[count] = {};
        if (!ReadDeclaration(path, name, declarations[count])) {
            OutputDebugStringA("CDMF: invalid weapon DAR\n");
            continue;
        }
        ++count;
    } while (FindNextFileW(scan, &data));
    FindClose(scan);
    if (overflow) {
        OutputDebugStringA("CDMF: too many weapon DARs\n");
        return;
    }
    for (unsigned i = 0; i < count; ++i)
        for (unsigned j = 0; j < i; ++j) {
            const auto& id = declarations[i].contentId;
            if (id[0] && cdapi_detail::SameText(declarations[j].contentId, id, cdapi_detail::IdLength(id))) {
                conflict[i] = conflict[j] = true;
                OutputDebugStringA("CDMF: duplicate stable content ID\n");
            } else if (Conflicts(declarations[i], declarations[j])) {
                conflict[i] = conflict[j] = true;
                OutputDebugStringA("CDMF: duplicate weapon, descriptor, text or resource ID\n");
            }
        }
    // Stable table rows and inventory insertion order regardless of enumeration order.
    for (uint32_t item = 0x179; item <= 0x18F; ++item)
        for (unsigned i = 0; i < count; ++i)
            if (!conflict[i] && declarations[i].item == item && weaponCount < kMaxWeapons)
                catalog[weaponCount++].weapon = declarations[i];
}

CatalogEntry* FindWeapon(uint32_t item) {
    for (unsigned i = 0; i < weaponCount; ++i)
        if (catalog[i].row && catalog[i].weapon.item == item) return &catalog[i];
    return nullptr;
}

bool HasCdmfWeapon(uint8_t* base, uint32_t item) {
    if (X86_MEM32(0xB2CD64) == item) return true;
    // The native count helper takes a category. The weapon inventory
    // stores the actual 16-bit item ID and quantity for each occupied slot.
    for (unsigned i = 0; i < kWeaponInventorySlots; ++i) {
        const auto slot = kWeaponInventory + i*4;
        if (X86_MEM16(slot) == item && X86_MEM16(slot+2)) return true;
    }
    return false;
}
}

uint32_t CdmfItemIndex(uint32_t item) {
    const auto* entry = FindWeapon(item);
    return entry ? entry->row : 0;
}

uint32_t CdmfIcon(uint32_t item) {
    const auto* entry = FindWeapon(item);
    return entry ? entry->icon : 0;
}

uint32_t CdmfText(uint32_t id) {
    for (unsigned i = 0; i < weaponCount; ++i) {
        const auto& entry = catalog[i];
        if (!entry.row) continue;
        if (id == entry.weapon.nameId) return entry.text;
        if (id == entry.weapon.descriptionId) return entry.text + sizeof(entry.weapon.name);
    }
    return 0;
}

void RegisterCdmfWeapon(X86Context& ctx, uint8_t* base) {
    static bool checked = false;
    if (!checked) {
        checked = true;
        ReadCatalog();
    }
    if (!weaponCount) return;
    const auto tables = X86_MEM32(0xB23E30);
    if (!tables) return;
    const auto original = X86_MEM32(tables + 4);
    if (!original || original == publishedTable || X86_MEM32(original+0xAC) != 0x2C5 ||
        X86_MEM32(original+36) != 0x5E2) return;

    const auto table = CallGame(ctx, base, __imp__sub_00014CD0, (kWeaponCount+weaponCount)*kRowBytes+32*weaponCount);
    if (!table) return;
    unsigned rows = 0;
    for (unsigned i = 0; i < weaponCount; ++i) {
        auto& entry = catalog[i];
        entry.row = 0;
        const auto& weapon = entry.weapon;
        const auto source = original + weapon.templateIndex*kRowBytes;
        const auto donor = X86_MEM32(source+0xAC);
        if (donor < 1 || donor >= 0x51E) continue;
        if (!entry.text) {
            if (X86_MEM32(0x4C95F0 + weapon.modelSlot*4) ||
                X86_MEM32(0x4C95F0 + weapon.iconSlot*4)) continue;
            const auto modelPath = MakePath(ctx, base, weapon.modelFile);
            const auto iconPath = MakePath(ctx, base, weapon.iconFile);
            const auto text = CallGame(ctx, base, __imp__sub_00014CD0, sizeof(weapon.name)+sizeof(weapon.description));
            if (!modelPath || !iconPath || !text) continue;
            for (unsigned j=0; j<sizeof(weapon.name); ++j) X86_MEM8(text+j) = weapon.name[j];
            for (unsigned j=0; j<sizeof(weapon.description); ++j)
                X86_MEM8(text+sizeof(weapon.name)+j) = weapon.description[j];
            X86_MEM32(0x4C95F0 + weapon.modelSlot*4) = weapon.modelBytes;
            X86_MEM32(0x4CB4A8 + weapon.modelSlot*4) = modelPath;
            X86_MEM32(0x4C95F0 + weapon.iconSlot*4) = weapon.iconBytes;
            X86_MEM32(0x4CB4A8 + weapon.iconSlot*4) = iconPath;
            entry.text = text;
        }
        entry.donor = donor;
        entry.row = kWeaponCount + rows++;
        const auto item = table + entry.row*kRowBytes;
        for (unsigned j=0; j<kRowBytes; j+=4) X86_MEM32(item+j) = X86_MEM32(source+j);
        X86_MEM32(item+36) = weapon.nameId;
        X86_MEM32(item+40) = weapon.descriptionId;
        X86_MEM32(item+19*4) = 0;
        if (weapon.attack) X86_MEM32(item+25*4) = weapon.attack;
        X86_MEM32(item+0xAC) = weapon.modelSlot;
        X86_MEM32(item+0xB0) = weapon.model;
        if (weapon.auxiliary) X86_MEM32(item+0xB4) = weapon.auxiliary;
    }
    if (!rows) return;
    for (unsigned i=0; i<kWeaponCount*kRowBytes; i+=4) X86_MEM32(table+i) = X86_MEM32(original+i);
    for (unsigned i=0; i<weaponCount; ++i) {
        auto& entry = catalog[i];
        if (!entry.row) continue;
        // Probe layout follows the final published row, with 32 bytes per registered item.
        entry.probe = table + (kWeaponCount+rows)*kRowBytes + (entry.row-kWeaponCount)*32;
        for (unsigned j=0; j<32; j+=4) X86_MEM32(entry.probe+j)=0;
    }
    X86_MEM32(tables+4) = table;
    publishedTable = table;
}

void LoadCdmfWeapon(X86Context& ctx, uint8_t* base) {
    static bool loading = false;
    if (loading || !publishedTable || ctx.esp < 0x10000 || X86_MEM32(0xB25518)) return;
    const auto handle = X86_MEM32(0xB41394);
    if (handle < 0x10000 || (X86_MEM8(handle+0xEE) & 0x18) != 0x18) return;
    const auto index = int16_t(X86_MEM16(handle+0x144));
    if (index < 0 || index >= 128 || X86_MEM16(handle+0x146+index*2) != 2) return;
    const auto equipped = X86_MEM32(0xB413A4);
    if (!equipped || equipped > 0x52F || !X86_MEM32(0x99A760 + equipped*8) ||
        X86_MEM8(0x99E4DC) || !X86_MEM32(0xB241D8)) return;
    const auto stockIcon = X86_MEM32(0xB241D8) + 24;
    if (X86_MEM16(stockIcon+2) != 0x20B9) return;
    loading = true;
    for (unsigned i=0; i<weaponCount; ++i) {
        auto& entry = catalog[i];
        if (!entry.row || entry.loaded) continue;
        const auto& weapon = entry.weapon;
        const uint32_t slots[] = {entry.donor, weapon.modelSlot, weapon.iconSlot};
        for (const auto slot : slots)
            if (!X86_MEM32(0x99A760 + slot*8)) CallGame(ctx, base, __imp__sub_00036970, slot);
        if (!X86_MEM32(0x99A760+weapon.modelSlot*8) || !X86_MEM32(0x99A760+weapon.iconSlot*8)) continue;
        const auto icon = CallGame(ctx, base, __imp__sub_00014CD0, 16);
        if (!icon) continue;
        for (unsigned j=0; j<16; j+=4) X86_MEM32(icon+j) = X86_MEM32(stockIcon+j);
        X86_MEM16(icon+2) = uint16_t(weapon.icon);
        X86_MEM16(icon+14) = uint16_t(weapon.iconSlot);
        entry.icon = icon;
        entry.loaded = true;
        if (weapon.grant && !HasCdmfWeapon(base, weapon.item))
            CallGame(ctx, base, __imp__sub_00336860, weapon.item, 1);
    }
    loading = false;
}

#include "weapon_motion.h"
