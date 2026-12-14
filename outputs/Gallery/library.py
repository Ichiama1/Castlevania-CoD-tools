"""DAR and Xbox motion library for Castlevania Animation Gallery."""
from engine import *
from functools import lru_cache
from collections import defaultdict, Counter
from struct import unpack_from as read, pack_into as put
import numpy as np
from scipy.spatial.transform import Rotation as Rot, Slerp

def require(ok,why="Estrutura DAR inválida"):
    if not ok: raise ValueError(why)

def entries(b):
    magic,res,size,_,count,table=read("<6I",b)
    require(magic==0x82734927 and size==len(b) and table==32 and 32+16*count<=size)
    end=table+16*count
    keys=set()
    for i in range(count):
        at=table+16*i
        key,kind,off,n=read("<4I",b,at)
        start=at+off
        require(key not in keys and start>=end and start%128==0 and start+n<=size)
        keys.add(key)
        yield key,kind,b[start:start+n]
        end=start+n

def repack(b,changes):
    rows=list(entries(b))
    require(changes.keys() <= {k for k,t,p in rows if t==18})
    new=bytearray(b[:32+16*len(rows)])
    expected=[]
    for i,(key,kind,raw) in enumerate(rows):
        p=changes.get(key,raw)
        if key in changes:
            require(header(p)[1]==header(raw)[1],"Esqueletos diferentes")
            list(tracks(p))
        at=32+i*16
        new.extend(bytes(-len(new)%128))
        put("<II",new,at+8,len(new)-at,len(p))
        new.extend(p)
        expected.append((key,kind,p))
    new.extend(bytes(-len(new)%2048))
    put("<I",new,8,len(new))
    require(list(entries(bytes(new)))==expected,"Falha ao verificar os recursos preservados")
    return bytes(new)

def header(p):
    magic,duration,rate,_,r,t,_=read("<7I",p)
    require(magic==0xff010001 and read("<I",p,t)[0]==0xff010002)
    tag,n,extra,o=read("<IHHI",p,r)
    require(tag==0xff010003 and r+o+2*n<=t and t+8<=len(p))
    bones=p[r+o:r+o+2*n]
    require(all(i==j and (a<i or a==255) for j,(i,a) in enumerate(struct.iter_unpack('BB',bones))))
    return duration&65535,bytes(bones[1::2]),t

def tracks(p):
    frames,rig,t=header(p)
    first=next((v for v, in struct.iter_unpack('<I',p[t+8:]) if v),8)
    require(8<=first<=len(p)-t and first%4==0)
    for rel, in struct.iter_unpack('<I',p[t+8:t+first]):
        if not rel: continue
        at=t+rel
        kind,fmt,ko,vo=read('<4I',p,at)
        count=fmt&65535
        bone=(fmt>>16)&255
        small=fmt>>24
        require(first<=rel and 16<=ko<=vo and at+vo<=len(p) and small in (0,1))
        if kind not in (1,4,13,16) or bone>=len(rig) or not count: continue
        require(ko+count*(2-small)<=vo and at+vo+count*(16 if kind<13 else 8)<=len(p))
        times=np.frombuffer(p,'u1' if small else '<u2',count,at+ko).astype(float)
        values=np.frombuffer(p,'<f4' if kind<13 else '<i2',count*4,at+vo).reshape(-1,4).astype(float)
        yield kind,bone,times,values,at+vo

def category(name):
    # The tower and save room use their own embedded object clips.
    if name.split('/')[0] in ('clka009','mcmn000','isucollect'):return 'Objetos'
    for prefix,label in [('playhector','Personagens'),('playralph','Personagens'),('bgobjulia','Personagens'),('enbs','Chefes'),('en','Inimigos'),('fmlr','Innocent Devils'),('play','Equipamento'),('bgob','Objetos'),('otst','Objetos')]:
        if name.startswith(prefix): return label
    return 'Cenários e outros'

