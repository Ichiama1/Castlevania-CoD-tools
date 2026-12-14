#include "../cdapi/cdapi_adapter_1141.h"

namespace {
void FillCdmfCatalog(CdApiSnapshotV1& snapshot) {
    static_assert(kMaxWeapons <= CDAPI_CATALOG_CAPACITY_V1);
    for (unsigned i = 0; i < weaponCount; ++i) {
        auto& weapon = catalog[i];
        if (!weapon.row) continue;
        const auto& id = weapon.weapon.contentId;
        if (id[0] && !weapon.identityPublished) {
            const auto result = CdApiRegisterContentIdV1(
                CDAPI_CONTENT_WEAPON, id, cdapi_detail::IdLength(id), weapon.weapon.item);
            if (result != CDAPI_BUSY) {
                weapon.identityPublished = true;
                if (result != CDAPI_OK)
                    OutputDebugStringA("CDMF: failed to publish stable content ID\n");
            }
        }
        auto& published = snapshot.custom_weapons[snapshot.catalog_count++];
        published.item_id = weapon.weapon.item;
        published.flags = weapon.loaded ? CDAPI_WEAPON_RESOURCES_READY : 0;
        for (unsigned j = 0; j+1 < sizeof(published.name) && weapon.weapon.name[j]; ++j)
            published.name[j] = weapon.weapon.name[j];
    }
}
}
