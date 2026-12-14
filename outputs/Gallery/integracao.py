"""Bridge between native Gallery edits, named CDMF actions and the combined game profile."""
from engine import HERE,WORK,VERSION,mm,check
from library import compile_files,entries,require,package
import sys,zipfile,json,hashlib,tempfile,struct
from pathlib import Path
F3=HERE.parent/'CDMF/Fase3'
F4=HERE.parent/'CDMF/Fase4'
STATE=WORK/'fase4/jogar'
CORE=F4/'Gallery CDMF 1.15.0.zip'
DIGEST='9a94caf8f45d7e7ac6bcb597cbb12142f4db6a5931bae951c9f1d74f3392c2d4'
PREFIX='cdmf/'
sys.path.insert(0,str(F3))
from registro import compile_graph,FEATURE
import oponentes as enemy
import eventos as timeline

def profile_ids(folder):
    """Read the catalog actually deployed by the manager, including external projects."""
    path=folder/'assets/data/act-index.dar'
    if not path.is_file():return {}
    try:
        require(path.stat().st_size<=16384)
        (key,kind,body),=entries(path.read_bytes())
        magic,version,n,stride=struct.unpack_from('<4I',body)
        require((key,kind,magic,version,stride)==(1,0x43444143,0x334b4943,1,64))
        require(1<=n<=128 and len(body)==32+n*64)
        result={}
        for j in range(n):
            at=32+j*stride
            motion=struct.unpack_from('<I',body,at)[0]
            name=body[at+32:at+64].split(b'\0',1)[0].decode('ascii')
            require(motion==0x3e00+j and name.isprintable() and name)
            result[f'{motion:04X}']=name
        return result
    except (ValueError,struct.error,OSError):
        return {}

def is_action(k):
    return k.startswith(PREFIX)

def native(plan):
    return {k:v for k,v in plan.items() if not k.startswith((PREFIX,*enemy.PREFIXES))}

def as_commands(plan):
    result=[]
    for k,v in plan.items():
        if not is_action(k):continue
        require(isinstance(v,dict) and set(v)<={'source','keys','botao','pai','janela','eventos','autoral'},'Formato inválido no comando '+k)
        record=dict(id=k[len(PREFIX):],clipe=v['source'],botao=v['botao'])
        if 'keys' in v:record['chaves']=v['keys']
        for field in ('pai','janela','autoral'):
            if field in v:record[field]=v[field]
        result.append(record)
    return result

def from_commands(items):
    require(isinstance(items,list) and items,'Selecione uma lista de comandos da Fase 3.')
    out={}
    for item in items:
        require(isinstance(item,dict) and set(item)<={'id','pai','janela','botao','clipe','chaves','autoral'},'Comando inválido')
        k=PREFIX+item['id']
        require(k not in out,'Comando repetido '+k)
        spec=dict(source=item['clipe'],botao=item['botao'])
        if item.get('chaves'):spec['keys']=item['chaves']
        for field in ('pai','janela','autoral'):
            if field in item:spec[field]=item[field]
        out[k]=spec
    return out

def preview(plan,idx):
    graph=as_commands(plan)
    foes,clips=enemy.compile_moves(idx,plan)
    if not graph:return foes,clips
    files,rows=compile_graph(graph,idx)
    timeline.compile_events(plan,rows,files)
    raw={k:p for k,kind,p in entries(files['assets/data/movcdmf.dar'])}
    return ({PREFIX+r['nome']:r for r in rows}|foes,
            {PREFIX+r['nome']:raw[int(r['movimento'],16)] for r in rows}|clips)

def export(idx,plan,dest,title=None):
    graph=as_commands(plan)
    foes=enemy.variants(plan)
    if not (graph or foes):return package(idx,plan,dest)
    check()
    require(dest.resolve() not in (CORE.resolve(),enemy.CORE.resolve(),timeline.CORE.resolve()),'Escolha outro nome para preservar o núcleo.')
    files,rows=compile_graph(graph,idx) if graph else ({},[])
    files.update({'assets/data/'+k:v for k,v in compile_files(idx,native(plan)).items()})
    features=[FEATURE] if graph else []
    if timeline.compile_events(plan,rows,files):features.append(timeline.FEATURE)
    if foes:
        rows.extend(enemy.compile_moves(idx,plan,files)[0].values())
        features.append(enemy.FEATURE)
    info=dict(name=title or 'Animation Gallery • '+dest.stem,game_version=VERSION,requires_cdmf_api=1,requires_cdmf_features=features)
    tmp=dest.with_suffix('.partial')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mod.json',json.dumps(info))
        for k,v in files.items():z.writestr(k,v)
    with zipfile.ZipFile(tmp) as z:
        require(z.testzip() is None and all(z.read(k)==v for k,v in files.items()),'Erro ao validar o ZIP')
    tmp.replace(dest)
    return rows

def prepare_combined(state,pack):
    from perfil3 import profile
    with zipfile.ZipFile(pack) as z:
        core,digest=(enemy.CORE,enemy.DIGEST) if enemy.INDEX in z.namelist() else (CORE,DIGEST)
        if timeline.INDEX in z.namelist():core,digest=timeline.CORE,timeline.DIGEST
    with zipfile.ZipFile(core) as z:
        require(hashlib.sha256(z.read(mm.DLL)).hexdigest()==digest,'O núcleo combinado da Gallery mudou.')
    game=profile(state,pack,core=core)
    require(mm.digest(game/mm.DLL)==digest,'DLL instalada divergente')
    return game

def launch(idx,plan):
    from engine import run_game
    STATE.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=STATE) as folder:
        path=Path(folder)/'Projeto CDMF.zip'
        rows=export(idx,plan,path)
        game=prepare_combined(STATE,path)
    return run_game(game),game,{r['movimento'][2:]:r['nome'] for r in rows}
