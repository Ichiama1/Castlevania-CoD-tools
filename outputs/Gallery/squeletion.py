"""Castlevania Squeletion Got New Bones • humanoid motion transfer for CDMF."""
import os,re,subprocess,tempfile,json,shutil,unicodedata
from pathlib import Path
import numpy as np
from scipy.spatial.transform import Rotation
from autoral import MODEL_KEY,rest,hr,require,render
from viewer import geometry
TITLE='Castlevania Squeletion Got New Bones'
BASE=Path(__file__).resolve().parents[1]/'Squeletion'
LABELS={1:'Quadril',2:'Coluna',4:'Tórax',11:'Pescoço',19:'Cabeça'}
ALIASES={1:'hips pelvis hip quadril basin waist lowerbody',2:'spine spine01 spine1 lowerback abdomen lowerchest',
         4:'upperchest chest spine4 spine3 spine03 spine2 spine02 spine1 thorax upperback',
         11:'neck neck1 neck01 neckbase',19:'head cabeca head1'}
for side,ids in [('D',(9,18,23,27,5,16,21,25)),('E',(14,20,24,28,8,17,22,26))]:
    long,short=('right','r') if side=='D' else ('left','l')
    for b,aliases in zip(ids,('shoulder clavicle collar clav','upperarm arm uparm humerus','forearm lowerarm elbow loarm radius',
                             'hand wrist','upleg upperleg thigh femur hip','leg lowerleg shin calf knee','foot ankle','toebase toe ball toe0')):
        LABELS[b]=hr.NAMES[b]
        ALIASES[b]=' '.join(x for token in aliases.split() for x in (long+token,short+token,token+short,token+long))

def simplify(s):
    s=unicodedata.normalize('NFKD',s.split(':')[-1].split('|')[-1].lower())
    s=re.sub('[^a-z0-9]','',s)
    return re.sub(r'^(?:mixamorig[0-9]*|bip0*[0-9]*|armature|def|bip|jnt|bip01)','',s)

def automatic(names):
    clean=[simplify(s) for s in names]
    links={}
    # Blender's Rigify deform chain numbers the pelvis as spine.
    rigify='spine006' in clean and 'spine' in clean
    spine={1:'spine',2:'spine001',4:'spine003',11:'spine004',19:'spine006'}
    for b in LABELS:
        for alias in (spine.get(b,ALIASES[b]) if rigify else ALIASES[b]).split():
            matches=[n for n,a in zip(names,clean) if a==alias and n not in links.values()]
            if len(matches)==1:
                links[b]=matches[0];break
    return links

def blender():
    installed=Path(os.environ.get('ProgramFiles','C:/Program Files'))/'Blender Foundation'
    binaries=sorted(installed.glob('Blender */blender.exe'),reverse=True)
    binary=os.environ.get('SGNB_BLENDER') or (binaries[0] if binaries else shutil.which('blender'))
    require(binary and Path(binary).is_file(),'Blender ausente. Configure SGNB_BLENDER com o caminho do executável.')
    return str(binary)

