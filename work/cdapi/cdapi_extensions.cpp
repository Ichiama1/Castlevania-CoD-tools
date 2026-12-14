#include <cstdint>
#define CDAPI_FREESTANDING
#include "cdapi_gameplay.h"
#include "extensions_win32.h"
struct X86Context;
void CdApiBindGameplay(X86Context*,uint8_t*,bool);
uint32_t DeclareDevilForm(const CdApiDevilModuleV2&);
void TeachMenuCommands(uint8_t*,const CdApiDevilModuleV2&);
uint32_t NativeMenuAvailable(uint32_t,uint32_t);
uint32_t NativeInventory(CdApiInventoryV2*,uint32_t);
uint32_t NativeChangeItem(uint32_t,int32_t);
uint32_t NativeEquip(uint32_t,uint32_t);
uint32_t NativeUnlock(uint32_t,uint32_t*);
uint32_t NativeEvolutionRule(const CdApiDevilEvolutionRuleV1*);
uint32_t NativeSpawn(uint32_t,float,float,float,uint32_t,uint32_t*);
uint32_t NativeMapRooms(uint32_t,uint8_t*,uint32_t,uint32_t*);
uint32_t NativeProgress(uint32_t*);
uint32_t NativeRegisterType(uint32_t,const char*,uint32_t,uint32_t);
uint32_t NativeReadHit(uint32_t,CdApiHitV2*,uint32_t);
uint32_t NativeDamagePercent(uint32_t,uint32_t);
uint32_t NativeCompanion(uint32_t*,uint32_t*,uint32_t);
uint32_t NativeEnemyHP(uint32_t,float*);
uint32_t NativeRemove(uint32_t);

namespace {
constexpr unsigned maxMods = 64, pathCapacity = 260, maxCallBytes = 65536;
constexpr wchar_t packages[] = L"\\assets\\data\\cdapi";
constexpr wchar_t storage[] = L"\\hdd\\cdapi";
void* const invalid = reinterpret_cast<void*>(~uintptr_t(0));
struct Path {
    wchar_t value[pathCapacity]{};
    unsigned end = 0;
    bool add(const wchar_t* part) {
        while (*part) {
            if (end + 1 >= pathCapacity) return false;
            value[end++] = *part++;
        }
        value[end] = 0;
        return true;
    }
    bool leaf(const char* part) {
        if (!add(L"\\")) return false;
        while (*part) {
            if (end + 1 >= pathCapacity) return false;
            value[end++] = *part++;
        }
        value[end] = 0;
        return true;
    }
};
Path root, logPath;
struct Module {
    const CdApiExtensionV1* api;
    const CdApiExtensionV2* descriptor;
    enum State { pending, visiting, active, failed } state;
    bool inside;
    uint32_t passiveId,passiveForm;
    bool casting;
    const CdApiDevilModuleV2* devils;
};
Module modules[maxMods]{};
struct MenuBinding { Module* owner; const CdApiMenuCommandV2* command; };
MenuBinding menus[32]{};
unsigned count, gameThread;
bool ready;
Module* current;

bool equal(const char* a, const char* b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}
// Single canonical lowercase name. Windows device names are reserved even with a suffix.
bool validName(const char* s) {
    if (!s || !*s || *s == '.') return false;
    unsigned n = 0, stem = 0;
    while (s[n]) {
        char c = s[n];
        if (n >= 63 || !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                           c == '-' || c == '_' || c == '.')) return false;
        if (!stem && c == '.') stem = n;
        ++n;
    }
    if (s[n-1] == '.') return false;
    if (!stem) stem = n;
    const char* reservedNames[] = {"con","prn","aux","nul"};
    if (stem == 3)
        for (const char* reserved : reservedNames)
            if (s[0]==reserved[0] && s[1]==reserved[1] && s[2]==reserved[2]) return false;
    return !(stem == 4 && s[3] >= '1' && s[3] <= '9' &&
             ((s[0]=='c' && s[1]=='o' && s[2]=='m') || (s[0]=='l' && s[1]=='p' && s[2]=='t')));
}

