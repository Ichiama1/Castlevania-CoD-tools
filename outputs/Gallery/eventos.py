"""Frame events bound to a verified CDMF action catalog."""
from pathlib import Path
import struct
from library import require
from registro import dar,fnv
HERE=Path(__file__).resolve().parents[1]/'CDMF/Fase7'
CORE=HERE/'CDMF - Eventos 1.15.0.zip'
DIGEST='c3b314c048fec518dbbf04ecc53371eecd2bce86042907279ac3d3ef9e749f40'
FEATURE='timeline-v1'
INDEX='assets/data/evt-index.dar'
MAGIC=0x37545645
KINDS=('contato','efeito','marco','som')
ROW=struct.Struct('<6IiI')
LOG=struct.Struct('<9I')
def integer(v,lo,hi,name):
    require(type(v)==int and lo<=v<=hi,f'{name} deve estar entre {lo} e {hi}.')
    return v
def events(spec,duration):
    items=spec.get('eventos',[])
    require(isinstance(items,list) and len(items)<=10,'Use até 10 eventos por comando.')
    rows=[]
    for item in items:
        require(isinstance(item,dict) and item.get('tipo') in KINDS,'Tipo de evento inválido.')
        kind=KINDS.index(item['tipo'])+1
        keys=({'fim','dano','raio','frente'},{'forca','frente'},{'codigo'},{'som'})[kind-1]
        require(set(item)==keys|{'tipo','quadro'},'Campos inválidos em '+item['tipo'])
        a=integer(item['quadro'],2 if kind==1 else 1,duration-2,'Quadro')
        b=integer(item.get('fim',a),a,duration-2,'Fim')
        field=('dano','forca','codigo','som')[kind-1]
        value=integer(item[field],int(kind<=2),(500,3,65535,1)[kind-1],field)
        radius=integer(item['raio'],10,500,'Raio') if kind==1 else 0
        forward=integer(item.get('frente',0),-500,500,'Avanço')
        rows.append((kind,a,b,value,radius,forward))
    rows.sort(key=lambda r:(r[1],r[0]))
    require(len({r[:2] for r in rows})==len(rows),'Dois eventos do mesmo tipo no mesmo quadro.')
    prev=-1
    for kind,a,b,*_ in rows:
        if kind==1:
            require(a>prev+2,'Deixe dois quadros livres entre janelas de contato.')
            prev=b
    return rows
def compile_events(plan,commands,files):
    raw=[]
    for r in commands:
        entry=plan['cdmf/'+r['nome']]
        for cue in events(entry,r['duracao']):
            raw.append(ROW.pack(int(r['movimento'],16),*cue,0))
    if not raw:return False
    require(len(raw)<=1024,'Use até 1024 eventos por catálogo.')
    data=b''.join(raw)
    files[INDEX]=dar([(1,MAGIC,struct.pack('<8I',MAGIC,1,len(raw),ROW.size,fnv(data),fnv(files['assets/data/act-index.dar']),0,0)+data)])
    return True

def report(folder):
    path=folder/'cdmf-events.bin'
    if not path.is_file():return []
    started=folder/'.game-pid'
    if started.is_file() and path.stat().st_mtime_ns<started.stat().st_mtime_ns:return []
    with path.open('rb') as f:
        count=f.seek(0,2)//LOG.size
        f.seek(max(0,count-14)*LOG.size)
        data=f.read(min(14,count)*LOG.size)
    lines=[]
    for magic,seq,kind,motion,t,a,b,c,d in LOG.iter_unpack(data[:len(data)//LOG.size*LOG.size]):
        if magic!=MAGIC:continue
        desc={1:f'{a} eventos carregados',2:'Início do comando',9:'Catálogo ausente ou inválido',
              11:f'Contato a {a}% com raio {b}',12:f'Impacto no piso de força {a}' if d else 'Falha no efeito',
              13:f'Marco {a}',14:f'Som {a} programado',20:f'Esfera de raio {a}',21:f'Dano base {c} → {d}'}.get(kind)
        if desc:lines.append((f'{motion:04X}   •   Q{t:03}   ' if motion else '')+desc)
    return lines
