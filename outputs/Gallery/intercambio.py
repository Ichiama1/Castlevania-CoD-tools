"""glTF 2.0 interchange for the CDMF Hector node hierarchy. No mesh required."""
import base64,json,struct,re
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation as R,Slerp
from autoral import BONES,poses,rest,hr,require
AXIS=np.array([-1.,-1.,1.])
QUAT=np.r_[AXIS,1.]
UNIT=200.
MAX=16*1024*1024
def node_name(b):return f'CDMF_{b:02d}'

def glb(spec,keys,title='CDMF'):
    local=poses(spec,keys)
    buf=bytearray()
    views=[];access=[];nodes=[];samplers=[];channels=[]
    def add(arr,kind):
        a=np.asarray(arr,dtype='<f4')
        view=len(views)
        views.append(dict(buffer=0,byteOffset=len(buf),byteLength=a.nbytes))
        buf.extend(a.tobytes())
        acc=dict(bufferView=view,componentType=5126,count=len(a),type=kind)
        if kind=='SCALAR':acc.update(min=[float(a.min())],max=[float(a.max())])
        access.append(acc)
        return view
    time=add(np.arange(len(local))/60,'SCALAR')
    for b,parent in enumerate(hr.RIG):
        m=rest()[b]
        node=dict(name=node_name(b),translation=(m[3,:3]*AXIS/UNIT).tolist(),
                  rotation=(R.from_matrix(m[:3,:3].T).as_quat()*QUAT).tolist(),extras={'nome':hr.NAMES[b]})
        nodes.append(node)
        if parent!=255:nodes[parent].setdefault('children',[]).append(b)
        if b not in BONES:continue
        q=R.from_matrix(local[:,b,:3,:3].transpose(0,2,1)).as_quat()*QUAT
        q[1:]*=np.cumprod(np.where((q[1:]*q[:-1]).sum(1)<0,-1,1))[:,None]
        def channel(name,arr,fmt):
            channels.append(dict(sampler=len(samplers),target=dict(node=b,path=name)))
            samplers.append(dict(input=time,output=add(arr,fmt),interpolation='LINEAR'))
        channel('rotation',q,'VEC4')
        if b==1:channel('translation',local[:,1,3,:3]*AXIS/UNIT,'VEC3')
    doc=dict(asset=dict(version='2.0',generator='CDMF Animation Gallery'),scene=0,scenes=[dict(nodes=[0])],
             nodes=nodes,animations=[dict(name=title,samplers=samplers,channels=channels)],
             bufferViews=views,accessors=access,buffers=[dict(byteLength=len(buf))])
    raw=json.dumps(doc,ensure_ascii=False,separators=(',',':')).encode()
    raw+=b' '*(-len(raw)%4)
    return struct.pack('<4sII',b'glTF',2,28+len(raw)+len(buf))+struct.pack('<I4s',len(raw),b'JSON')+raw+struct.pack('<I4s',len(buf),b'BIN\0')+buf

def document(path):
    require(path.stat().st_size<=MAX,'Arquivo maior que 16 MiB.')
    raw=path.read_bytes()
    if raw[:4]==b'glTF':
        version,length,a,tag=struct.unpack_from('<III4s',raw,4)
        require(version==2 and tag==b'JSON' and len(raw)==length and a%4==0,'Cabeçalho GLB inválido.')
        doc=json.loads(raw[20:20+a])
        n,tag=struct.unpack_from('<I4s',raw,20+a)
        data=raw[28+a:]
        require(n==len(data) and tag==b'BIN\0' and n%4==0,'Bloco binário GLB inválido.')
    else:
        doc=json.loads(raw.decode('utf-8-sig'))
        uri=doc['buffers'][0]['uri']
        if uri.startswith(('data:application/octet-stream;base64,','data:application/gltf-buffer;base64,')):
            data=base64.b64decode(uri.split(',',1)[1],validate=True)
        else:
            require(re.fullmatch(r'[A-Za-z0-9_ .-]+\.bin',uri),'Use um .bin local ao lado do glTF ou um GLB.')
            file=(path.parent/uri).resolve()
            require(file.parent==path.parent.resolve() and file.is_file() and file.stat().st_size<=MAX,'Buffer externo inválido.')
            data=file.read_bytes()
    require(doc['asset']['version']=='2.0' and not doc.get('extensionsRequired') and len(doc['buffers'])==1,'Use glTF 2.0 sem compressão com um buffer.')
    size=doc['buffers'][0]['byteLength']
    require(type(size)==int and 0<size<=len(data)<=size+3 and len(data)<=MAX,'Tamanho de buffer incorreto.')
    return doc,data[:size]

def at(seq,i):
    require(type(i)==int and 0<=i<len(seq),'Índice glTF inválido.')
    return seq[i]

