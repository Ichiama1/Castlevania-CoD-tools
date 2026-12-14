param([switch]$Core, [string]$PortRoot, [switch]$ForCdApi)
$ErrorActionPreference = 'Stop'
if (!$PortRoot) { $PortRoot = $env:COD_BUILD_115 }
if (!$PortRoot) { throw 'Defina COD_BUILD_115 ou passe -PortRoot.' }
$PortRoot = (Resolve-Path -LiteralPath $PortRoot).Path
$compiler = "$PortRoot/compiler"
$source = "$compiler/work/Castlevania"
if ((Get-FileHash "$source/default.xbe" -Algorithm SHA1).Hash -ne '423BC19B7CED263570DCE5E7CD5D81954DFBE13C') {
    throw 'O CDMF requer o XBE americano validado.'
}
$Core = $true
$out = "$PSScriptRoot/package-core"
$intermediate = if ($ForCdApi) { "$PSScriptRoot/obj-for-cdapi" } else { "$PSScriptRoot/obj-core" }
New-Item -ItemType Directory -Force $out,$intermediate | Out-Null
& "$compiler/lld-link.exe" /lib /machine:x64 "/def:$PSScriptRoot/kernel32.def" "/out:$intermediate/kernel32.lib"
if ($LASTEXITCODE) { exit $LASTEXITCODE }

function Insert([string]$Text, [string]$Marker, [string]$Replacement) {
    if (!$Text.Contains($Marker)) { throw "Ponto de integração ausente $Marker" }
    return $Text.Replace($Marker, $Replacement)
}
$include = '#include "x86_recomp_shared.h"'
$forward = @'
uint32_t CdmfItemIndex(uint32_t);
uint32_t CdmfIcon(uint32_t);
uint32_t CdmfText(uint32_t);
void RegisterCdmfWeapon(X86Context&, uint8_t*);
'@
$files = [ordered]@{}
$data = [IO.File]::ReadAllText("$source/x86_recomp.105.cpp")
$data = Insert $data $include "$include`n#include `"catalog.h`""
$entry = 'X86_FUNC(__imp__sub_003623B0) {'
$frameHooks = "$entry`n    LoadCdmfWeapon(ctx, base);"
$extraIncludes = @()
if ($Core) {
    $data = Insert $data '#include "catalog.h"' "#include `"catalog.h`"`n#include `"cdapi_catalog_adapter.h`""
    $frameHooks += "`n    PublishCdApiFrame(base, FillCdmfCatalog);"
}
$files['x86_recomp.105'] = Insert $data $entry $frameHooks