struct Line {
    char data[768]{};
    unsigned used = 0;
    void add(const char* s) {
        while (*s && used + 2 < sizeof(data)) {
            char c = *s++;
            data[used++] = static_cast<unsigned char>(c) < 32 ? ' ' : c;
        }
    }
    void number(uint32_t n) {
        if (n >= 10) number(n / 10);
        char digit[] = {char('0' + n % 10), 0};
        add(digit);
    }
};
uint32_t report(const char* id, const char* operation, uint32_t result,
                const char* detail = "", uint32_t os = 0, const char* severity = "ERROR") {
    Line line;
    line.add("[CDAPI "); line.add(severity); line.add("] "); line.add(id); line.add(" ");
    line.add(operation); line.add(" result="); line.number(result);
    if (os) { line.add(" win32="); line.number(os); }
    if (*detail) { line.add(" "); line.add(detail); }
    line.data[line.used++] = '\n';
    OutputDebugStringA(line.data);
    if (logPath.end) {
        auto file = CreateFileW(logPath.value, 4, 7, nullptr, 4, 0x80, nullptr);
        if (file != invalid) {
            uint32_t written;
            WriteFile(file, line.data, line.used, &written, nullptr);
            CloseHandle(file);
        }
    }
    return result;
}

bool directory(const Path& path, bool create = false) {
    if (create && !CreateDirectoryW(path.value, nullptr) && GetLastError() != 183) return false;
    auto attr = GetFileAttributesW(path.value);
    return attr != ~0u && (attr & (0x400u | 16u)) == 16u;
}
bool context() { return GetCurrentThreadId() == __atomic_load_n(&gameThread,__ATOMIC_ACQUIRE) && current; }
uint32_t failure(const char* op, uint32_t result, const char* detail = "", uint32_t os = 0) {
    return report(current->api->id, op, result, detail, os);
}
uint32_t modLog(uint32_t level, const char* message) {
    if (!context()) return CDAPI_NOT_READY;
    if (level > CDAPI_LOG_ERROR || !message) return failure("log", CDAPI_INVALID_ARGUMENT);
    const char* levels[] = {"INFO","WARN","ERROR"};
    return report(current->api->id, "log", CDAPI_OK, message, 0, levels[level]);
}

uint32_t filePath(bool asset, const char* name, bool create, Path& path) {
    const char* op = asset ? "resource" : "storage";
    if (!validName(name)) return failure(op, CDAPI_INVALID_ARGUMENT, "invalid key");
    path = root;
    if (!asset) {
        if (!path.add(L"\\hdd")) return failure(op, CDAPI_CAPACITY_EXCEEDED);
        if (create && !directory(path, true)) return failure(op, CDAPI_IO_ERROR, name, GetLastError());
        if (!path.add(L"\\cdapi")) return failure(op, CDAPI_CAPACITY_EXCEEDED);
    } else if (!path.add(packages)) return failure(op, CDAPI_CAPACITY_EXCEEDED);
    if (create && !directory(path, true)) return failure(op, CDAPI_IO_ERROR, name, GetLastError());
    if (!path.leaf(current->api->id)) return failure(op, CDAPI_CAPACITY_EXCEEDED);
    if (create && !directory(path, true)) return failure(op, CDAPI_IO_ERROR, name, GetLastError());
    if (asset && !path.add(L"\\resources")) return failure(op, CDAPI_CAPACITY_EXCEEDED);
    return CDAPI_OK;
}
uint32_t read(bool asset, const char* name, void* output, uint32_t cap, uint32_t* size) {
    if (!context()) return CDAPI_NOT_READY;
    const char* op = asset ? "read_resource" : "read_data";
    if (!size || (!output && cap)) return failure(op, CDAPI_INVALID_ARGUMENT);
    *size = 0;
    Path path;
    if (auto error = filePath(asset, name, false, path)) return error;
    if (!path.leaf(name)) return failure(op, CDAPI_CAPACITY_EXCEEDED, name);
    auto file = CreateFileW(path.value, 0x80000000u, 5, nullptr, 3, 0x80, nullptr);
    if (file == invalid) {
        auto os = GetLastError();
        if (os == 2 || os == 3)
            return report(current->api->id,op,CDAPI_NOT_FOUND,name,os,asset ? "ERROR" : "INFO");
        return failure(op, CDAPI_IO_ERROR, name, os);
    }
    int64_t bytes = 0;
    uint32_t result = CDAPI_OK, os = 0, got = 0;
    if (!GetFileSizeEx(file, &bytes)) { result = CDAPI_IO_ERROR; os = GetLastError(); }
    else if (bytes < 0 || bytes > CDAPI_MAX_FILE_BYTES) result = CDAPI_CAPACITY_EXCEEDED;
    else {
        *size = uint32_t(bytes);
        if (output && cap < *size) result = CDAPI_CAPACITY_EXCEEDED;
        else if (output && *size && (!ReadFile(file, output, *size, &got, nullptr) || got != *size)) {
            result = CDAPI_IO_ERROR; os = GetLastError();
        }
    }
    CloseHandle(file);
    return result ? failure(op, result, name, os) : result;
}
uint32_t resource(const char* k, void* out, uint32_t cap, uint32_t* n) { return read(true,k,out,cap,n); }
uint32_t data(const char* k, void* out, uint32_t cap, uint32_t* n) { return read(false,k,out,cap,n); }

