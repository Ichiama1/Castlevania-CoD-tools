#ifndef CDAPI_H
#define CDAPI_H

#ifndef CDAPI_FREESTANDING
#include <stdint.h>
#endif

#ifdef __cplusplus
extern "C" {
#endif

#define CDAPI_ABI_V1 1u
#define CDAPI_BAG_CAPACITY_V1 87u
#define CDAPI_CATALOG_CAPACITY_V1 9u
#define CDAPI_CONTENT_ID_CAPACITY_V1 64u
#define CDAPI_DEVIL_CAPACITY_V1 59u
#define CDAPI_DEVIL_SKILL_CAPACITY_V1 12u

enum CdApiResult {
    CDAPI_OK = 0,
    CDAPI_NOT_READY = 1,
    CDAPI_BUSY = 2,
    CDAPI_INVALID_ARGUMENT = 3,
    CDAPI_NOT_FOUND = 4,
    CDAPI_CONFLICT = 5,
    CDAPI_CAPACITY_EXCEEDED = 6
};

enum CdApiStateFlag {
    CDAPI_PLAYER_ACTIVE = 1u << 0,
    CDAPI_MENU_OPEN = 1u << 1,
    CDAPI_LOADING = 1u << 2,
    CDAPI_CUTSCENE = 1u << 3,
    CDAPI_PLAYER_POSITION_VALID = 1u << 4
};

enum CdApiWeaponFlag { CDAPI_WEAPON_RESOURCES_READY = 1u };
enum CdApiLogLevel { CDAPI_LOG_INFO = 0, CDAPI_LOG_WARN = 1, CDAPI_LOG_ERROR = 2 };
enum CdApiContentKind { CDAPI_CONTENT_WEAPON = 1, CDAPI_CONTENT_ENEMY = 2, CDAPI_CONTENT_BOSS = 3, CDAPI_CONTENT_INNOCENT_DEVIL = 4 };
enum CdApiArenaEventKind {
    CDAPI_ARENA_STARTED = 1,
    CDAPI_ARENA_BOSS_DEFEATED = 2,
    CDAPI_ARENA_LEFT = 3
};
enum CdApiDevilEventKind {
    CDAPI_DEVIL_SUMMONED = 1, CDAPI_DEVIL_DISMISSED = 2,
    CDAPI_DEVIL_FORM_CHANGED = 3, CDAPI_DEVIL_SKILL_SELECTED = 4,
    CDAPI_DEVIL_CRYSTALS_CHANGED = 5, CDAPI_DEVIL_LEARNED_SLOT_CHANGED = 6
};

enum CdApiDevilSkillType {
    CDAPI_DEVIL_SKILL_COMMAND = 1, CDAPI_DEVIL_SKILL_PASSIVE = 2
};

typedef struct CdApiDevilSkillV1 {
    uint32_t id, type;
    int32_t heart_cost;
} CdApiDevilSkillV1;

typedef struct CdApiDevilEvolutionRuleV1 {
    uint32_t from_form_id, to_form_id;
    uint32_t crystal_mask, required_crystals;
} CdApiDevilEvolutionRuleV1;

typedef struct CdApiDevilV1 {
    uint32_t id, form_id, selected_skill_id;
    int32_t hearts;
    int32_t crystals[5];
    uint32_t learned_skill_ids[CDAPI_DEVIL_SKILL_CAPACITY_V1];
} CdApiDevilV1;

typedef struct CdApiDevilRosterV1 {
    uint32_t revision, active_id, count;
    CdApiDevilV1 devils[CDAPI_DEVIL_CAPACITY_V1];
} CdApiDevilRosterV1;

typedef struct CdApiDevilEventV1 {
    uint32_t sequence, kind, devil_id, value, previous, slot;
} CdApiDevilEventV1;

typedef struct CdApiArenaEventV1 {
    uint32_t sequence;
    uint32_t kind;
    int32_t map_id, room_id;
    uint32_t boss_id;
} CdApiArenaEventV1;

typedef struct CdApiContentIdV1 {
    char value[CDAPI_CONTENT_ID_CAPACITY_V1];
} CdApiContentIdV1;

typedef struct CdApiInventoryItemV1 {
    uint32_t item_id;
    uint32_t quantity;
} CdApiInventoryItemV1;

typedef struct CdApiWeaponV1 {
    uint32_t item_id;
    uint32_t flags;
    char name[32];
} CdApiWeaponV1;

typedef struct CdApiSnapshotV1 {
    uint32_t struct_size;
    uint32_t abi_version;
    uint32_t revision;
    uint32_t flags;
    int32_t map_id;
    int32_t room_id;
    uint32_t equipped_weapon_id;
    int32_t hp, max_hp, mp, max_mp, experience, gold;
    float x, y, z, yaw;
    uint32_t bag_count;
    uint32_t catalog_count;
    CdApiInventoryItemV1 weapon_bag[CDAPI_BAG_CAPACITY_V1];
    CdApiWeaponV1 custom_weapons[CDAPI_CATALOG_CAPACITY_V1];
} CdApiSnapshotV1;

/* Resolve these names in the already loaded game DLL with CDAPI enabled. */
uint32_t CdApiGetAbiVersion(void);
/* Fixed-size output. Copies caller-owned data only on CDAPI_OK. */
uint32_t CdApiReadSnapshotV1(CdApiSnapshotV1* output, uint32_t output_size);
/* Writes a bounded diagnostic to the Windows debug stream. */
uint32_t CdApiLogV1(uint32_t level, const char* message, uint32_t length);
/* A provider calls this after the corresponding native content has been registered. */
uint32_t CdApiRegisterContentIdV1(uint32_t kind, const char* id, uint32_t length, uint32_t native_id);
/* These functions write caller-owned output only on CDAPI_OK. */
uint32_t CdApiResolveContentIdV1(uint32_t kind, const char* id, uint32_t length, uint32_t* native_id);
uint32_t CdApiReadContentIdV1(uint32_t kind, uint32_t native_id, CdApiContentIdV1* output);
/* Pass 0 for the oldest retained event. Returns the first retained event after the cursor. */
uint32_t CdApiReadArenaEventV1(uint32_t after_sequence, CdApiArenaEventV1* output, uint32_t output_size);
/* Copies the last ready roster. Unused deck entries and ability slots are zero. */
uint32_t CdApiReadDevilRosterV1(CdApiDevilRosterV1* output, uint32_t output_size);
/* Returns the skill metadata from the native table. Values 3 to 5 in type are native categories. */
uint32_t CdApiReadDevilSkillV1(uint32_t skill_id, CdApiDevilSkillV1* output, uint32_t output_size);
/* Reads a crystal rule in native priority order. Mask bits match the crystals array. */
uint32_t CdApiReadDevilEvolutionRuleV1(uint32_t form_id, uint32_t index,
                                      CdApiDevilEvolutionRuleV1* output, uint32_t output_size);
/* Same cursor semantics as arena events. For crystals and learned abilities, slot is zero-based. */
uint32_t CdApiReadDevilEventV1(uint32_t after_sequence, CdApiDevilEventV1* output, uint32_t output_size);

#ifdef __cplusplus
}
#endif
#endif
