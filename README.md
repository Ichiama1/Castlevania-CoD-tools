# Castlevania: Curse of Darkness — PC Modding Tools

Manage mod profiles, preview animations, and build native extensions for the [CastlevaniaCOD-PC 1.15.0 port](https://github.com/jmafort/CastlevaniaCOD-PC/releases/tag/v1.15.0). These tools target **Windows x64 and the US Xbox release** of *Castlevania: Curse of Darkness*.

This repository contains source code and build scripts. You need your own game disc or extracted game files and a working build of the port. The repository excludes game files, the port's compiler, compiled DLLs, and content mods.

[Build the tools](#build-the-tools) · [Open the gallery](#open-the-gallery) · [Develop an extension](#develop-an-extension) · [Credits](#credits)

## Choose a tool

| Tool | What you can do |
| --- | --- |
| [Mod Manager](work/mod-manager/) | Import packages, check for conflicts, and keep clean and modded profiles separate. |
| [Animation Gallery](outputs/Gallery/) | Browse and preview clips, edit motion, and export a project as a mod package. |
| [Squeletion Got New Bones](outputs/Gallery/squeletion.py) | Map bones from a humanoid rig to Hector and import motion through the [Blender bridge](outputs/Squeletion/ponte.py). |
| [CDAPI 1.5.0](work/cdapi/) | Read game state, expose services to other extensions, and respond to gameplay events. |
| [CDMF](work/cdmf/) | Register content in the catalog and define [commands and animation events](outputs/CDMF/). |

## Build the tools

### Prerequisites

- Windows x64, PowerShell 7, and the .NET Framework 4.x C# compiler under `Framework64`.
- Python with Tk and the Windows `py` launcher. The local build used Python 3.15. The commands below install NumPy, SciPy, and Pillow in a virtual environment.
- A clean 1.15.0 installation with extracted game data in `assets`. Complete the port's first build before running the scripts here.
- An NTFS volume with room for a local copy of the game data. Keep the base and profiles on the same volume.
- Blender for New Bones imports. The rest of the tools can run without Blender.

### Set the paths and compile

Open PowerShell 7 in the repository root. Replace the example path with the directory containing `Castlevania.exe`. Keep this PowerShell window open for the first run.

```powershell
py -m venv .venv
$env:COD_PYTHON = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $env:COD_PYTHON -m pip install -r .\requirements.txt
$env:COD_BUILD_115 = 'E:\Games\CastlevaniaCOD-PC'
$env:COD_PORT_115 = $env:COD_BUILD_115
.\build.ps1
```

`COD_PORT_115` selects the installation to launch. `COD_BUILD_115` can point to a separate clean build. That directory must contain `Castlevania.exe`, `Castlevania.dll`, `version.txt`, `assets`, and `compiler`. Check that `compiler` contains `clang.exe`, `lld-link.exe`, `Castlevania.lib`, and the generated `.cpp` and `.obj` files under `work/Castlevania`.

To build only the Mod Manager, run `.\work\mod-manager\build.ps1` instead of the top-level build script.

## Open the gallery

Prepare a clean profile, then start the manager from the same PowerShell session.

```powershell
& $env:COD_PYTHON .\work\mod-manager\manager.py prepare clean
& '.\outputs\Gerenciador de Mods Castlevania.exe'
```

The first command copies the base data without starting the game. The manager starts with an empty library. If prompted, select `Castlevania.exe` from your 1.15.0 installation.

1. Open **Animation Gallery** from the manager or run `outputs\Castlevania Animation Gallery.cmd`. Wait for the first scan to finish.
2. Select a clip. Use **Pausar** (Pause) and **Reproduzir** (Play) to inspect it.
3. To import a humanoid animation, choose **Criar / importar** (Create / import) → **New Bones**. Choose an FBX, BVH, GLB, or glTF file and review the bone mapping. If Blender is missing, set `SGNB_BLENDER` to the full path of `blender.exe` before opening the gallery.
4. Use **Salvar projeto** (Save project) to keep an editable copy in `outputs/Projetos`. The manager stores settings and profiles in `work/mod-manager/state`.

The interface uses Portuguese labels. To open New Bones directly, run `outputs\Castlevania Squeletion Got New Bones.cmd` after preparing the profile.

## Develop an extension

Start with the [gameplay API](work/cdapi/CDAPI-Gameplay.md) for V2 modules or the [extension guide](work/cdapi/CDAPI-Extensoes.md) for the V1 lifecycle, packaging, and services. The [snapshot reference](work/cdapi/CDAPI-v1.txt) and [Innocent Devil notes](work/cdapi/CDAPI-Innocent-Devils.txt) cover the read interfaces.

The guides include historical tests against port 1.14.1 and refer to example packages outside this repository. Use the build instructions above for the 1.15.0 target. The build writes the standalone CDAPI core to `work/cdapi/package-extensions-1.15.0`, the combined CDAPI and CDMF core to `work/cdapi/package-extensions-cdmf-1.15.0`, and local integration packages under `outputs/CDMF`.

## Verification and limitations

The build runs [verificar.py](verificar.py) to check binary hashes, validate three gallery packages, and test a basic hip and head mapping. To repeat those checks without launching the game, run `& $env:COD_PYTHON .\verificar.py`. If a hash differs, check the port version, compiler, and build inputs.

A local scan indexed 6,845 clips from the US game data without reporting parsing errors. The source-package checks did not cover a full playthrough, the graphical interfaces, or an end-to-end Blender import.

The optional Phase 2 IK editor requires the external Áurea and Vigília packages. Import both into the manager and run `& $env:COD_PYTHON .\outputs\CDMF\Fase2\converter.py` to generate the variants. Animation Gallery and New Bones work independently of this editor. This edition omits ICHIAMA-specific motion and sample mods.

## Credits

- [jmafort and contributors](https://github.com/jmafort/CastlevaniaCOD-PC) maintain the fork used to develop and test these tools.
- [Pazzi7054](https://github.com/Pazzi7054/CastlevaniaCOD-PC) created the original PC port that the fork builds on.
- [TGP482](https://github.com/TGP482/XboxXBERecomp) created Xbox XBE Recomp, the port's static recompiler and runtime.
- Konami developed the original *Castlevania: Curse of Darkness*.

This independent fan project has no affiliation with Konami or the projects listed above. Follow the port's [distribution guidelines](https://github.com/jmafort/CastlevaniaCOD-PC#legal). Keep game data, generated game code, `Castlevania.dll`, and packages containing that DLL on your own computer.

Before committing a new file, review its contents and add its path to [`.gitignore`](.gitignore). This file uses an explicit list of allowed paths to keep profiles, personal projects, and build artifacts out of the repository.