uint32_t writeData(const char* key, const void* bytes, uint32_t size) {
    if (!context()) return CDAPI_NOT_READY;
    if ((!bytes && size) || size > CDAPI_MAX_FILE_BYTES) return failure("write_data", CDAPI_INVALID_ARGUMENT);
    Path folder;
    if (auto error = filePath(false,key,true,folder)) return error;
    Path path = folder;
    if (!path.leaf(key) || folder.end > pathCapacity - 16) return failure("write_data", CDAPI_CAPACITY_EXCEEDED);
    wchar_t temp[pathCapacity];
    // Keys cannot begin with a dot, so temporary names never alias a public key.
    if (!GetTempFileNameW(folder.value, L".ct", 0, temp)) return failure("write_data", CDAPI_IO_ERROR,key,GetLastError());
    auto file = CreateFileW(temp, 0x40000000u, 0, nullptr, 3, 0x80, nullptr);
    uint32_t os = 0, written = 0;
    if (file == invalid) os = GetLastError();
    else {
        if ((size && (!WriteFile(file,bytes,size,&written,nullptr) || written != size)) || !FlushFileBuffers(file))
            os = GetLastError() ? GetLastError() : 29;
        CloseHandle(file);
    }
    if (!os && MoveFileExW(temp,path.value,9)) return CDAPI_OK;
    if (!os) os = GetLastError();
    DeleteFileW(temp);
    return failure("write_data",CDAPI_IO_ERROR,key,os);
}
Module* find(const char* id) {
    for (unsigned i = 0; i < count; ++i)
        if (modules[i].state == Module::active && equal(id, modules[i].api->id)) return &modules[i];
    return nullptr;
}
uint32_t version(const char* id, uint32_t* value) {
    if (!context() || !ready) return CDAPI_NOT_READY;
    if (!validName(id) || !value) return failure("service_version",CDAPI_INVALID_ARGUMENT);
    auto mod = find(id);
    if (!mod || !mod->api->invoke) return failure("service_version",CDAPI_NOT_FOUND,id);
    *value = mod->api->service_version;
    return CDAPI_OK;
}