def read_values(doc,data,index,width):
    a=at(doc['accessors'],index)
    require(a['componentType']==5126 and a['type']=={1:'SCALAR',3:'VEC3',4:'VEC4'}[width]
            and 'sparse' not in a and not a.get('normalized'),'Use chaves float32 sem compressão.')
    v=at(doc['bufferViews'],a['bufferView'])
    base,length,count=v.get('byteOffset',0),v['byteLength'],a['count']
    offset,stride=a.get('byteOffset',0),v.get('byteStride',width*4)
    require(all(type(x)==int and x>=0 for x in (base,length,count,offset,stride))
            and v['buffer']==0 and 1<=count<=36001 and width*4<=stride<=252 and (base|offset|stride)%4==0
            and base+length<=len(data) and offset+(count-1)*stride+4*width<=length,'Faixa de dados glTF inválida.')
    arr=np.ndarray((count,width),dtype='<f4',buffer=data,offset=base+offset,strides=(stride,4)).astype(float)
    require(np.isfinite(arr).all(),'Amostras não finitas.')
    return arr

def convert(doc,data,index=0):
    anim=at(doc['animations'],index)
    nodes=doc['nodes']
    names={node_name(b):b for b in range(33)}
    ids={};parents={}
    require(len(nodes)<=4096 and 1<=len(anim['channels'])<=132,'Quantidade de nós ou trilhas inválida.')
    for i,node in enumerate(nodes):
        for child in node.get('children',[]):
            at(nodes,child)
            require(child not in parents,'Um nó tem mais de um pai.')
            parents[child]=i
        if node.get('name') in names:
            b=names[node['name']]
            require(b not in ids.values(),'Nome de osso repetido.')
            ids[i]=b
    require(set(BONES)<=set(ids.values()),'Use o esqueleto CDMF_00…32 exportado pela Gallery.')
    for i,b in ids.items():
        if b not in BONES:continue
        require((b==0 and i not in parents) or ids.get(parents.get(i))==hr.RIG[b],'Hierarquia incompatível em '+node_name(b))
        node=nodes[i]
        require('matrix' not in node and np.allclose(node.get('scale',[1]*3),[1]*3,atol=1e-5),'Aplique a escala e use TRS local.')
        pos=np.array(node.get('translation',[0]*3),float)
        require(pos.shape==(3,) and (b==1 or np.allclose(pos*AXIS*UNIT,rest()[b,3,:3],atol=.05)),'Comprimento ou posição incompatível em '+node_name(b))
    curves={};end=0.
    for c in anim['channels']:
        target=c['target'];b=ids.get(target['node']);path=target['path']
        require(b in BONES and path in ('rotation','translation','scale'),'Canal externo incompatível. Anime rotações e a posição de CDMF_01.')
        s=at(anim['samplers'],c['sampler'])
        mode=s.get('interpolation','LINEAR')
        require(mode in ('LINEAR','STEP'),'Exporte com amostragem linear ou por passos.')
        t=read_values(doc,data,s['input'],1)[:,0]
        v=read_values(doc,data,s['output'],4 if path=='rotation' else 3)
        require(len(t)==len(v) and t[0]>=0 and np.all(np.diff(t)>0) and t[-1]<=10.000001,'Tempos inválidos. Use até 10 segundos.')
        if path=='scale' or (path=='translation' and b!=1):
            fixed=[1,1,1] if path=='scale' else rest()[b,3,:3]*AXIS/UNIT
            require(np.allclose(v,fixed,atol=1e-5),'Só o quadril CDMF_01 aceita deslocamento. Mantenha a escala unitária.')
            continue
        require((b,path) not in curves,'Canal duplicado em '+node_name(b))
        curves[b,path]=(t,v,mode)
        end=max(end,t[-1])
    n=round(end*60)
    require(5<=n<=600,'A animação deve durar de 5 a 600 quadros a 60 Hz.')
    samples=np.arange(n+1)/60
    def sample(b,path,default):
        rot=path=='rotation'
        t,v,mode=curves.get((b,path),([0],np.array([default],float),'STEP'))
        require(v.shape==(len(t),4 if rot else 3) and np.isfinite(v).all(),'Vetor inválido.')
        if rot:require(np.allclose(np.linalg.norm(v,axis=1),1,atol=.001),'Quaternion não unitário.')
        times=np.clip(samples,t[0],t[-1])
        if mode=='STEP' or len(t)==1:return v[np.searchsorted(t,times+1e-7,side='right')-1]
        if rot:return Slerp(t,R.from_quat(v))(times).as_quat()
        return np.stack([np.interp(times,t,col) for col in v.T],axis=1)
    def grid(v):
        if np.allclose(v,v[0],atol=1e-8,rtol=0):v=v[:1]
        return {str(j):row.tolist() for j,row in enumerate(v)}
    result={'duracao':n,'rotacoes':{}}
    for i,b in ids.items():
        if b not in BONES:continue
        q=sample(b,'rotation',nodes[i].get('rotation',[0,0,0,1]))*QUAT
        result['rotacoes'][str(b)]=grid(q)
        if b==1:
            shift=sample(b,'translation',nodes[i].get('translation',[0,0,0]))*AXIS*UNIT-rest()[1,3,:3]
            require(np.max(np.abs(shift))<=600.001,'Deslocamento do quadril excede 600 unidades.')
            result['quadril']=grid(np.clip(shift,-600,600))
    return result

def load(path,index=0):
    try:return convert(*document(Path(path)),index)
    except (KeyError,IndexError,TypeError,AttributeError,struct.error,OverflowError,RecursionError) as e:
        raise ValueError('Estrutura glTF inválida ou incompleta.') from e
