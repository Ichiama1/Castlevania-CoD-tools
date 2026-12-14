"""CDMF 5/6. One scoped motion bank shared by enemies, objects and Innocent Devils."""
from library import header,entries,require,tracks,motion,original,DATA,read,edit,np,norm,Rot,category
from registro import dar,fnv
from pathlib import Path
import re,struct
from functools import lru_cache
from engine import BASE,check
from collections import defaultdict
F5=Path(__file__).resolve().parents[1]/'CDMF/Fase5'
F6=F5.parent/'Fase6'
CORE=F5/'CDMF - Inimigos e chefes 1.15.0.zip'
DIGEST='29ee7686f77dbe52458d381133e576b45272c816692cb6697ee322c47994ca65'
FEATURE='enemy-motions-v1'
MAGIC=0x354d4443
PREFIX='inimigo/'
OBJECT='objeto/'
DEVIL='devil/'
EXTRAS=(OBJECT,DEVIL)
PREFIXES=(PREFIX,*EXTRAS)
GROUPS={'Inimigos':PREFIX,'Chefes':PREFIX,'Objetos':OBJECT,'Innocent Devils':DEVIL}
LABELS={'Inimigos':'Inimigo','Chefes':'Chefe','Objetos':'Objeto','Innocent Devils':'Innocent Devil'}
def group(k):
    return GROUPS.get(category(k))
FIRST=0x3f00
LIMIT=128
ROW=struct.Struct('<12I32s32s')
INDEX='assets/data/en-index.dar'
MOVES='assets/data/en-moves.dar'
@lru_cache(1)
def resource_slots():
    check()
    data=(BASE/'assets/default.xbe').read_bytes()
    base,=struct.unpack_from('<I',data,0x104)
    num,table=struct.unpack_from('<II',data,0x11c)
    segments=[struct.unpack_from('<5I',data,table-base+i*56) for i in range(num)]
    def read(va,n):
        for flags,start,size,offset,raw in segments:
            if start<=va<start+raw:return data[offset+va-start:offset+va-start+n]
        return bytes(n)
    mapping={}
    for i in range(0x7ae):
        addr=int.from_bytes(read(0x4cb4a8+i*4,4),'little')
        p=read(addr,64)
        path=p[4:].split(b'\0',1)[0].lower()
        if path.startswith(b'data\\') and path.endswith(b'.dar'):
            archive=path[5:-4].decode('ascii')
            if group(archive):
                mapping[archive]=(i,int.from_bytes(read(0x4c95f0+i*4,4),'little'))
    return mapping

@lru_cache(1)
def slots():
    return {k:v for k,v in resource_slots().items() if k.startswith('en')}

def mapped(k):
    return '/' in k and k.split('/')[0] in resource_slots()

def eligible(k):
    return k.startswith('en') and '/' in k and k.split('/')[0] in slots()

def residual(k):
    return k.startswith('en') and '/' in k and not eligible(k)

@lru_cache(32)
def classification(k):
    channels=list(tracks(original(k)))
    if not channels:return 'Sem canais'
    return 'Movimento' if any((q!=q[0]).any() for _,_,_,q,_ in channels) else 'Pose estática'

def destinations(idx,k):
    if group(k) in EXTRAS and not mapped(k):
        if classification(k)=='Sem canais':return []
        return sorted(x for x in idx if mapped(x) and group(x)==group(k) and idx[x][:2]==idx[k][:2])
    if not residual(k) or classification(k)=='Sem canais':return []
    return sorted(x for x in idx if eligible(x) and idx[x][1]==idx[k][1])

def transfer_rotations(source,dest,window):
    """Sample donor rotations on the host clock. Keep roots and translations intact."""
    duration,rig,_=header(dest)
    src_duration,src_rig,_=header(source)
    require(rig==src_rig and duration and src_duration,'Hierarquias ou duração incompatíveis.')
    donor={bone:(ts,q) for kind,bone,ts,q,_ in tracks(source) if kind in (1,13) and rig[bone]!=255}
    begin,end=window
    out=bytearray(dest)
    changed=False
    for kind,bone,times,values,offset in tracks(dest):
        if kind not in (1,13) or bone not in donor:continue
        ts,q=donor[bone]
        require(np.isfinite(q).all() and (np.linalg.norm(q,axis=1)>0).all() and (np.diff(ts)>0).all(),
                'Canal de origem inválido.')
        q=norm(q)
        # Adjacent quaternions need the same hemisphere for normalized interpolation.
        flip=np.sum(q[:-1]*q[1:],axis=1)<0
        q[1:]*=np.cumprod(np.where(flip,-1.,1.))[:,None]
        samples=norm(np.stack([np.interp(times*src_duration/duration,ts,c) for c in q.T],axis=1))
        # A reference pose can differ by 180 degrees even with the same hierarchy.
        # Limit static offsets and keep the host's movement underneath the pose.
        fade=min(6.,(end-begin)/3.)
        weight=np.ones(len(times))
        if fade and len(times)>1 and np.any((times>begin)&(times<end)):
            weight=np.clip(np.minimum(times-begin,end-times)/fade,0,1)
        host=Rot.from_quat(values)
        if np.all(q==q[0]):
            mid=int(np.argmin(abs(times-(begin+end)*.5)))
            correction=(host[mid].inv()*Rot.from_quat(q[0])).as_rotvec()
            correction*=min(1.,np.radians(22)/max(1e-12,np.linalg.norm(correction)))
            result=host*Rot.from_rotvec(weight[:,None]*correction)
        else:
            delta=(host.inv()*Rot.from_quat(samples)).as_rotvec()
            result=host*Rot.from_rotvec(weight[:,None]*delta)
        samples=result.as_quat()
        encoded=np.rint(samples*32767).astype('<i2') if kind==13 else samples.astype('<f4')
        encoded[weight==0]=values[weight==0]
        data=encoded.tobytes()
        changed|=data!=dest[offset:offset+len(data)]
        out[offset:offset+len(data)]=data
    require(changed,'O destino não tem rotações comuns que possam ser alteradas.')
    return bytes(out)
