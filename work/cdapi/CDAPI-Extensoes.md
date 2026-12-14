# CDAPI 1.3 extension guide

This guide covers the V1 extension interface in [cdapi_extensions.h](cdapi_extensions.h). The original walkthrough used the US Windows 1.14.1 port. For the current Windows 1.15.0 build, follow the [repository instructions](../../README.md#build-the-tools). See the [V2 guide](CDAPI-Gameplay.md) for dependencies and gameplay callbacks.

## Package a native extension

Build an x64 Windows DLL that exports `CdApiDescribeV1` with C linkage. Keep the descriptor and its strings alive until the process exits. The historical examples used freestanding headers from the port's compiler. If you adapt those files for a compiler with a standard library, remove their first two freestanding setup lines.

Place `mod.json` at the root of the ZIP. Include a mod name and the exact target version in `game_version`. The original example used `"game_version": "1.14.1"`. Use `"1.15.0"` for packages built for the current target.

```text
mod.json
assets/data/cdapi/<id>/module.dll
assets/data/cdapi/<id>/resources/<filename>
```

The directory name must match the module ID in the descriptor. IDs, operation names, and keys accept 1–63 lowercase ASCII letters, digits, dots, hyphens, or underscores. A dot cannot be the first or last character. Windows device names are reserved. Keep resources in one directory without nested folders. Absolute paths must fit within 259 characters.

Native extensions run inside the game process with its permissions. A memory fault in an extension can terminate the game.

## Initialize a module

The loader discovers up to 64 modules on the first published update. Initialize your resources in `ready`. Returning a nonzero result disables your module for the session.

Once initialization finishes, `frame` receives a snapshot that remains valid for the duration of the callback. V1 modules should make no assumptions about callback order. Call host functions on the game thread from a callback. Restart the game after adding or removing an extension.

## Call a service

A module can expose one service with multiple operations. The provider declares a positive integer version and implements `invoke`. Services are available starting with `frame`.

1. The client calls `service_version` to discover the provider's version.
2. The client calls `call` with the provider ID, exact version, operation name, and buffers.
3. The provider receives the caller's ID. Both modules must agree on the size, layout, and meaning of each buffer.
4. The client reads the response only after a successful call.

Calls are synchronous. Each buffer can hold up to 64 KiB. Return codes distinguish a missing service, a version mismatch, a circular call, and a provider refusal. The log identifies both parties and the rejected operation.

## Read resources and store data

| Function | Purpose |
| --- | --- |
| `read_resource` | Read a packaged resource as bytes. The extension interprets the format. Loading a DAR entity or texture into the engine requires a corresponding adapter. |
| `read_data` | Read private data from `hdd/cdapi/<id>/<key>`. All save slots in the manager profile share this storage. |
| `write_data` | Write a temporary file in the same directory, then replace the stored value when the write completes. |

For either read function, pass a null buffer and zero capacity to query the size. If the buffer is too small, the host reports the required size. Files can be empty or up to 16 MiB. File operations are synchronous. The manager preserves `hdd` when rebuilding a profile. The extension handles validation and migration of its stored data.

## Check the logs

Call `log` with INFO, WARN, or ERROR. CDAPI writes to the Windows debug channel and `logs/cdapi-extensions.log` in the profile. Each entry records the module, operation, and result. System failures may include a Win32 error code. The log also records discovery, initialization, and recoverable provider failures, including failures before an extension starts. See [cdapi.h](cdapi.h) and [cdapi_extensions.h](cdapi_extensions.h) for result codes.

## Historical provider and client test

The original 1.14.1 test used the external packages *CDAPI Extensões v1.3*, *Exemplo Provedor*, and *Exemplo Cliente*. With all three enabled, starting the modded profile and entering gameplay as Hector added seven to the client's counter on each run. The 1.3 core supplied `Castlevania.dll` and included the 1.2 interfaces. Earlier combined CDMF builds used different hashes. These example packages are outside this repository.
