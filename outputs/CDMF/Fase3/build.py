"""Build against the locally verified CDMF + CDAPI 1.5.0 Windows 1.15.0 compilation."""
from pathlib import Path
import sys,subprocess,hashlib,json,zipfile
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'Gallery'))
from engine import OLD,WORK,check,mm
ROOT=WORK/'fase3'
BUILD=ROOT/'build'
CD=OLD/'cdapi'
CO=CD/'obj-extensions-cdmf-1.15.0'
MOD=OLD/'cdmf'
PORT=mm.BUILD_115
CC=PORT/'compiler'
SRC=CC/'work/Castlevania'
DLL='CDMF - Expansao dinamica 1.15.0.zip'
FEATURE='hector-actions-v1'
def patch(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)
def compile_core(gallery=False,enemies=False,events=False):
    enemies=enemies or events
    gallery=gallery or enemies
    BUILD=WORK/('fase7/build' if events else 'fase5/build' if enemies else 'fase4/build' if gallery else 'fase3/build')
    assert mm.digest(PORT/mm.EXE)==mm.PORT_115_HASH and mm.digest(SRC/'default.xbe','sha1')==mm.GAME_HASH
    BUILD.mkdir(parents=True,exist_ok=True)
    text=(MOD/'catalog.h').read_text('utf8')
    text=patch(text,'#include "weapon_motion.h"','#include "moves.h"')
    (BUILD/'catalog.h').write_text(text,'utf8')
    text=(MOD/'weapon_motion.h').read_text('utf8')
    text=patch(text,'void UpdateCdmfAction(','void UpdateLegacyAction(')
    text=patch(text,'void SweepCdmfBlade(', 'bool IsExpandedWeaponTable(uint32_t);\nvoid SweepCdmfBlade(')
    text=patch(text,'X86_MEM32(controller+0x20)!=cdmfActions ||','!IsExpandedWeaponTable(X86_MEM32(controller+0x20)) ||')
    (BUILD/'moves.h').write_text(text,'utf8')
    replace={p.name:p for p in CO.glob('x86_recomp.*.obj')}
    for n in [81,91]:
        name=f'x86_recomp.{n}.obj'
        replace[name]=MOD/'obj-for-cdapi'/name
    for n in ([105,99,11] if events else [105,99]):
        key=f'x86_recomp.{n}'
        text=(CO/(key+'.cpp')).read_text('utf8')
        if n==105:
            text=patch(text,'#include "cdapi_catalog_adapter.h"','#include "cdapi_catalog_adapter.h"\n#include "actions.h"')
            text=patch(text,'    LoadCdmfWeapon(ctx, base);','    LoadCdmfWeapon(ctx, base);\n    LoadActions(ctx,base);')
            if enemies:text=patch(text,'#include "actions.h"','#include "actions.h"\n#include "../Fase5/enemies.h"')
            if enemies:text=patch(text,"    LoadActions(ctx,base);","    LoadActions(ctx,base);\n    LoadOpponents(ctx,base);")
            if events:
                text=patch(text,'#include "actions.h"','#define CDMF_TIMELINE\n#include "actions.h"')
                text=patch(text,'#include "../Fase5/enemies.h"','#include "../Fase5/enemies.h"\n#include "../Fase7/events.h"')
        elif n==99:
            text=patch(text,'void UpdateCdmfAction(X86Context&, uint8_t*);','void UpdateCdmfAction(X86Context&, uint8_t*);\nvoid PickNewAction(X86Context&, uint8_t*);')
            text=patch(text,'// 00330DA7 test eax, eax','PickNewAction(ctx,base);\n    // 00330DA7 test eax, eax')
            if events:
                text=patch(text,'void SweepCdmfBlade(', 'void TimelineSphere(X86Context&,uint8_t*);\nvoid SweepCdmfBlade(')
                for marker in ('00332076','003320AB','00332165'):
                    text=patch(text,'// '+marker+' call 0x0035CDE0','TimelineSphere(ctx,base);\n    // '+marker+' call 0x0035CDE0')
        else:
            text=patch(text,'#include "cdapi_hit_1141.h"','#include "cdapi_hit_1141.h"\nuint32_t TimelineDamage(uint8_t*,uint32_t,uint32_t,uint32_t);')
            text=patch(text,'auto victim=ctx.ebx; CdApiOriginalDamage(ctx,base); ctx.eax=CdApiComputedDamage(victim,ctx.eax);','auto victim=ctx.ebx, origin=ctx.eax; CdApiOriginalDamage(ctx,base); ctx.eax=CdApiComputedDamage(victim,TimelineDamage(base,origin,victim,ctx.eax));')
        path=BUILD/(key+'.cpp')
        path.write_text(text,'utf8')
        obj=path.with_suffix('.obj')
        replace[obj.name]=obj
        cmd=[CC/'clang.exe','-target','x86_64-pc-windows-msvc','-fms-compatibility-version=19.40','-std=c++20','-O2','-march=x86-64-v2','-fno-strict-aliasing','-DNDEBUG','-DX86_GAME_CODE','-nostdinc','-nostdinc++','-w','-isystem',CC/'include/freestanding']
        for d in (CC/'include',SRC,CD,MOD,HERE):cmd+=['-I',d]
        subprocess.run(cmd+['-c',path,'-o',obj],check=True)
    libs=[]
    if gallery:
        key='x86_recomp.107'
        assert key+'.obj' not in replace
        text=(SRC/(key+'.cpp')).read_text('utf8')
        inc='#include "x86_recomp_shared.h"'
        text=patch(text,inc,inc+'\n#include "observe.h"')
        marker='// 0036E7F7 push ebp'
        route=''
        if enemies:
            text=patch(text,'#include "observe.h"','#include "observe.h"\nuint32_t EnemyVariant(uint8_t*,uint32_t,uint32_t);\nvoid EnemySample(uint8_t*,uint32_t,uint32_t,uint32_t);')
            route='ctx.ebp=EnemyVariant(base,ctx.ebp,ctx.edi);\n    '
            end='// 0036E85E mov eax, [ebx+0x20]'
            text=patch(text,end,'EnemySample(base,ctx.ebx,ctx.ebp,ctx.edi);\n    '+end)
        text=patch(text,marker,route+'observe(base,ctx.ebx,ctx.ebp,ctx.edi);\n    '+marker)
        path=BUILD/(key+'.cpp')
        path.write_text(text,'utf8')
        obj=path.with_suffix('.obj')
        replace[obj.name]=obj
        subprocess.run(cmd+['-I',HERE.parents[1]/'Gallery','-c',path,'-o',obj],check=True)
        definition=BUILD/'observe.def'
        definition.write_text('LIBRARY KERNEL32.dll\nEXPORTS\nCreateFileW\nWriteFile\nGetTickCount64\n','ascii')
        libs.append(BUILD/'observe.lib')
        subprocess.run([CC/'lld-link.exe','/lib','/machine:x64',f'/def:{definition}',f'/out:{libs[0]}'],check=True)
    objects=[replace.get(p.name,p) for p in sorted(SRC.glob('*.obj'))]
    assert set(replace.values())<=set(objects)
    dll=BUILD/'Castlevania.dll'
    subprocess.run([CC/'lld-link.exe','/dll','/noentry','/nodefaultlib','/machine:x64','/opt:noicf','/timestamp:0',f'/def:{SRC}/exports.def',f'/implib:{BUILD}/actions.lib',f'/out:{dll}',CC/'Castlevania.lib',CO/'kernel32.lib',*libs,CO/'cdapi_extensions.obj',*objects],check=True)
    manifest=dict(name='CDMF - Expansão dinâmica com CDAPI 1.5.0',game_version='1.15.0',cdmf_api=1,cdmf_features=['cdapi-v1','cdapi-content-ids-v1',FEATURE])
    dest=HERE/DLL
    if gallery:
        dest=HERE.parent/'Fase4/Gallery CDMF 1.15.0.zip'
        manifest.update(name='Animation Gallery + CDMF + CDAPI 1.5.0')
        manifest['cdmf_features'].append('gallery-v1')
    if enemies:
        dest=HERE.parent/'Fase5/CDMF - Inimigos e chefes 1.15.0.zip'
        manifest.update(name='CDMF - Inimigos e chefes + Gallery + CDAPI 1.5.0')
        manifest['cdmf_features'].append('enemy-motions-v1')
    if events:
        dest=HERE.parent/'Fase7/CDMF - Eventos 1.15.0.zip'
        manifest.update(name='CDMF - Eventos + Gallery + CDAPI 1.5.0')
        manifest['cdmf_features'].append('timeline-v1')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(dest,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mod.json',json.dumps(manifest,ensure_ascii=False))
        z.write(dll,'Castlevania.dll')
    print('DLL',mm.digest(dll))
if __name__=='__main__':compile_core('--gallery' in sys.argv,'--enemies' in sys.argv,'--events' in sys.argv)
