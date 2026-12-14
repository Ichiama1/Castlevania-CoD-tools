#ifndef CDAPI_GAMEPLAY_H
#define CDAPI_GAMEPLAY_H
#include "cdapi_extensions.h"
#ifdef __cplusplus
extern "C" {
#endif
#define CDAPI_MODULE_ABI_V2 2u
typedef struct CdApiDependencyV2 {
    const char* id;
    uint32_t min_version, max_version; /* inclusive; zero maximum is unbounded */
} CdApiDependencyV2;
typedef struct CdApiRoomV2 {
    int32_t map, room, previous_map, previous_room;
} CdApiRoomV2;
enum CdApiAbilityPhase { CDAPI_CAST=1, CDAPI_PASSIVE_ENTER=2, CDAPI_PASSIVE_EXIT=3 };
typedef struct CdApiHitV2 {
    uint32_t sequence, enemy_type, instance;
    int32_t map,room;
    float hp_before,hp_after;
} CdApiHitV2;
typedef struct CdApiAbilityV2 {
    const char* name; /* local to the module */
    uint32_t form, kind, heart_cost;
    void (*effect)(const CdApiHostV1*,uint32_t devil_id,uint32_t phase);
} CdApiAbilityV2;
typedef struct CdApiExtensionV2 {
    CdApiExtensionV1 callbacks; /* size = sizeof(CdApiExtensionV2), abi = 2 */
    uint32_t package_version, dependency_count;
    const CdApiDependencyV2* dependencies;
    void (*room_entered)(const CdApiHostV1*, const CdApiRoomV2*);
    void (*progress_changed)(const CdApiHostV1*, uint32_t previous_unlocks, uint32_t unlocks);
    uint32_t ability_count;
    const CdApiAbilityV2* abilities;
} CdApiExtensionV2;
/* Optional descriptor tail. Set callbacks.size to sizeof(CdApiDevilModuleV2).
   One persistent form per descriptor, up to twelve native command menu entries. */
typedef struct CdApiMenuCommandV2 {
    uint32_t ability_index, command_id, icon_skill;
    const char *label, *description; /* printable ASCII, 1..63 / 1..191 bytes */
} CdApiMenuCommandV2;
typedef struct CdApiDevilModuleV2 {
    CdApiExtensionV2 module;
    const char* form_key; /* fully qualified owner:name */
    uint32_t form_id, template_form, command_count;
    const CdApiMenuCommandV2* commands;
} CdApiDevilModuleV2;
typedef const CdApiExtensionV2* (*CdApiDescribeFnV2)(void);

enum CdApiGearSlot { CDAPI_WEAPON_SLOT, CDAPI_HEAD_SLOT, CDAPI_BODY_SLOT,
    CDAPI_ACCESSORY_1, CDAPI_ACCESSORY_2, CDAPI_ACCESSORY_3 };
typedef struct CdApiBagEntryV2 { uint32_t category, item, quantity; } CdApiBagEntryV2;
typedef struct CdApiInventoryV2 {
    uint32_t equipped[6], count;
    CdApiBagEntryV2 entries[321];
} CdApiInventoryV2;
typedef struct CdApiHostV2 {
    CdApiHostV1 core; /* passed to callbacks; cast back only in a V2 module */
    uint32_t (*inventory)(CdApiInventoryV2*, uint32_t size);
    uint32_t (*change_item)(uint32_t item, int32_t delta);
    uint32_t (*equip)(uint32_t slot, uint32_t item);
    uint32_t (*item_unlocked)(uint32_t item, uint32_t* value);
    uint32_t (*evolution_rule)(const CdApiDevilEvolutionRuleV1*);
    uint32_t (*spawn_enemy)(uint32_t type, float x, float y, float z,
                            uint32_t boss_arena, uint32_t* instance);
    uint32_t (*enemy_hp)(uint32_t instance, float* hp);
    uint32_t (*remove_enemy)(uint32_t instance);
    uint32_t (*map_rooms)(uint32_t map, uint8_t* rooms, uint32_t capacity, uint32_t* count);
    uint32_t (*progress)(uint32_t* unlocks);
    uint32_t (*register_type)(uint32_t kind,const char* key,uint32_t native_id,uint32_t template_id);
    uint32_t (*cast)(const char* ability_name);
    uint32_t (*read_hit)(uint32_t after,CdApiHitV2* hit,uint32_t size);
    uint32_t (*incoming_damage_percent)(uint32_t instance,uint32_t percent);
} CdApiHostV2;
enum CdApiUnlock { CDAPI_TREVOR=1u, CDAPI_CRAZY=2u, CDAPI_MOAI_BONUS=4u };
#ifdef __cplusplus
}
#endif
#endif
