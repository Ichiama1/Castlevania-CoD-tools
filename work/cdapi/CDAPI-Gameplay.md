# CDAPI 1.5.0 gameplay API

Use [cdapi_gameplay.h](cdapi_gameplay.h) to implement a V2 module. The examples in this guide come from the US Windows 1.14.1 test profile. Follow the [build guide](../../README.md#build-the-tools) for the 1.15.0 port.

## Module startup

Enable a CDAPI core in the manager's modded profile. CDAPI 1.4 added the V2 interface while retaining support for [V1 extensions](CDAPI-Extensoes.md) from 1.3.

Export `CdApiDescribeV2`, declare a positive integer package version, and list the required dependencies. Version bounds are inclusive. A maximum of zero means no upper bound. Set both bounds to zero to accept a legacy module that declares no version. The package version and service version are independent.

CDAPI discovers DLLs and validates descriptors before it calls `ready`. Dependencies must initialize successfully first. A missing, incompatible, circular, or failed dependency blocks the modules that require it. Unrelated modules can continue. The loader handles returned errors and Windows loader failures. Each DLL runs inside the game process.

After initialization, a V2 callback can cast the host pointer to `CdApiHostV2` to access services and gameplay operations. Check that Hector is active and the game is outside menus, cutscenes, and loading screens before calling gameplay functions.

## Inventory and equipment

| Host function | Behavior |
| --- | --- |
| `inventory` | Copies six equipment slots and occupied entries from the nine inventory bags. |
| `change_item` | Uses a native item ID and a signed quantity. Positive values add items and negative values remove them. The host checks available stock and item limits. |
| `equip` | Takes a menu slot index and an owned item ID. The old item returns to the bag. |
| `item_unlocked` | Reads the native flag attached to an item record. Returns `CDAPI_NOT_FOUND` when the record has no flag. |

Call `equip(slot, 0)` to clear a slot. An empty slot already satisfies the request. If the bag cannot hold the returned item, the operation reports insufficient capacity and leaves the equipment unchanged.

## Rooms and progress

- `room_entered` reports the first playable room and subsequent map or room changes. On the first call, both previous IDs are `-1`.
- `map_rooms` enumerates the region's rooms from the map screen table. Pass a null buffer and zero capacity to get the required count.
- `progress` reads the saved unlock flags for Trevor mode, Crazy mode, and the Moai bonus. The port can also enable a bonus through external settings.
- `progress_changed` reports the previous and current flags when a value changes during play.

## Registration and encounters

Use `register_type` during gameplay with a key prefixed by your module ID and a colon. A registered type inherits the template's resources and constructor. Registration lasts for the session. For forms that must survive a save and reload, use the persistent descriptor below.

| Type | New ID range | Template |
| --- | --- | --- |
| Enemy or boss | 256–287 | Skeleton record |
| Innocent Devil | 61–92 | Native form 1–58 with an available record |

`spawn_enemy` uses world coordinates, resources already loaded in the room, and the record's HP. It returns a session-specific instance ID. The owning module can query `enemy_hp`, set `incoming_damage_percent` from 0 to 1000, and request removal through `remove_enemy`. The game processes removal on its update. The native boss gauge supports one active arena. The public arena interface reports start, defeat, and exit.

Call `read_hit` with zero on the first read, then pass the last sequence number you received. The host retains 32 records. A gap means the reader missed older entries. Each record includes enemy type, map, room, and HP before and after the hit. The instance ID is zero for actors created outside the extension loader.

## Innocent Devil abilities and evolution

Declare abilities in the V2 descriptor's `abilities` table. Names are local to the module. Passive abilities receive entry and exit phases when the active companion or its form changes. A command ability runs through `cast` and requires the correct summoned form and enough hearts. CDAPI deducts the native cost before calling the effect. The module chooses the trigger.

`evolution_rule` adds a condition to a known native evolution route. The mask selects crystal families and the quantity sets the minimum combined count. The first additional rule registered for a source form takes precedence for the session. If its condition fails, the game still evaluates the original rules.

### Persistent forms and controller commands

1. Place the V2 descriptor first in `CdApiDevilModuleV2`. Export `CdApiDescribeV2`, return `&mod.module`, and set `callbacks.size` to `sizeof(mod)`.
2. Declare a fully qualified key, a form ID from 61 to 92, and a valid native template form from 1 to 58. Keep these identifiers stable across releases.
3. Each command needs an index into `abilities`, a unique ID from 128 to 159, a native skill for its icon, an ASCII display name, and an ASCII description.
4. Use `CdApiReadDevilSkillV1` to look up a command's type and cost by ID.

CDAPI registers the identity at startup and builds the record when requested, including during a cold load. The game writes the slot to `C2Save.dat`. Load the save with the same content modules enabled.

Each descriptor supports one form and up to 12 commands. CDAPI fills the first free slot and preserves learned skills when all slots are full. The game saves the skill list and selection. The **Innocent Devil → Ability** menu displays the icon, name, cost, and description. The form uses the template's name and portrait. A duplicate ID produces a log entry and prevents the second module from starting.

### Historical examples

The original `examples/devil_menu.cpp` let form 38 evolve into 62 with two crystals from the first family. Form 62 learned Alquimia (128), which used the Chain Punch icon. Holding LT and pressing left or right selected the command. LT + Y spent seven hearts and attempted to add a Potion through the inventory API.

The separate `test_gameplay.py` test used `examples/gameplay.cpp` in a disposable profile. It exercised native equipment, registered a form and a boss, changed a progress flag, and supplied two test crystals. These fixtures are outside this source package. To develop an extension, use the SDK headers and your own DLL with a compatible CDAPI core.