extern const CdApiHostV2 host;
extern const CdApiHostV1 legacyHost;
uint32_t cast(const char* name) {
    if (!context() || !ready) return CDAPI_NOT_READY;
    if (!validName(name) || !current->descriptor) return CDAPI_INVALID_ARGUMENT;
    if (current->casting) return CDAPI_BUSY;
    auto& desc=*current->descriptor;
    for (unsigned i=0;i<desc.ability_count;++i) {
        const auto& skill=desc.abilities[i];
        if (skill.kind!=CDAPI_DEVIL_SKILL_COMMAND || !equal(skill.name,name)) continue;
        uint32_t id=0,form=0;
        if (auto result=NativeCompanion(&id,&form,0)) return result;
        if (!id || form!=skill.form) return CDAPI_NOT_READY;
        if (auto result=NativeCompanion(&id,&form,skill.heart_cost)) return result;
        current->casting=true;
        skill.effect(&host.core,id,CDAPI_CAST);
        current->casting=false;
        return CDAPI_OK;
    }
    return CDAPI_NOT_FOUND;
}
void updatePassives(Module& mod,uint32_t id,uint32_t form) {
    if (id==mod.passiveId && form==mod.passiveForm) return;
    const auto& desc=*mod.descriptor;
    const CdApiAbilityPhase phases[]={CDAPI_PASSIVE_EXIT,CDAPI_PASSIVE_ENTER};
    for (auto phase : phases) {
        for (unsigned i=0;i<desc.ability_count;++i) {
            const auto& a=desc.abilities[i];
            if (a.kind==CDAPI_DEVIL_SKILL_PASSIVE && a.form==(phase==CDAPI_PASSIVE_EXIT ? mod.passiveForm : form))
                a.effect(&host.core,phase==CDAPI_PASSIVE_EXIT ? mod.passiveId : id,phase);
        }
    }
    mod.passiveId=id; mod.passiveForm=form;
}
uint32_t call(const char* id, uint32_t requested, const char* op, const void* input, uint32_t size,
              void* output, uint32_t cap, uint32_t* written) {
    if (!context() || !ready) return CDAPI_NOT_READY;
    if (!validName(id) || !validName(op) || !written || (!input && size) || (!output && cap) ||
        size > maxCallBytes || cap > maxCallBytes) return failure("call",CDAPI_INVALID_ARGUMENT);
    *written = 0;
    auto target = find(id);
    if (!target || !target->api->invoke) return failure("call",CDAPI_NOT_FOUND,id);
    if (target->api->service_version != requested) return failure("call",CDAPI_VERSION_MISMATCH,id);
    if (target->inside) return failure("call",CDAPI_BUSY,id);
    auto sender = current;
    current = target;
    target->inside = true;
    uint32_t n = 0;
    auto status = target->api->invoke(target->descriptor ? &host.core : &legacyHost,sender->api->id,op,input,size,output,cap,&n);
    target->inside = false;
    if (status || n > cap) report(id,op,status ? status : uint32_t(CDAPI_CAPACITY_EXCEEDED),sender->api->id);
    current = sender;
    if (status || n > cap) return failure("call",CDAPI_PROVIDER_ERROR,id);
    *written = n;
    return CDAPI_OK;
}
// V1 modules receive their original table, including its original size.
const CdApiHostV1 legacyHost{sizeof(CdApiHostV1),1,version,call,resource,data,writeData,modLog};
const CdApiHostV2 host{{sizeof(CdApiHostV2),2,version,call,resource,data,writeData,modLog},
                      NativeInventory,NativeChangeItem,NativeEquip,NativeUnlock,NativeEvolutionRule,
                      NativeSpawn,NativeEnemyHP,NativeRemove,NativeMapRooms,NativeProgress,NativeRegisterType,cast,
                      NativeReadHit,NativeDamagePercent};

