"""Rebuild the two local CDMF content packs from the original manager library."""
from ik import *
from viewer import check,mm,entries,repack,VERSION,WORK,OLD,BASE,EXE,hashlib,json,zipfile
import csv
PACKS={
    'Aurea':('playespadaoriginal.dar',0x3D60,8,15,'663e80d552c7dfac62a463d7b19276bd536db0bc39a777ec43be952d2e4bea6b'),
    'Vigilia':('playvigilia.dar',0x3D80,6,10,'9a07ed4c5f6b3e444c2f47255b75a45de0e7b566ef831d384e075907fb275198')}
MANAGER=OLD/'mod-manager/state'
def filename(label):return OUT/f'{label} - CDMF IK 1.15.0.zip'
def sha(b):return hashlib.sha256(b).hexdigest()
def locate(label):
    lib=json.loads((MANAGER/'library.json').read_text('utf8'))
    mod=next((m for m in lib if m['name']==label+' - Conteúdo CDMF' and m.get('game_version')==VERSION),None)
    require(mod is not None, 'Editor IK opcional. Importe os pacotes de conteúdo compatíveis no Gerenciador antes de usar o editor.')
    files={}
    for item in mod['files']:
        path=item['path']
        data=(MANAGER/'library'/mod['id']/path).read_bytes()
        require(sha(data)==item['hash'])
        files[path]=data
    return files
def validate(p,q,grip,k):
    n=header(p)[0]+1
    require(len(p)==len(q) and header(p)==header(q) and hr.records(q)==hr.CHAINS)
    changed={(c,b) for c,b,t,v,o in tracks(p) if p[o:o+len(t)*8]!=q[o:o+len(t)*8]}
    require(changed=={(16,i) for i in (6,7,12,13,29,30,31,32,grip)}|{(13,i) for i in (16,17,21,22,grip)},str(changed))
    fk=evaluate(p,False)
    old=evaluate(p)
    m=evaluate(q)
    y=soles(m)
    x=m[:,:,3,:3]
    require(np.isfinite(m).all() and np.allclose(np.linalg.det(m[:,:,:3,:3]),1,atol=.002))
    require(np.array_equal(fk[:,1],m[:,1]))
    def gaps(mat):
        pts=mat[:,:,3,:3]
        return lengths(pts[:,[21,22,27,28]]-pts[:,29:33]).max()
    hand=27 if grip==10 else 28
    reach=lengths(x[:,grip]-x[:,hand])
    error=lengths(x[:,[27,28]]-fk[:,[27,28],3,:3]).max()
    print(f'{k:04X}',n,'residual',round(gaps(m),4),'soles',round(y.max(),3),'wrist',round(error,4),'mount',round(reach.min(),2),round(reach.max(),2),flush=True)
    require(gaps(m)<.05 and y.max()<1 and np.max(np.abs(reach-14))<.15)
    if k==0x3d83:
        print('flight',y[[23,25,45,57,58,62]].round(2))
        require(y[45].max()<-450 and np.max(np.abs(y[62]))<1)
    peak=lengths(np.diff(x[:,[16,17]],axis=0)).max()
    print('knee_step',round(peak,2))
    return dict(passo_joelho_max=round(peak,3),clipe=f'0x{k:04X}',amostras=n,residuo_antes=round(gaps(old),4),residuo_depois=round(gaps(m),4),
      penetracao_FK=round(soles(fk).max(),4),penetracao_final=round(y.max(),4),erro_maos=round(error,4),
      distancia_acessorio_min=round(reach.min(),4),distancia_acessorio_max=round(reach.max(),4),sha256=sha(q))

def build():
    check()
    rows=[]
    cfg=json.loads((OUT/'controles.json').read_text('utf8'))
    ids={f'{k:04X}' for name,first,count,grip,h in PACKS.values() for k in range(first,first+count)}
    require(set(cfg)<=ids,'ID de clipe inválido')
    for label,(name,first,count,grip,h) in PACKS.items():
        files=locate(label)
        path='assets/data/'+name
        raw=files[path]
        require(sha(raw)==h,'O pacote de origem mudou')
        edits={}
        for k,kind,p in entries(raw):
            if kind!=18:continue
            spec=cfg.get(f'{k:04X}',{})
            q=convert(p,air_windows=spec.get('voo',[]),grip=grip,offsets=spec.get('ajustes'))
            rows.append(validate(p,q,grip,k))
            edits[k]=q
        require(sorted(edits)==list(range(first,first+count)))
        files[path]=repack(raw,edits)
        require(len(files[path])==len(raw))
        tmp=filename(label).with_suffix('.tmp')
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            z.writestr('mod.json',json.dumps(dict(name=label+' - CDMF IK • Fase 2',description='Controles independentes de Hector. Substitui o pacote de conteúdo '+label+'.',game_version=VERSION,requires_cdmf_api=1),ensure_ascii=False))
            for key,data in files.items():z.writestr(key,data)
        with zipfile.ZipFile(tmp) as z:require(z.testzip() is None and all(z.read(key)==data for key,data in files.items()))
        tmp.replace(filename(label))
    with (OUT/'Conversao.csv').open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,rows[0].keys(),delimiter=';')
        w.writeheader()
        w.writerows(rows)
    print('OK',len(rows),sum(r['amostras'] for r in rows))
if __name__=='__main__':build()
