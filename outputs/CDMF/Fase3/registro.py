"""Compile named CDMF command graphs into the native action index and motion archive."""
import json,struct,zipfile,sys,re,csv
from pathlib import Path
from build import HERE,ROOT,FEATURE
from viewer import entries,header,tracks,scan,motion,require,hr,check,DATA,original,VERSION
from preparar_ik import bake
PACK='CDMF - Comandos de Hector 1.15.0.zip'
def dar(records):
    b=bytearray(32+16*len(records))
    for j,(k,c,p) in enumerate(records):
        b.extend(bytes(-len(b)%128))
        at=32+16*j
        struct.pack_into('<4I',b,at,k,c,len(b)-at,len(p))
        b.extend(p)
    b.extend(bytes(-len(b)%2048))
    struct.pack_into('<6I',b,0,0x82734927,0,len(b),0,len(records),32)
    require(list(entries(b))==records)
    return bytes(b)
def fnv(data):
    h=2166136261
    for x in data:h=((h^x)*16777619)&0xffffffff
    return h
def render_clip(idx,clip,keys):
    require(clip in idx and clip.startswith('playhector/'),'Selecione um clipe de playhector')
    require(isinstance(keys,dict),'Chaves inválidas')
    p=motion(idx,clip,{clip:{'keys':keys}})
    p=bake(original(clip),p)
    duration,rig,_=header(p)
    require(rig==hr.RIG and 5<=duration<=600 and list(tracks(p)),'Clipe incompatível')
    return p
def compile_graph(graph,idx=None):
    require(isinstance(graph,list) and 1<=len(graph)<=128,'O catálogo comporta de 1 a 128 comandos.')
    byname={}
    for item in graph:
        name=item['id']
        require(re.fullmatch('[a-z0-9_-]+:[a-z0-9_-]+',name) and len(name)<=31 and name not in byname,'ID inválido ou repetido '+name)
        require(set(item)<={'id','pai','botao','janela','clipe','chaves','autoral'},'Campo desconhecido em '+name)
        byname[name]=item
    ordered={}
    while len(ordered)!=len(graph):
        ready=sorted(k for k,v in byname.items() if k not in ordered and ('pai' not in v or v['pai'] in ordered))
        require(ready,'Ciclo ou pai ausente na cadeia')
        for k in ready:ordered[k]=len(ordered)
    if idx is None:idx=scan()['clips']
    rows=bytearray()
    files=[];mapping=[]
    windows={}
    for name,i in ordered.items():
        item=byname[name]
        key=item['botao']
        require(key in ('X','Y'),'Botão inválido')
        parent=ordered[item['pai']] if 'pai' in item else 65535
        if parent==65535:
            require('janela' not in item,'Uma raiz usa RT e o botão em guarda')
            a=b=0
        else:
            a,b=item['janela']
            require(type(a)==type(b)==int and 1<=a<=b<mapping[parent]['duracao'],'Janela fora do movimento pai')
        used=windows.setdefault((parent,key),[])
        require(all(b<l or a>h for l,h in used),'Comando ambíguo '+name)
        used.append((a,b))
        clip=item['clipe']
        if 'autoral' in item:
            import autoral
            require(clip==autoral.MODEL_KEY,'A criação livre exige o modelo de Hector.')
            p=autoral.render(item['autoral'],item.get('chaves',{}))
            clip='Hector / autoral'
        else:p=render_clip(idx,clip,item.get('chaves',{}))
        duration=header(p)[0]
        ident=0x3e00+i
        files.append((ident,18,p))
        rows.extend(struct.pack('<8I32s',ident,duration,parent,1 if key=='X' else 2,a,b,0,0,name.encode('ascii')))
        mapping.append(dict(nome=name,acao=f'0x{0x158+i:03X}',movimento=f'0x{ident:04X}',origem=clip,duracao=duration,pai=item.get('pai','guarda'),botao=key,inicio=a,fim=b))
    data=dar(files)
    require(len(data)<=8*1024**2,'O DAR de movimentos excede 8 MiB.')
    payload=struct.pack('<8I',0x334b4943,1,len(files),64,len(data),fnv(data),fnv(rows),0x158)+rows
    return {'assets/data/act-index.dar':dar([(1,0x43444143,payload)]),'assets/data/movcdmf.dar':data},mapping
def package(graph,dest):
    check()
    files,mapping=compile_graph(graph)
    info=dict(name='CDMF - Comandos de Hector',game_version=VERSION,requires_cdmf_api=1,requires_cdmf_features=[FEATURE])
    tmp=dest.with_suffix('.partial')
    with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('mod.json',json.dumps(info))
        for k,v in files.items():z.writestr(k,v)
    with zipfile.ZipFile(tmp) as z:require(z.testzip() is None)
    tmp.replace(dest)
    with dest.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
        out=csv.DictWriter(f,mapping[0].keys(),delimiter=';')
        out.writeheader()
        out.writerows(mapping)
    print(len(mapping),dest)
if __name__=='__main__':
    if len(sys.argv)<2: raise SystemExit('Informe o arquivo JSON de comandos.')
    sources=[Path(p) for p in sys.argv[1:]]
    graph=sum([json.loads(path.read_text('utf-8-sig')) for path in sources],[])
    package(graph,HERE/('Meus comandos.zip' if len(sys.argv)>1 else PACK))
