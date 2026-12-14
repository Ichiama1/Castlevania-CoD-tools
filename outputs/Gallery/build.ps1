$ErrorActionPreference='Stop'
if (!$env:COD_BUILD_115) { throw 'Defina COD_BUILD_115.' }
$c=Join-Path $env:COD_BUILD_115 'compiler'
$s="$c/work/Castlevania"
if ((Get-FileHash "$s/default.xbe" -Algorithm SHA1).Hash -ne '423BC19B7CED263570DCE5E7CD5D81954DFBE13C'){throw 'XBE'}
$d=[IO.Path]::GetFullPath("$PSScriptRoot/../../work/build")
New-Item -Type Directory -Force $d | Out-Null
$src=[IO.File]::ReadAllText("$s/x86_recomp.107.cpp")
$mark='// 0036E7F7 push ebp'
$inc='#include "x86_recomp_shared.h"'
if(!$src.Contains($inc) -or !$src.Contains($mark)){throw 'Build'}
[IO.File]::WriteAllText("$d/observer.cpp",$src.Replace($inc,"$inc`n#include `"observe.h`"").Replace($mark,"observe(base,ctx.ebx,ctx.ebp,ctx.edi);`n`t$mark"))
"LIBRARY KERNEL32.dll`nEXPORTS`nCreateFileW`nWriteFile`nGetTickCount64" | Set-Content "$d/kernel32.def" -Encoding ascii
& "$c/lld-link.exe" /lib /machine:x64 "/def:$d/kernel32.def" "/out:$d/kernel32.lib"
if($LASTEXITCODE){throw 'lib'}
& "$c/clang.exe" -target x86_64-pc-windows-msvc '-fms-compatibility-version=19.40' '-std=c++20' -O2 '-march=x86-64-v2' -fno-strict-aliasing -DNDEBUG -DX86_GAME_CODE -nostdinc -nostdinc++ -w -isystem "$c/include/freestanding" -I "$c/include" -I $s -I $PSScriptRoot -c "$d/observer.cpp" -o "$d/observer.obj"
if($LASTEXITCODE){throw 'compile'}
$objects=Get-ChildItem "$s/*.obj" | Where-Object Name -ne 'x86_recomp.107.obj' | ForEach-Object FullName
& "$c/lld-link.exe" /dll /noentry /nodefaultlib /machine:x64 /opt:noicf /timestamp:0 "/def:$s/exports.def" "/implib:$d/observer.lib" "/out:$PSScriptRoot/Castlevania.dll" "$c/Castlevania.lib" "$d/kernel32.lib" "$d/observer.obj" @objects
if($LASTEXITCODE){throw 'link'}