$data = [IO.File]::ReadAllText("$source/x86_recomp.91.cpp")
$data = Insert $data $include "$include`n$forward"
$ready = '// 002F7668 jmp 0x002FB7D0'
$data = Insert $data $ready "RegisterCdmfWeapon(ctx, base);`n`t$ready"
$lookups = [ordered]@{'002F7370'='1'; '002F73B0'='row'; '002F7420'='1'}
foreach ($key in $lookups.Keys) {
    $entry = "X86_FUNC(__imp__sub_$key) {"
    $data = Insert $data $entry "$entry`n    if (const auto row = CdmfItemIndex(X86_MEM32(ctx.esp + 4))) { ctx.eax = $($lookups[$key]); ctx.esp += 4; return; }"
}
$iconUses = @(
    @{ Next = '002F861B'; Actor = 'ctx.edi'; Destination = 'ctx.edx' }
    @{ Next = '002F8666'; Actor = 'ctx.edi'; Destination = 'ctx.edx' }
    @{ Next = '002F8E07'; Actor = 'X86_MEM16(ctx.esi + 0x100)'; Destination = 'ctx.edi' }
    @{ Next = '002F8FBA'; Actor = 'ctx.edi'; Destination = 'ctx.eax' }
    @{ Next = '002F9349'; Actor = 'ctx.ebp'; Destination = 'ctx.ebx' }
)
foreach ($use in $iconUses) {
    $line = "// $($use.Next) "
    $data = Insert $data $line "if (const auto icon = CdmfIcon($($use.Actor))) $($use.Destination) = icon;`n`t$line"
}
$files['x86_recomp.91'] = $data
$data = [IO.File]::ReadAllText("$source/x86_recomp.106.cpp")
$data = Insert $data $include "$include`n$forward"
$entry = @'
X86_FUNC(__imp__sub_003681B0) {
    if (const auto text = CdmfText(X86_MEM32(ctx.esp + 4))) {
        ctx.eax = text;
        ctx.esp += 4;
        return;
    }
'@
$files['x86_recomp.106'] = Insert $data 'X86_FUNC(__imp__sub_003681B0) {' $entry

$data = [IO.File]::ReadAllText("$source/x86_recomp.99.cpp")
$data = Insert $data $include "$include`nvoid UpdateCdmfAction(X86Context&, uint8_t*);`nvoid SweepCdmfBlade(X86Context&, uint8_t*);"
$position = '// 00330D8A mov edx, [esi+0x24]'
$data = Insert $data $position "UpdateCdmfAction(ctx, base);`n`t$position"
$sphere = 'X86_PUSH32(0x33216Au); sub_0035CDE0(ctx, base);'
$files['x86_recomp.99'] = Insert $data $sphere "SweepCdmfBlade(ctx, base);`n`t$sphere"

$data = [IO.File]::ReadAllText("$source/x86_recomp.81.cpp")
$data = Insert $data $include "$include`nextern unsigned g_cdmfGroundPower;"
foreach ($burst in @(
    @{ Marker = '// 002A13ED test eax, eax'; Count = 'g_cdmfGroundPower + 1' },
    @{ Marker = '// 002A15BD test eax, eax'; Count = 'g_cdmfGroundPower' }
)) {
    $data = Insert $data $burst.Marker "if (g_cdmfGroundPower) ctx.eax = $($burst.Count);`n`t$($burst.Marker)"
}
$dust = 'X86_FUNC(__imp__sub_002A1130) {'
$data = Insert $data $dust @'
X86_FUNC(__imp__sub_002A1130) {
    if (g_cdmfGroundPower) {
        const float scale = .19f + .08f * g_cdmfGroundPower;
        X86_MEMF32(ctx.esp+12) *= scale;
        X86_MEMF32(ctx.esp+16) *= scale;
        X86_MEMF32(ctx.esp+32) *= .65f;
        X86_MEMF32(ctx.esp+36) *= .48f;
    }
'@
$files['x86_recomp.81'] = $data

foreach ($name in $files.Keys) {
    [IO.File]::WriteAllText("$intermediate/$name.cpp", $files[$name])
    if ($ForCdApi -and $name -in @('x86_recomp.99','x86_recomp.105','x86_recomp.106')) { continue }
    & "$compiler/clang.exe" -target x86_64-pc-windows-msvc '-fms-compatibility-version=19.40' '-std=c++20' -O2 '-march=x86-64-v2' -fno-strict-aliasing -DNDEBUG -DX86_GAME_CODE -nostdinc -nostdinc++ -w -isystem "$compiler/include/freestanding" -I "$compiler/include" -I $source -I $PSScriptRoot @extraIncludes -c "$intermediate/$name.cpp" -o "$intermediate/$name.obj"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
if ($ForCdApi) { exit 0 }
$objects = Get-ChildItem "$source/*.obj" | ForEach-Object {
    if ($files.Contains($_.BaseName)) { "$intermediate/$($_.Name)" } else { $_.FullName }
}
& "$compiler/lld-link.exe" /dll /noentry /nodefaultlib /machine:x64 /opt:noicf /timestamp:0 "/def:$source/exports.def" "/implib:$intermediate/cdmf.lib" "/out:$out/Castlevania.dll" "$compiler/Castlevania.lib" "$intermediate/kernel32.lib" @objects
exit $LASTEXITCODE