def variants(plan):
    return {k:v for k,v in plan.items() if k.startswith(PREFIXES)}
def compile_moves(idx,plan,files=None):
    items=variants(plan)
    require(len(items)<=LIMIT,'Inimigos, chefes, objetos e Innocent Devils compartilham 128 variantes.')
    require(len({k.split('/',1)[1] for k in items})==len(items),'Nome de variante repetido em outra categoria.')
    windows=defaultdict(list)
    grouped=defaultdict(list)
    rows={};clips={}
    for i,(key,v) in enumerate(sorted(items.items())):
        name=key.split('/',1)[1]
        require(len(name)<=31 and re.fullmatch('[a-z0-9_-]+:[a-z0-9_-]+',name),'Use um nome único no formato grupo:nome, até 31 caracteres.')
        require(isinstance(v,dict) and set(v)<={'source','keys','alvo','janela','chaves_origem'},'Campos inválidos em '+name)
        target=v['alvo']
        src=v['source']
        require(target in idx and mapped(target) and src in idx and group(target)==group(src)
                and key.startswith(group(target)),'Escolha um destino mapeado e uma origem da mesma categoria.')
        imported=residual(src)
        require(imported or 'chaves_origem' not in v,'Chaves de origem exigem um clipe sem vínculo.')
        require(target not in plan,'O mesmo ID tem uma edição nativa. Transfira essa edição para a variante ou restaure o original.')
        archive,number=target.split('/')
        num=int(number,16)
        require(len(archive)<=31 and 0<num<65536 and not FIRST<=num<FIRST+LIMIT,'ID de origem incompatível')
        n,rig,_=header(original(target))
        require(0<n and 0<len(rig)<=255 and idx[src][1]==idx[target][1] and (imported or idx[src][0]==n),'A duração e o esqueleto precisam coincidir com o destino.')
        a,b=v['janela']
        require(type(a)==type(b)==int and 0<=a<=b<=n,'Janela fora do movimento original')
        require(all(b<l or a>h for l,h in windows[target]),'Janelas sobrepostas em '+target)
        windows[target].append((a,b))
        if imported:
            donor=motion(idx,src,{src:{'keys':v.get('chaves_origem',{})}})
            p=transfer_rotations(donor,motion(idx,target,{}),(a,b))
            if v.get('keys'):p=edit(p,v['keys'])
        else:
            p=motion(idx,target,{target:{'source':src,'keys':v.get('keys',{})}})
        require(header(p)[:2]==(n,rig) and list(tracks(p)) and 128<=len(p)<=8388608,'Movimento incompatível')
        added=FIRST+i
        grouped[archive].append((added,num,key))
        clips[key]=p
        rows[key]=dict(nome=name,movimento=f'0x{added:04X}',acao='0x'+number,origem=src,alvo=target,
                       duracao=n,inicio=a,fim=b,tipo=LABELS[category(target)],ossos=len(rig))
    if files is not None and rows:
        require(not (DATA/'kepb020.dar').exists() and 'assets/data/kepb020.dar' not in files,
                'O recurso kepb020 está ocupado. Não há espaço para carregar as variantes.')
        records=[None]*len(rows)
        for archive,bindings in grouped.items():
            path='assets/data/'+archive+'.dar'
            raw=files[path] if path in files else (DATA/(archive+'.dar')).read_bytes()
            slot,capacity=resource_slots()[archive]
            require(len(raw)==capacity,'O tamanho do DAR de origem mudou. Exporte apenas as variantes para '+archive)
            offsets={ident:32+16*j+read('<I',raw,40+16*j)[0] for j,(ident,kind,_) in enumerate(entries(raw)) if kind==18}
            for added,num,key in bindings:
                r=rows[key]
                p=clips[key]
                source=original(r['alvo'])
                require(128<=len(source)<=8388608 and raw[offsets[num]:offsets[num]+len(source)]==source,'A origem nativa foi modificada')
                records[added-FIRST]=ROW.pack(num,added,r['duracao'],r['inicio'],r['fim'],offsets[num],
                    len(source),len(p),fnv(source),fnv(p),r['ossos'],slot,r['nome'].encode('ascii'),archive.encode('ascii'))
        body=b''.join(records)
        files[MOVES]=dar([(FIRST+i,18,p) for i,p in enumerate(clips.values())])
        require(len(files[MOVES])<=8*1024*1024,'O arquivo de movimentos excede 8 MiB.')
        files[INDEX]=dar([(1,MAGIC,struct.pack('<8I',MAGIC,2,len(rows),ROW.size,fnv(body),len(files[MOVES]),fnv(files[MOVES]),0)+body)])
    return rows,clips
def ids(folder):
    path=folder/INDEX
    if not path.is_file():return {}
    try:
        require(path.stat().st_size<=16384)
        (key,kind,p),=entries(path.read_bytes())
        magic,version,n,stride,h=read('<5I',p)
        require((key,kind,magic,version,stride)==(1,MAGIC,MAGIC,2,ROW.size))
        require(0<n<=LIMIT and len(p)==32+n*stride and h==fnv(p[32:]))
        return {f'{r[1]:04X}':r[-2].split(b'\0')[0].decode('ascii') for r in ROW.iter_unpack(p[32:])}
    except (ValueError,OSError,struct.error):return {}