def alias(name):
    room={'clka009':'Engrenagens da torre','mcmn000':'Estátua da sala de save','isucollect':'Estátua de teste'}
    if name.split('/')[0] in room:return room[name.split('/')[0]]
    for s,a in [('playhector','Hector'),('playralph','Trevor'),('enbsisac','Isaac'),('enbsralph','Trevor'),('encmskeleton','Esqueleto'),('bgobgrwheel','Engrenagem'),('bgobsavezou','Estátua'),('enbsdeath','Morte'),('enbsclock','Relógio'),('bgobjulia','Julia'),('playshortsword','Espada curta')]:
        if name.startswith(s):return a
    return ''

def scan(progress=lambda x:None):
    check()
    paths=sorted(DATA.glob('*.dar'))
    stamp=[[p.name,p.stat().st_size,p.stat().st_mtime_ns] for p in paths]
    cache=WORK/'index3.json'
    if cache.exists():
        info=json.loads(cache.read_text('utf8'))
        if info['stamp']==stamp:return info
    info=dict(stamp=stamp,clips={},models=defaultdict(list),errors={})
    for i,path in enumerate(paths):
        if i%50==0:progress(i/len(paths))
        try:
            with path.open('rb') as stream:
                head=stream.read(32)
                n,t=read('<II',head,16)
                require(t==32 and n<100000)
                if not any(k in (14,18) for _,k,_,_ in struct.iter_unpack('<4I',stream.read(16*n))):continue
                stream.seek(0)
                rows=list(entries(stream.read()))
            for key,kind,p in rows:
                if kind==18:
                    frames,rig,t=header(p)
                    info['clips'][f'{path.stem}/{key:04X}']=[frames,rig.hex(),len(p),hashlib.sha256(p).hexdigest()]
                elif kind==14:
                    magic,_,mat,count,off=read('<5I',p)
                    require(magic==0xffff0003 and count<=255)
                    rig=bytes(v&255 for v in read(f'<{count}H',p,off))
                    info['models'][rig.hex()].append([path.stem,key])
        except Exception as e:info['errors'][path.name]=str(e)
    tmp=cache.with_suffix('.tmp')
    tmp.write_text(json.dumps(info),'utf8')
    tmp.replace(cache)
    return info

@lru_cache(10)
def archive(name):
    require(Path(name).name==name)
    return {k:(t,p) for k,t,p in entries((DATA/(name+'.dar')).read_bytes())}

def original(key):
    name,ident=key.split('/')
    kind,p=archive(name)[int(ident,16)]
    require(kind==18)
    return p

def norm(x):
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)