void load(const char* id, const Path& folder) {
    Path path = folder;
    if (!path.leaf(id) || !path.add(L"\\module.dll")) { report(id,"load",CDAPI_CAPACITY_EXCEEDED); return; }
    if (count == maxMods) { report(id,"load",CDAPI_CAPACITY_EXCEEDED); return; }
    auto handle = LoadLibraryExW(path.value,nullptr,0x900); // DLL directory and System32
    if (!handle) { report(id,"load",CDAPI_IO_ERROR,"module.dll",GetLastError()); return; }
    auto describe2 = reinterpret_cast<CdApiDescribeFnV2>(GetProcAddress(handle,"CdApiDescribeV2"));
    auto extended = describe2 ? describe2() : nullptr;
    auto describe = reinterpret_cast<CdApiDescribeFnV1>(GetProcAddress(handle,"CdApiDescribeV1"));
    const auto api = describe2 ? (extended ? &extended->callbacks : nullptr) : (describe ? describe() : nullptr);
    if (!api || api->size < (describe2 ? sizeof(*extended) : sizeof(*api)) || api->abi != (describe2 ? 2u : 1u)) {
        report(id,"describe",CDAPI_VERSION_MISMATCH);
        FreeLibrary(handle);
        return;
    }
    if (!validName(api->id) || !equal(api->id,id) || (api->invoke && !api->service_version)) {
        report(id,"describe",CDAPI_INVALID_ARGUMENT);
        FreeLibrary(handle);
        return;
    }
    if (extended) {
        bool valid = extended->package_version && extended->dependency_count <= maxMods &&
                     (!extended->dependency_count || extended->dependencies);
        for (unsigned i=0; valid && i<extended->dependency_count; ++i) {
            const auto& dep = extended->dependencies[i];
            valid = validName(dep.id) && (!dep.max_version || dep.max_version >= dep.min_version);
            for (unsigned j=0; valid && j<i; ++j) valid = !equal(dep.id,extended->dependencies[j].id);
        }
        valid = valid && extended->ability_count<=64 && (!extended->ability_count || extended->abilities);
        for (unsigned i=0;valid && i<extended->ability_count;++i) {
            const auto& a=extended->abilities[i];
            valid=validName(a.name) && a.form && a.form<=92 && a.effect && a.heart_cost<=999 &&
                (a.kind==CDAPI_DEVIL_SKILL_COMMAND || (a.kind==CDAPI_DEVIL_SKILL_PASSIVE && !a.heart_cost));
            for (unsigned j=0;valid && j<i;++j) valid=!equal(a.name,extended->abilities[j].name);
        }
        if (!valid) {
            report(id,"dependencies",CDAPI_INVALID_ARGUMENT); FreeLibrary(handle); return;
        }
    }
    const CdApiDevilModuleV2* devils=nullptr;
    if (extended && api->size>=sizeof(CdApiDevilModuleV2)) {
        devils=reinterpret_cast<const CdApiDevilModuleV2*>(extended);
        unsigned n=0;
        const char* key=devils->form_key;
        while (key && id[n] && key[n]==id[n]) ++n;
        bool valid=key && !id[n] && key[n]==':' && validName(key+n+1) &&
            devils->form_id>=61 && devils->form_id<=92 && devils->template_form &&
            devils->template_form<=58 && devils->command_count<=12 && (!devils->command_count || devils->commands);
        auto printable=[](const char* s,unsigned limit) {
            if (!s || !*s) return false;
            while (*s) {
                if (!limit-- || *s<' ' || *s>'~') return false;
                ++s;
            }
            return true;
        };
        for (unsigned i=0;valid && i<devils->command_count;++i) {
            const auto& c=devils->commands[i];
            valid=c.command_id>=128 && c.command_id<160 && c.icon_skill>=1 && c.icon_skill<=110 &&
                c.ability_index<extended->ability_count && printable(c.label,63) && printable(c.description,191);
            if (valid) {
                const auto& ability=extended->abilities[c.ability_index];
                valid=ability.kind==CDAPI_DEVIL_SKILL_COMMAND && ability.form==devils->form_id;
            }
            for (unsigned j=0;valid && j<i;++j)
                valid=c.command_id!=devils->commands[j].command_id && c.ability_index!=devils->commands[j].ability_index;
        }
        if (!valid) { report(id,"devil descriptor",CDAPI_INVALID_ARGUMENT); FreeLibrary(handle); return; }
    }
    modules[count++] = {api,extended,Module::pending,false,0,0,false,devils};
}
bool start(Module& mod) {
    if (mod.state == Module::active) return true;
    if (mod.state == Module::failed) return false;
    mod.state = Module::visiting;
    for (unsigned i=0; mod.descriptor && i<mod.descriptor->dependency_count; ++i) {
        const auto& dep = mod.descriptor->dependencies[i];
        Module* provider = nullptr;
        for (unsigned j=0; j<count; ++j)
            if (equal(modules[j].api->id,dep.id)) { provider = &modules[j]; break; }
        const unsigned v = provider && provider->descriptor ? provider->descriptor->package_version : 0;
        uint32_t error = CDAPI_OK;
        if (!provider) error = CDAPI_NOT_FOUND;
        else if (v < dep.min_version || (dep.max_version && (!v || v > dep.max_version))) error = CDAPI_VERSION_MISMATCH;
        else if (provider->state == Module::visiting) error = CDAPI_CONFLICT;
        else if (!start(*provider)) error = CDAPI_PROVIDER_ERROR;
        if (error) {
            report(mod.api->id,"dependency",error,dep.id);
            mod.state = Module::failed;
            return false;
        }
    }
    if (mod.devils) for (unsigned i=0;i<mod.devils->command_count;++i) {
        if (menus[mod.devils->commands[i].command_id-128].owner) {
            report(mod.api->id,"command id",CDAPI_CONFLICT);
            mod.state=Module::failed;
            return false;
        }
    }
    current = &mod;
    auto status = mod.api->ready ? mod.api->ready(mod.descriptor ? &host.core : &legacyHost) : 0;
    current = nullptr;
    if (!status && mod.devils) {
        status=DeclareDevilForm(*mod.devils);
        if (!status) for (unsigned i=0;i<mod.devils->command_count;++i) {
            const auto& c=mod.devils->commands[i];
            auto& binding=menus[c.command_id-128];
            binding.owner=&mod;
            __atomic_store_n(&binding.command,&c,__ATOMIC_RELEASE);
        }
    }
    mod.state = status ? Module::failed : Module::active;
    report(mod.api->id,"ready",status,"",0,status ? "ERROR" : "INFO");
    return !status;
}
void discover() {
    auto length = GetModuleFileNameW(nullptr,root.value,pathCapacity);
    if (!length || length >= pathCapacity) return;
    while (length && root.value[length-1] != L'\\') --length;
    if (!length) return;
    root.end = length-1;
    root.value[root.end] = 0;
    Path logs = root;
    if (logs.add(L"\\logs") && directory(logs,true) && logs.add(L"\\cdapi-extensions.log")) logPath = logs;
    Path folder = root;
    if (!folder.add(packages)) { report("cdapi","discover",CDAPI_CAPACITY_EXCEEDED); return; }
    Path pattern = folder;
    if (!pattern.add(L"\\*")) { report("cdapi","discover",CDAPI_CAPACITY_EXCEEDED); return; }
    CdApiFindData item;
    auto search = FindFirstFileW(pattern.value,&item);
    if (search == invalid) {
        auto os = GetLastError();
        if (os != 2 && os != 3) report("cdapi","discover",CDAPI_IO_ERROR,"",os);
        return;
    }
    do {
        if ((item.attributes & (16u | 0x400u)) != 16u || item.name[0] == '.') continue;
        char id[64]{};
        unsigned i = 0;
        while (i < 63 && item.name[i] && item.name[i] <= 127) { id[i] = char(item.name[i]); ++i; }
        if (item.name[i] || !validName(id)) { report("cdapi","discover",CDAPI_INVALID_ARGUMENT,"invalid module directory"); continue; }
        load(id,folder);
    } while (FindNextFileW(search,&item));
    auto os = GetLastError();
    FindClose(search);
    if (os != 18) report("cdapi","discover",CDAPI_IO_ERROR,"",os);
    for (unsigned i=0; i<count; ++i) start(modules[i]);
    ready = true;
}
} // namespace
bool CdApiGameplayContext() { return context() && ready; }
const char* CdApiGameplayOwner() { return current->api->id; }

