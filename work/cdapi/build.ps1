param([switch]$Extensions, [string]$PortRoot, [switch]$WithCdmf)
$ErrorActionPreference = 'Stop'
if ($WithCdmf -and !$Extensions) { throw '-WithCdmf requer -Extensions.' }
if (!$PortRoot) { $PortRoot = $env:COD_BUILD_115 }
if (!$PortRoot) { throw 'Defina COD_BUILD_115 ou passe -PortRoot.' }
$PortRoot = (Resolve-Path -LiteralPath $PortRoot).Path
$port = $PortRoot
$compiler = "$port/compiler"
$source = "$compiler/work/Castlevania"
if ((Get-FileHash "$port/Castlevania.exe" -Algorithm SHA256).Hash -notin @('A92598ED041F938300C7545FC36B90CE76233BD68037A09F5D1C38F4F0B9E4CB', 'EA5F90DD7ABBC16FB675E4EECCBD1F37AFE8467CCCA30D24AD86A9A907A5B8C2') -or
    (Get-FileHash "$source/default.xbe" -Algorithm SHA1).Hash -ne '423BC19B7CED263570DCE5E7CD5D81954DFBE13C') {
    throw 'A CDAPI requer uma build Windows americana validada (1.14.1 ou 1.15.0).'
}
$suffix = if ($WithCdmf) { '-extensions-cdmf' } elseif ($Extensions) { '-extensions' } else { '' }
$tag = if ($PortRoot) { '-' + ([IO.File]::ReadAllText("$port/version.txt").Trim()) } else { '' }
$obj = "$PSScriptRoot/obj$suffix$tag"
$package = "$PSScriptRoot/package$suffix$tag"
New-Item -ItemType Directory -Force $obj,$package | Out-Null
$cdmf = "$PSScriptRoot/../cdmf"
$replacements = @{}
$extraIncludes = @()
if ($WithCdmf) {
    & "$cdmf/build.ps1" -Core -ForCdApi -PortRoot $port
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    foreach ($part in @('81','91')) {
        $key = "x86_recomp.$part"
        $replacements[$key] = "$cdmf/obj-for-cdapi/$key.obj"
    }
    $extraIncludes = @('-I', $cdmf)
}
function ReadPartition([string]$name) {
    $folder = if ($WithCdmf -and $name -in @('x86_recomp.99','x86_recomp.105','x86_recomp.106')) {
        "$cdmf/obj-for-cdapi"
    } else { $source }
    return [IO.File]::ReadAllText("$folder/$name.cpp")
}
$name = 'x86_recomp.105'
$code = ReadPartition $name
$include = '#include "x86_recomp_shared.h"'
$entry = 'X86_FUNC(__imp__sub_003623B0) {'
if (!$code.Contains($include) -or !$code.Contains($entry)) { throw 'Ponto da CDAPI ausente na build.' }
if ($WithCdmf) {
    $code = "#define CDAPI_EXTENSIONS`n" + $code.Replace('PublishCdApiFrame(base, FillCdmfCatalog);','PublishCdApiFrame(base, FillCdmfCatalog, &ctx);')
} else {
    $code = $code.Replace($include, "$include`n#include `"cdapi_adapter_1141.h`"")
    $code = $code.Replace($entry, "$entry`n    PublishCdApiFrame(base);")
    if ($Extensions) { $code = "#define CDAPI_EXTENSIONS`n" + $code.Replace('PublishCdApiFrame(base);','PublishCdApiFrame(base,nullptr,&ctx);') }
}
[IO.File]::WriteAllText("$obj/$name.cpp", $code)
& "$compiler/clang.exe" -target x86_64-pc-windows-msvc '-fms-compatibility-version=19.40' '-std=c++20' -O2 '-march=x86-64-v2' -fno-strict-aliasing -DNDEBUG -DX86_GAME_CODE -nostdinc -nostdinc++ -w -isystem "$compiler/include/freestanding" -I "$compiler/include" -I $source -I $PSScriptRoot @extraIncludes -c "$obj/$name.cpp" -o "$obj/$name.obj"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$replacements[$name] = "$obj/$name.obj"
function CompileEdited([string]$file, [string]$body) {
    [IO.File]::WriteAllText("$obj/$file.cpp", $body)
    & "$compiler/clang.exe" -target x86_64-pc-windows-msvc '-fms-compatibility-version=19.40' '-std=c++20' -O2 '-march=x86-64-v2' -fno-strict-aliasing -DNDEBUG -DX86_GAME_CODE -nostdinc -nostdinc++ -w -isystem "$compiler/include/freestanding" -I "$compiler/include" -I $source -I $PSScriptRoot @extraIncludes -c "$obj/$file.cpp" -o "$obj/$file.obj"
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
    $replacements[$file] = "$obj/$file.obj"
}
if ($Extensions) {
    $file = 'x86_recomp.99'
    $body = ReadPartition $file
    $entryEvolution = 'X86_FUNC(__imp__sub_00336AE0) {'
    if (!$body.Contains($entryEvolution)) { throw 'Rotina de evolução ausente.' }
    $body = $body.Replace($include,"$include`nuint32_t CdApiEvolutionChoice(uint8_t*,uint32_t);")
    $body = $body.Replace($entryEvolution,"$entryEvolution`n    if (auto form=CdApiEvolutionChoice(base,X86_MEM32(ctx.esp+4))) { ctx.eax=form; ctx.esp+=4; return; }")
    $body = $body.Replace($include,"$include`nuint32_t CdApiBaseForm(uint32_t);")
    # All three form-indexed reads from resource 0x929 use the stock template's tables.
    foreach ($address in @('00335D80','00335E50','00335ED0')) {
        $signature = "X86_FUNC(__imp__sub_$address) {"
        if (!$body.Contains($signature)) { throw "Consulta de forma ausente: $address" }
        $body = $body.Replace($signature,"$signature`n    auto slot=ctx.esp+4, id=X86_MEM32(slot); if (auto source=CdApiBaseForm(id)) { X86_MEM32(slot)=source; __imp__sub_$address(ctx,base); X86_MEM32(slot)=id; return; }")
    }
    $skill = 'X86_FUNC(__imp__sub_00335F00) {'
    if (!$body.Contains($skill)) { throw 'Tabela de habilidades ausente.' }
    $body = $body.Replace($include,"$include`nuint32_t CdApiSkillField(uint32_t,uint32_t);")
    $body = $body.Replace($skill,"$skill`n    auto id=X86_MEM32(ctx.esp+4); if (id>=128 && id<160) { ctx.eax=CdApiSkillField(id,X86_MEM32(ctx.esp+8)); ctx.esp+=4; return; }")
    CompileEdited $file $body
    $lookups = @{
        'x86_recomp.11' = @('0005FEC0','if (auto row=CdApiLookupRow(ctx,base,X86_MEM32(ctx.esp+4),X86_MEM32(ctx.esp+8))) { ctx.eax=row; ctx.esp+=4; return; }')
        'x86_recomp.39' = @('00145780','auto id=X86_MEM32(ctx.esp+4); if (id>=61 && id<=92) CdApiEnsureExtensions(); if (CdApiBaseForm(id)) { ctx.eax=id; ctx.esp+=4; return; }')
    }
    foreach ($file in $lookups.Keys) {
        $address,$hook = $lookups[$file]
        $signature = "X86_FUNC(__imp__sub_$address) {"
        $body = [IO.File]::ReadAllText("$source/$file.cpp")
        if (!$body.Contains($signature)) { throw "Consulta de ficha ausente: $address" }
        $body = $body.Replace($include,"$include`nuint32_t CdApiBaseForm(uint32_t); uint32_t CdApiLookupRow(X86Context&,uint8_t*,uint32_t,uint32_t); void CdApiEnsureExtensions();")
        if ($file -eq 'x86_recomp.11') {
            $body = $body.Replace($include,"$include`n#include `"cdapi_hit_1141.h`"")
            $damageEntry='X86_FUNC(__imp__sub_0005EA60) {'
            if (!$body.Contains($damageEntry)) { throw 'Cálculo de dano ausente.' }
            $damageInner='static void CdApiOriginalDamage(X86Context& ctx,uint8_t* base)'
            $body=$body.Replace($damageEntry,"uint32_t CdApiComputedDamage(uint32_t,uint32_t);`n$damageInner;`n$damageEntry`n    auto victim=ctx.ebx; CdApiOriginalDamage(ctx,base); ctx.eax=CdApiComputedDamage(victim,ctx.eax);`n}`n$damageInner {")
            foreach ($hit in @('0005EBE0','0005EE60')) {
                $hitEntry = "X86_FUNC(__imp__sub_$hit) {"
                if (!$body.Contains($hitEntry)) { throw "Rotina de dano ausente: $hit" }
                $inner = "static void CdApiOriginal$hit(X86Context& ctx,uint8_t* base)"
                $body = $body.Replace($hitEntry,"$inner;`n$hitEntry`n    CdApiNativeHit hit(base,ctx.eax); CdApiOriginal$hit(ctx,base); hit.finish();`n}`n$inner {")
            }
        }
        if ($file -eq 'x86_recomp.39') {
            # Evolution notices and the pause menu ask for a localized form name here.
            $nameLookup = 'X86_FUNC(__imp__sub_00145800) {'
            if (!$body.Contains($nameLookup)) { throw 'Nome da forma ausente.' }
            $body = $body.Replace($nameLookup,"$nameLookup`n    auto slot=ctx.esp+4, id=X86_MEM32(slot); if (auto source=CdApiBaseForm(id)) { X86_MEM32(slot)=source; __imp__sub_00145800(ctx,base); X86_MEM32(slot)=id; return; }")
            $check = 'X86_FUNC(__imp__sub_001451A0) {'
            if (!$body.Contains($check)) { throw 'Consulta de comando ausente.' }
            $body = $body.Replace($include,"$include`nuint32_t CdApiUseMenu(X86Context&,uint8_t*,uint32_t,bool);")
            $body = $body.Replace($check,"$check`n    auto cmd=X86_MEM32(ctx.esp+8); if (cmd>=128 && cmd<160) { ctx.eax=CdApiUseMenu(ctx,base,cmd,false); ctx.esp+=4; return; }")
        }
        CompileEdited $file $body.Replace($signature,"$signature`n    $hook")
    }
    $file = 'x86_recomp.41'
    $body = [IO.File]::ReadAllText("$source/$file.cpp")
    $dispatch = 'X86_FUNC(__imp__sub_00152F20) {'
    if (!$body.Contains($dispatch)) { throw 'Execução de comando ausente.' }
    $body = $body.Replace($include,"$include`nuint32_t CdApiUseMenu(X86Context&,uint8_t*,uint32_t,bool);")
    CompileEdited $file $body.Replace($dispatch,"$dispatch`n    auto id=X86_MEM32(ctx.esp+8); if (X86_MEM32(ctx.esp+4)==2 && id>=128 && id<160) { ctx.eax=CdApiUseMenu(ctx,base,id,true); ctx.esp+=4; return; }")
    $file = 'x86_recomp.93'
    $body = [IO.File]::ReadAllText("$source/$file.cpp").Replace($include,"$include`nuint32_t CdApiSkillIcon(uint32_t);")
    foreach ($reg in @('edi','edx')) {
        $operand = "ctx.$reg * 4u + 0x43B0A0u"
        if (!$body.Contains($operand)) { throw 'Ícone de comando ausente.' }
        $body = $body.Replace($operand,"CdApiSkillIcon(ctx.$reg) * 4u + 0x43B0A0u")
    }
    CompileEdited $file $body
    $file = 'x86_recomp.95'
    $body = [IO.File]::ReadAllText("$source/$file.cpp")
    $body = $body.Replace($include,"$include`nuint32_t CdApiBaseForm(uint32_t);`nstatic uint32_t MenuFormIndex(uint32_t index) { auto form=CdApiBaseForm(index/3+2); return form ? (form-2)*3 : index; }")
    # Each pause-menu form row has three words (name, portrait, actor type).
    foreach ($operand in @('ctx.edx * 4u + 0x43B988u','ctx.ecx * 4u + 0x43B98Cu','ctx.eax * 4u + 0x43B988u','ctx.eax * 4u + 0x43B990u')) {
        if (!$body.Contains($operand)) { throw 'Tabela visual do Innocent Devil ausente.' }
        $reg = $operand.Split(' ')[0]
        $body = $body.Replace($operand,$operand.Replace($reg,"MenuFormIndex($reg)"))
    }
    CompileEdited $file $body
    $file = 'x86_recomp.106'
    $body = ReadPartition $file
    $lookup = 'X86_FUNC(__imp__sub_003681B0) {'
    if (!$body.Contains($lookup)) { throw 'Texto de comando ausente.' }
    $body = $body.Replace($include,"$include`nuint32_t CdApiSkillText(X86Context&,uint8_t*,uint32_t);")
    CompileEdited $file $body.Replace($lookup,"$lookup`n    auto token=X86_MEM32(ctx.esp+4); if (token>=0x7400 && token<0x7440) { ctx.eax=CdApiSkillText(ctx,base,token); ctx.esp+=4; return; }")
}
if ($Extensions) {
    $deathName = 'x86_recomp.10'
    $deathCode = [IO.File]::ReadAllText("$source/$deathName.cpp")
    $deathEntry = 'X86_FUNC(__imp__sub_000597D0) {'
    if (!$deathCode.Contains($include) -or !$deathCode.Contains($deathEntry)) {
        throw 'Ponto de remoção do chefe ausente nesta versão.'
    }
    $cleanup = 'CdApiEncounterRemoving'
    $deathCode = $deathCode.Replace($include, "$include`nvoid $cleanup(uint8_t*, uint32_t);")
    $deathCode = $deathCode.Replace($deathEntry, "$deathEntry`n    $cleanup(base, X86_MEM32(ctx.esp+4));")
    CompileEdited $deathName $deathCode
}
& "$compiler/lld-link.exe" /lib /machine:x64 "/def:$PSScriptRoot/kernel32.def" "/out:$obj/kernel32.lib"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
$extensionObjects = @()
if ($Extensions) {
    $extensionObjects += "$obj/cdapi_extensions.obj"
    & "$compiler/clang.exe" -target x86_64-pc-windows-msvc '-std=c++20' -O2 -ffreestanding -fno-exceptions -fno-rtti -nostdinc -isystem "$compiler/include/freestanding" -c "$PSScriptRoot/cdapi_extensions.cpp" -o $extensionObjects[0]
    if ($LASTEXITCODE) { exit $LASTEXITCODE }
}
$objects = Get-ChildItem "$source/*.obj" | ForEach-Object {
    if ($replacements.ContainsKey($_.BaseName)) { $replacements[$_.BaseName] } else { $_.FullName }
}
& "$compiler/lld-link.exe" /dll /noentry /nodefaultlib /machine:x64 /opt:noicf /timestamp:0 "/def:$source/exports.def" "/implib:$obj/cdapi.lib" "/out:$package/Castlevania.dll" "$compiler/Castlevania.lib" "$obj/kernel32.lib" @extensionObjects @objects
exit $LASTEXITCODE