class ImportJob:
    """Run Blender in a private folder. Tk can poll without sharing widgets with a worker."""
    def __init__(self,path,rig=0,clip=0):
        path=Path(path).resolve(strict=True)
        require(path.suffix.lower() in ('.fbx','.bvh','.glb','.gltf') and path.is_file(),'Escolha FBX, BVH, GLB ou glTF.')
        require(0<path.stat().st_size<=128*1024*1024,'Use um arquivo de até 128 MiB.')
        binary=blender()
        self.tmp=tempfile.TemporaryDirectory(prefix='SGNB-')
        self.output=Path(self.tmp.name)/'pose.json'
        self.log=self.output.with_suffix('.log')
        cmd=[binary,'--background','--factory-startup','--disable-autoexec','--offline-mode','--python-exit-code','1',
             '--python',str(BASE/'ponte.py'),'--',str(path),str(self.output),str(rig),str(clip)]
        try:
            with self.log.open('wb') as f:
                self.process=subprocess.Popen(cmd,cwd=self.tmp.name,stdout=f,stderr=subprocess.STDOUT,
                                              creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        except Exception:
            self.tmp.cleanup()
            raise
    def close(self):
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self.tmp.cleanup()
    def result(self):
        try:
            self.process.wait(timeout=150)
            require(self.output.is_file(),'Falha do Blender. '+self.log.read_text('utf8','replace')[-450:])
            data=json.loads(self.output.read_bytes())
            require('erro' not in data and self.process.returncode==0,data.get('erro','Falha ao importar no Blender.'))
            return data
        except subprocess.TimeoutExpired:raise ValueError('O Blender excedeu 150 segundos. Reduza a cena ao esqueleto animado.')
        finally:self.close()

def extract(path,rig=0,clip=0):
    return ImportJob(path,rig,clip).result()

def unit(a):
    d=np.linalg.norm(a,axis=-1,keepdims=True)
    require(np.all(d>1e-7),'Articulações coincidentes. Revise o mapa de ossos.')
    return a/d

def basis(points,links):
    # Body coordinates survive arbitrary file axes, mirrored conventions and scales.
    origin=points[links[1]]
    down=unit(origin-points[links[19]])
    left=points[links[20]]-points[links[18]]
    left=unit(left-down*(left@down))
    front=np.cross(down,left)
    feet=[points[links[t]]-points[links[f]] for f,t in ((21,25),(22,26)) if f in links and t in links]
    if feet and np.mean(feet,axis=0)@front<0:front=-front
    return np.stack((left,down,front))

def align(v,w):
    v,w=unit(v),unit(w)
    axis=np.cross(v,w)
    sine=np.linalg.norm(axis,axis=1)
    angle=np.arctan2(sine,(v*w).sum(1))
    axis/=np.maximum(sine[:,None],1e-10)
    opposite=(sine<1e-10)&(angle>1)
    if opposite.any():
        a=v[opposite]
        axis[opposite]=unit(np.cross(a,np.eye(3)[np.argmin(abs(a),axis=1)]))
    return Rotation.from_rotvec(axis*angle[:,None]).as_matrix()

def validate_map(data,mapping):
    require(set(mapping)<=set(LABELS) and set(mapping.values())<=set(data['names']),'Mapa incompatível com a armadura.')
    missing=[LABELS[b] for b in (1,19,18,20) if b not in mapping]
    require(not missing,'Associe os campos obrigatórios • '+', '.join(missing))
    require(len(set(mapping.values()))==len(mapping),'Um mesmo osso está associado a dois destinos.')
    links={b:data['names'].index(name) for b,name in mapping.items()}
    for b,i in links.items():
        p=hr.RIG[b]
        while p!=255 and p not in links:p=hr.RIG[p]
        if p==255:continue
        ancestor=data['parents'][i]
        for _ in data['names']:
            if ancestor in (-1,links[p]):break
            ancestor=data['parents'][ancestor]
        require(ancestor==links[p],f'{LABELS[b]} deve descender de {LABELS[p]}. Revise o mapa.')
    return links

def retarget(data,mapping=None,travel=True,reverse=False):
    if mapping is None:mapping=automatic(data['names'])
    links=validate_map(data,mapping)
    bind=np.array(data['bind'],float)
    f=np.array(data['frames'],float)
    require(f.ndim==3 and f.shape[1:]==bind.shape==(len(data['names']),7) and 6<=len(f)<=601 and
            np.isfinite(f).all() and np.isfinite(bind).all(),'Amostras de movimento inválidas.')
    native=geometry('playhector',0xa18)[0]
    restpos=native[:,3,:3]
    src=bind[:,:3]
    axes=basis(src,links)
    if reverse:axes[2]*=-1
    scale=np.linalg.norm(restpos[19]-restpos[1])/np.linalg.norm(src[links[19]]-src[links[1]])
    # The original target reference is expressed in Xbox row vectors.
    # Use columns for world transfer and convert to local quaternions for CDMF.
    result={'duracao':len(f)-1,'rotacoes':{}}
    def samples(v):
        if np.max(np.abs(v-v[0]))<1e-6:v=v[:1]
        return {str(i):row.tolist() for i,row in enumerate(v)}
    hips=f[:,links[1],:3]
    shift=(hips-hips[0])@axes.T*scale
    if not travel:shift[:,[0,2]]=0
    require(np.max(abs(shift))<=600,'Quadril fora de ±600. Desative o deslocamento horizontal ou reduza o percurso.')
    result['quadril']=samples(shift)
    world={255:np.broadcast_to(np.eye(3),(len(f),3,3))}
    # Solve each limb direction from joint positions, even when the imported
    # FBX rest pose is its first keyed pose. Keep twist from world rotations.
    next_joint={18:23,23:27,20:24,24:28,5:16,16:21,8:17,17:22}
    correction={}
    for b,p in enumerate(hr.RIG):
        parent=world[p]
        if b not in links:
            world[b]=parent@rest()[b,:3,:3].T
            continue
        i=links[b]
        rot=Rotation.from_quat(f[:,i,3:]).as_matrix()
        ref=Rotation.from_quat(bind[i,3:]).as_matrix()
        delta=axes@rot@ref.T@axes.T
        goal=delta@native[b,:3,:3].T
        end=next_joint.get(b)
        if end in links:
            current=delta@(restpos[end]-restpos[b])
            desired=(f[:,links[end],:3]-f[:,i,:3])@axes.T
            if b in (16,17,23,24):
                # A straight source has no bend plane. Use the target's natural
                # joint bend for those frames so the game IK retains a guide.
                upper=unit(parent@rest()[b,3,:3])
                straight=(upper*unit(desired)).sum(1)>np.cos(np.deg2rad(1.0))
                natural=parent@rest()[b,:3,:3].T@rest()[end,3,:3]
                desired[straight]=natural[straight]
            offset=align(current,desired)
            correction[b]=offset
            goal=offset@goal
        elif p in correction:
            correction[b]=correction[p]
            goal=correction[p]@goal
        world[b]=goal
        q=Rotation.from_matrix(parent.transpose(0,2,1)@goal).as_quat()
        q[1:]*=np.cumprod(np.where((q[1:]*q[:-1]).sum(1)<0,-1,1))[:,None]
        result['rotacoes'][str(b)]=samples(q)
    render(result,{})
    return result