void CdApiEnsureExtensions() {
    auto tid = GetCurrentThreadId();
    unsigned expected = 0;
    if (__atomic_compare_exchange_n(&gameThread,&expected,tid,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) discover();
}

const CdApiMenuCommandV2* CdApiMenuEntry(unsigned id) {
    return id>=128 && id<160 ? menus[id-128].command : nullptr;
}
unsigned CdApiMenuCost(unsigned id) {
    const auto& m=menus[id-128];
    return m.owner ? m.owner->descriptor->abilities[m.command->ability_index].heart_cost : 0;
}
uint32_t CdApiReadMenuSkill(uint32_t id,CdApiDevilSkillV1* out) {
    const auto& binding=menus[id-128];
    if (!__atomic_load_n(&binding.command,__ATOMIC_ACQUIRE)) return CDAPI_NOT_FOUND;
    *out={id,CDAPI_DEVIL_SKILL_COMMAND,int32_t(CdApiMenuCost(id))};
    return CDAPI_OK;
}
unsigned CdApiUseMenu(X86Context& ctx,uint8_t* base,unsigned id,bool execute) {
    const auto& m=menus[id-128];
    if (!ready || current || !m.owner || GetCurrentThreadId()!=gameThread) return 0;
    current=m.owner;
    current->inside=true;
    CdApiBindGameplay(&ctx,base,true);
    const auto& a=current->descriptor->abilities[m.command->ability_index];
    auto ok=NativeMenuAvailable(a.form,a.heart_cost) && (!execute || cast(a.name)==CDAPI_OK);
    CdApiBindGameplay(nullptr,nullptr,false);
    current->inside=false;
    current=nullptr;
    return ok;
}
void CdApiExtensionsFrame(const CdApiSnapshotV1& snapshot,X86Context& ctx,uint8_t* base) {
    CdApiEnsureExtensions();
    if (__atomic_load_n(&gameThread,__ATOMIC_ACQUIRE) != GetCurrentThreadId() || !ready || current) return;
    static int32_t lastMap = -1, lastRoom = -1;
    const bool playing = (snapshot.flags & CDAPI_PLAYER_ACTIVE) &&
        !(snapshot.flags & (CDAPI_LOADING | CDAPI_MENU_OPEN | CDAPI_CUTSCENE));
    if (!(snapshot.flags & (CDAPI_PLAYER_ACTIVE | CDAPI_LOADING | CDAPI_MENU_OPEN | CDAPI_CUTSCENE))) {
        lastMap = lastRoom = -1;
    }
    CdApiRoomV2 room{snapshot.map_id,snapshot.room_id,lastMap,lastRoom};
    const bool entered = playing && (lastMap != room.map || lastRoom != room.room);
    if (entered) { lastMap = room.map; lastRoom = room.room; }
    CdApiBindGameplay(&ctx,base,playing);
    static uint32_t previousUnlocks;
    static bool hasUnlocks;
    if (lastMap==-1) hasUnlocks=false;
    uint32_t unlocks=0;
    bool readUnlocks=false;
    for (unsigned i = 0; i < count; ++i) {
        auto& mod = modules[i];
        if (mod.state != Module::active) continue;
        current = &mod;
        mod.inside = true;
        if (playing && mod.devils) TeachMenuCommands(base,*mod.devils);
        if (mod.descriptor && mod.descriptor->ability_count) {
            uint32_t id=0,form=0;
            if ((playing && NativeCompanion(&id,&form,0)==CDAPI_OK) || lastMap==-1) updatePassives(mod,id,form);
        }
        if (playing && mod.descriptor && mod.descriptor->progress_changed) {
            if (!readUnlocks) readUnlocks=NativeProgress(&unlocks)==CDAPI_OK;
            if (readUnlocks && hasUnlocks && unlocks!=previousUnlocks)
                mod.descriptor->progress_changed(&host.core,previousUnlocks,unlocks);
        }
        if (entered && mod.descriptor && mod.descriptor->room_entered)
            mod.descriptor->room_entered(&host.core,&room);
        if (mod.api->frame) mod.api->frame(mod.descriptor ? &host.core : &legacyHost,&snapshot);
        mod.inside = false;
        current = nullptr;
    }
    if (readUnlocks) { previousUnlocks=unlocks; hasUnlocks=true; }
    CdApiBindGameplay(nullptr,nullptr,false);
}