def edit(p,keys):
    """Apply local XYZ degree offsets with additional samples on sparse tracks."""
    out=bytearray(p)
    duration,rig,t=header(p)
    done=set(); first_patch=None
    for kind,bone,times,values,off in tracks(p):
        if kind not in (1,13) or str(bone) not in keys:continue
        controls=keys[str(bone)]
        points=sorted((int(k),v) for k,v in controls.items())
        require(0<=points[0][0]<=points[-1][0]<=duration)
        xyz=np.array([v for k,v in points],float)
        require(xyz.shape==(len(points),3) and np.isfinite(xyz).all() and np.abs(xyz).max()<=360)
        inserted=any(k not in times for k,_ in points)
        if inserted:
            expanded=np.union1d(times,[k for k,_ in points])
            if len(times)==1:
                values=np.repeat(values,len(expanded),axis=0)
            else:
                values=Slerp(times,Rot.from_quat(values))(np.clip(expanded,times[0],times[-1])).as_quat()
            times=expanded
        delta=np.stack([np.interp(times,[k for k,v in points],col) for col in xyz.T],axis=1)
        result=(Rot.from_quat(values)*Rot.from_euler('xyz',delta,degrees=True)).as_quat()
        if kind==13:result=np.rint(result*32767).astype('<i2')
        else:result=result.astype('<f4')
        if inserted:
            # A channel is addressed relative to the track block. Keep unrelated offsets stable.
            first=next(d for d, in struct.iter_unpack('<I',p[t+8:]) if d)
            slot=next(j for j in range(t+8,t+first,4) if (d:=read('<I',p,j)[0]) and t+d+read('<I',p,t+d+12)[0]==off)
            small=int(times[-1]<256 and duration<256)
            ts=times.astype('u1' if small else '<u2').tobytes()
            ts+=bytes(-len(ts)%16)
            out.extend(bytes(-len(out)%16))
            initial=read('<I',p,slot)[0]==first
            if initial:first_patch=(len(out),t+first,slot)
            else:put('<I',out,slot,len(out)-t)
            out.extend(struct.pack('<4I',kind,(small<<24)|(bone<<16)|len(times),16,16+len(ts)))
            out.extend(ts)
            out.extend(result.tobytes())
            out.extend(bytes(-len(out)%128))
            if initial:
                first_patch=first_patch+(bytes(out[first_patch[0]:]),)
                del out[first_patch[0]:]
        else:
            out[off:off+result.nbytes]=result.tobytes()
        done.add(str(bone))
    if first_patch:
        _,start,slot,block=first_patch
        block+=bytes(-len(block)%128)
        for j in range(t+8,start,4):
            d=read('<I',out,j)[0]
            if d and j!=slot:put('<I',out,j,d+len(block))
        out[start:start]=block
    require(done==set(keys),"Canal de rotação indisponível")
    # Native two-bone IK would otherwise put an edited arm or leg back at its target.
    r=read('<I',p,16)[0]
    count,_,offset=read('<HII',p,r+6)
    start=r+offset
    if count and start+count*5<=t:
        kept=[]
        for i in range(count):
            rec=p[start+i*5:start+i*5+5]
            target,mode,root,end,pole=rec
            if mode==1 and end<len(rig) and rig[end]<len(rig) and rig[rig[end]]==root and (str(root) in keys or str(rig[end]) in keys):
                continue
            kept.append(rec)
        put('<H',out,r+6,len(kept))
        out[start:start+count*5]=b''.join(kept).ljust(count*5,b'\0')
    return bytes(out)

def motion(idx,key,plan):
    spec=plan.get(key,{})
    src=spec.get('source',key)
    require(idx[key][1]==idx[src][1],"Hierarquias de ossos diferentes")
    p=original(src)
    require(hashlib.sha256(p).hexdigest()==idx[src][3],"Fonte alterada. Refaça a leitura.")
    return edit(p,spec['keys']) if spec.get('keys') else p

def compile_files(idx,plan):
    grouped=defaultdict(dict)
    for k in plan:
        name,num=k.split('/')
        grouped[name+'.dar'][int(num,16)]=motion(idx,k,plan)
    return {name:repack((DATA/name).read_bytes(),changes) for name,changes in grouped.items()}

def package(idx,plan,target):
    require(plan,"A lista de alterações está vazia.")
    files=compile_files(idx,plan)
    tmp=target.with_suffix('.tmp')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mod.json',json.dumps(dict(name="Castlevania Animation Gallery • "+target.stem,game_version=VERSION,description=", ".join(plan))))
        for name,b in files.items(): z.writestr('assets/data/'+name,b)
    with zipfile.ZipFile(tmp) as z:require(z.testzip() is None)
    tmp.replace(target)

if __name__=='__main__':
    data=scan()
    idx=data['clips']
    print(len(idx),len({k.split('/')[0] for k in idx}),len(set(k.split('/')[1] for k in idx)),len(set(a[3] for a in idx.values())),len(data['errors']),list(data['errors'].items())[:8])
    print(Counter(category(k) for k in idx),sum(a[1] in data['models'] for a in idx.values()))
    errors=Counter()
    for k in idx:
        try:list(tracks(original(k)))
        except Exception as e: errors[str(e)]+=1
    print(errors)



