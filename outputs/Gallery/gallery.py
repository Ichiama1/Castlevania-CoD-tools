"""Castlevania Animation Gallery • interface local."""
import tkinter as tk
from tkinter import ttk, filedialog as fd, messagebox as msg, simpledialog
from PIL import ImageTk
from viewer import *
import copy, time, threading, queue, traceback, csv
import integracao as cdmf

TITLE="Castlevania Animation Gallery"
BG="#10131b"; P="#1a202c"; DARK="#121722"; EDGE="#313b4d"; FG="#eef0f5"; DIM="#a6b4c9"; GOLD="#edc480"; MINT="#65dac9"
LABELS={'playhector/0A43':'Repouso','playhector/3BD5':'Corrida','playhector/0A41':'Salto · subida','playhector/0A3E':'Salto · ar','playhector/0A40':'Salto · pouso','playshortsword00/0B63':'Ataque inicial','playshortsword00/2797':'Guarda'}
USER=HERE.parent/"Projetos"
MANAGED=OLD/'mod-manager/state'/VERSION/'modded'
USER.mkdir(exist_ok=True)
DB=USER/"sessao.json"

def save(path,data):
    tmp=path.with_suffix('.partial')
    tmp.write_text(json.dumps(data,indent=2,ensure_ascii=False,allow_nan=False),'utf8')
    tmp.replace(path)

def box(parent,side='top',fill='x',expand=False,color=P,**kw):
    f=tk.Frame(parent,bg=color)
    f.pack(side=side,fill=fill,expand=expand,**kw)
    return f

def label(parent,text='',color=FG,size=10,bold=False,**kw):
    return tk.Label(parent,text=text,fg=color,bg=parent['bg'],anchor='w',font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)

def btn(parent,text,cmd,primary=False):
    return tk.Button(parent,text=text,command=cmd,bg=GOLD if primary else EDGE,fg=BG if primary else FG,
        font=('Segoe UI',10,'bold' if primary else 'normal'),bd=0,padx=10,pady=5,cursor='hand2',activebackground=MINT,activeforeground=BG)

def field(parent,var,**kw):
    return tk.Entry(parent,textvariable=var,relief='flat',bg=DARK,fg=FG,insertbackground=GOLD,font=('Segoe UI',11),
                    highlightthickness=1,highlightbackground=EDGE,highlightcolor=GOLD,**kw)

def combo(parent,values,width=15):
    c=ttk.Combobox(parent,values=values,state='readonly',width=width,font=('Segoe UI',10))
    if values:c.current(0)
    return c

class Gallery:
    def __init__(self,root):
        self.root=root
        root.title(TITLE)
        root.configure(bg=BG)
        root.geometry(f'{min(root.winfo_screenwidth()-45,1340)}x{min(root.winfo_screenheight()-85,822)}')
        root.minsize(1070,640)
        root.report_callback_exception=self.error
        self.status=tk.StringVar(value='Lendo os arquivos DAR da edição americana…')
        bar=box(root,'bottom',color=BG)
        self.manage=btn(bar,'Comandos CDMF',self.commands)
        self.manage.pack(side='right',padx=(5,12))
        self.foes=btn(bar,'Inimigos e chefes',self.opponents)
        self.foes.pack(side='right',padx=(5,0))
        self.world=btn(bar,'Objetos e Devils',self.world_panel)
        self.world.pack(side='right',padx=(5,0))
        self.create=btn(bar,'+ Criar comando',lambda:self.commands(True))
        self.create.pack(side='right')
        self.event_btn=btn(bar,'Eventos',self.edit_events)
        self.event_btn.pack(side='right',padx=5)
        self.studio_btn=btn(bar,'Criar / importar',self.studio,True)
        self.studio_btn.pack(side='right',padx=(0,3))
        label(bar,textvariable=self.status,color=MINT,size=10).pack(side='left',padx=18,pady=7)
        root.update()
        style=ttk.Style()
        style.theme_use('clam')
        style.configure('.',background=P,foreground=FG,bordercolor=EDGE,lightcolor=EDGE,darkcolor=EDGE,arrowcolor=FG)
        style.configure('Treeview',background=DARK,fieldbackground=DARK,rowheight=28,font=('Segoe UI',10),borderwidth=0)
        style.configure('Treeview.Heading',background=EDGE,foreground=DIM,font=('Segoe UI',9,'bold'),padding=5)
        style.map('Treeview',background=[('selected','#365365')],foreground=[('selected','white')])
        style.map('TCombobox',fieldbackground=[('readonly',DARK)],foreground=[('readonly',FG)],selectbackground=[('readonly',DARK)],selectforeground=[('readonly',FG)])
        style.configure('TCombobox',padding=5)
        root.option_add('*TCombobox*Listbox.background',DARK)
        root.option_add('*TCombobox*Listbox.foreground',FG)
        self.data=scan(lambda p:(self.status.set(f'Indexando os DARs… {p:.0%}'),root.update()))
        self.idx=self.data['clips']
        self.by_id=defaultdict(list)
        for k in self.idx:self.by_id[k.split('/')[1]].append(k)
        self.key='playhector/0A43'
        self.view=None
        self.time=0
        self.last=time.monotonic()
        self.playing=True
        self.undo=[]
        self.recent=[]
        self.opened=set()
        self.filepos=0
        self.source=None
        self.proc=None
        self.events=queue.Queue()
        self.busy=False
        state=json.loads(DB.read_text('utf8')) if DB.exists() else {}
        self.names=state.get('names',{})
        self.plan=state.get('plan',{})
        self.rows,self.payloads=cdmf.preview(self.plan,self.idx)
        self.log_profile=MANAGED if '--gerenciador' in sys.argv else PROFILE
        self.managed_session=None
        self.live_ids={}
        self.make_ui()
        self.refresh()
        self.select(self.key)
        self.loop()
        self.monitor()

    def error(self,exc,val,tb):
        (WORK/'gallery-error.log').write_text(''.join(traceback.format_exception(exc,val,tb)),'utf8')
        msg.showerror(TITLE,str(val) or exc.__name__)

    def make_ui(self):
        top=box(self.root,color=BG,padx=16,pady=12)
        label(top,TITLE,GOLD,17,True).pack(side='left')
        label(top,'  /  1.15.0   US',DIM,9).pack(side='left',padx=6)
        self.launch=btn(top,'Jogar e identificar',self.start,True)
        self.launch.pack(side='right',padx=2)
        for name,action in [('Exportar mod ZIP',self.export),('Salvar projeto',self.save_project),('Abrir projeto',self.load_project)]:
            btn(top,name,action).pack(side='right',padx=4)
        body=box(self.root,fill='both',expand=True,color=BG,padx=12)
        left=box(body,'left','y',padx=(0,8))
        right=box(body,'right','y',padx=(8,0))
        mid=box(body,fill='both',expand=True,color=DARK)
        head=box(left,padx=12,pady=10)
        label(head,'CATÁLOGO',GOLD,10,True).pack(side='left')
        self.count=label(head,'',DIM,9)
        self.count.pack(side='right')
        self.search=tk.StringVar()
        label(left,'Buscar por nome, arquivo ou ID',DIM,9).pack(anchor='w',padx=12)
        field(left,self.search).pack(fill='x',padx=12,pady=(3,7),ipady=4)
        self.search.trace_add('write',lambda *a:self.refresh())
        row=box(left,padx=12,pady=(0,9))
        self.cat=combo(row,['Todas as categorias','Comandos CDMF','Variantes de IA','Sem vínculo nativo','Variantes de objetos','Variantes de Devils']+sorted(set(map(category,self.idx))),18)
        self.cat.pack(side='left',fill='x',expand=True)
        self.cat.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        btn(row,'Limpar',self.clear).pack(side='right',padx=(6,0))
        row=box(left,padx=10,pady=(0,8))
        self.filter=combo(row,['Todos os movimentos','Compatíveis com a origem','Modificados','Detectados no jogo','Arquivos abertos pelo jogo','Destinos de variantes'])
        self.filter.pack(fill='x')
        self.filter.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        row=box(left,fill='both',expand=True)
        self.tree=ttk.Treeview(row,show='headings',columns=('id','file','frames'),selectmode='browse',height=8)
        for id,title,w in [('id','ID',69),('file','Arquivo / nome',190),('frames','Ticks',51)]:
            self.tree.heading(id,text=title)
            self.tree.column(id,width=w,anchor='w' if id=='file' else 'center',stretch=id=='file')
        self.tree.tag_configure('edit',foreground=MINT)
        sb=ttk.Scrollbar(row,command=self.tree.yview)
        sb.pack(side='right',fill='y')
        self.tree.config(yscrollcommand=sb.set)
        self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.clicked)
        row=box(left,pady=10,padx=10)
        btn(row,'Dar nome',self.rename).pack(side='left')
        btn(row,'Exportar catálogo CSV',self.csv).pack(side='right')
        row=box(mid,padx=15,pady=(12,3),color=DARK)
        self.title=label(row,'',FG,15,True)
        self.title.pack(anchor='w')
        self.detail=label(row,'',DIM,9)
        self.detail.pack(anchor='w')
        bottom=box(mid,'bottom',pady=8,padx=12,color=DARK)
        self.stamp=label(bottom,'',GOLD,10,True)
        self.stamp.pack(anchor='w')
        self.timeline=tk.Scale(bottom,from_=0,to=119,orient='horizontal',showvalue=False,bg=DARK,fg=FG,troughcolor=EDGE,
                               activebackground=GOLD,highlightthickness=0,bd=0,width=12,sliderlength=16,resolution=1)
        self.timeline.pack(fill='x',pady=6)
        self.timeline.bind('<ButtonPress-1>',lambda e:self.setplay(False))
        self.timeline.bind('<ButtonRelease-1>',lambda e:self.seek())
        self.timeline.bind('<B1-Motion>',lambda e:self.root.after_idle(self.seek))
        row=box(bottom,color=DARK)
        self.toggle=btn(row,'Pausar',lambda:self.setplay(not self.playing),True)
        self.toggle.pack(side='left')
        for t,n in [('−1',-1),('+1',1)]:btn(row,t,lambda n=n:self.step(n)).pack(side='left',padx=(4,0))
        self.speed=combo(row,['0.25×','0.5×','1×','1.5×','2×'],5)
        self.speed.current(2);self.speed.pack(side='left',padx=6)
        self.skel=tk.BooleanVar()
        tk.Checkbutton(row,text='Ossos',variable=self.skel,bg=DARK,fg=FG,selectcolor=EDGE,activebackground=DARK,activeforeground=GOLD,command=self.redraw).pack(side='left')
        self.show_ik=tk.BooleanVar(value=True)
        self.ikbox=tk.Checkbutton(row,text='IK',variable=self.show_ik,bg=DARK,fg=GOLD,selectcolor=EDGE,activebackground=DARK,activeforeground=GOLD,command=self.redraw)
        self.ikbox.pack(side='left')
        btn(row,'Centrar',self.center).pack(side='right')
        btn(row,'Atlas',lambda:subprocess.Popen([sys.executable,'-B',str(HERE.parent/'CDMF/atlas.py')])).pack(side='right',padx=4)
        btn(row,'Editor IK',lambda:subprocess.Popen([sys.executable,'-B',str(HERE.parent/'CDMF/Fase2/editor.py')])).pack(side='right')
        self.rigline=label(bottom,'',DIM,9)
        self.rigline.pack(anchor='w',pady=(4,0))
        label(bottom,'Arraste para girar  •  Use a roda para zoom  •  Clique em um osso para editar',DIM,9).pack(anchor='w',pady=(7,0))
        self.canvas=tk.Canvas(mid,bg=DARK,bd=0,highlightthickness=0,width=300,height=250)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self.redraw())
        self.canvas.bind('<ButtonPress-1>',self.mouse)
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<ButtonRelease-1>',self.pick)
        self.canvas.bind('<MouseWheel>',self.zoom)
        self.right_panel(right)

    def right_panel(self,r):
        area=box(r,padx=12,pady=(9,5))
        label(area,'TROCAR MOVIMENTO',GOLD,10,True).pack(anchor='w')
        self.src=label(area,'1. Selecione uma animação de origem',DIM,9,width=39)
        self.src.pack(anchor='w',pady=5)
        row=box(area)
        btn(row,'Usar como origem',self.copy).pack(side='left')
        btn(row,'Aplicar aqui',lambda:self.paste(False)).pack(side='right')
        btn(area,'Inverter origem e destino',lambda:self.paste(True)).pack(fill='x',pady=(5,0))
        area=box(r,padx=12,pady=6)
        label(area,'EDITAR ROTAÇÃO LOCAL',GOLD,10,True).pack(anchor='w')
        self.bone=combo(area,[])
        self.bone.pack(fill='x',pady=(6,4))
        self.bone.bind('<<ComboboxSelected>>',lambda e:self.setplay(False))
        self.keyinfo=label(area,'',DIM,9,width=39)
        self.keyinfo.pack(anchor='w')
        row=box(area,pady=6)
        self.xyz=[]
        for axis in 'XYZ':
            label(row,axis,DIM,10,True).pack(side='left',padx=3)
            x=tk.StringVar(value='0')
            self.xyz.append(x)
            tk.Spinbox(row,from_=-360,to=360,width=5,textvariable=x,bg=DARK,fg=FG,buttonbackground=EDGE,insertbackground=FG,
                       font=('Segoe UI',10),relief='flat').pack(side='left',fill='x',expand=True,ipady=3)
        row=box(area)
        btn(row,'Gravar chave',self.keyframe,True).pack(side='left')
        btn(row,'Excluir chave',lambda:self.keyframe(True)).pack(side='right')
        self.keys=label(area,'',MINT,9,width=38)
        self.keys.pack(anchor='w',pady=(4,0))
        row=box(area,pady=(5,0))
        btn(row,'Salvar variante',self.variant).pack(side='left')
        btn(row,'Usar variante',lambda:self.variant(True)).pack(side='right')
        area=box(r,padx=12,pady=4)
        self.nchanges=label(area,'',GOLD,10,True)
        self.nchanges.pack(anchor='w')
        row=box(area,pady=5)
        btn(row,'Desfazer',self.revert).pack(side='left')
        self.restore_btn=btn(row,'Restaurar este ID',self.restore)
        self.restore_btn.pack(side='right')
        btn(area,'Limpar alterações do projeto',self.reset).pack(fill='x')
        area=box(r,padx=12,pady=8,fill='both',expand=True)
        self.log_title=label(area,'REGISTRO DO JOGO',GOLD,10,True)
        self.log_title.pack(anchor='w')
        label(area,'Clique para abrir o comando ou localizar o ID.',DIM,9).pack(anchor='w',pady=(3,5))
        self.live=tk.Listbox(area,height=3,bg=DARK,fg=MINT,bd=0,highlightthickness=0,font=('Consolas',10),selectbackground=EDGE,exportselection=False)
        self.live.pack(fill='both',expand=True)
        self.live.bind('<<ListboxSelect>>',self.follow)
    def name(self,k):
        if k in self.rows:return self.rows[k]['nome']
        return self.names.get(k,LABELS.get(k,''))

    def commands(self,new=False):
        from painel import Panel
        self.setplay(False)
        self.panel=Panel(self,new)

    def edit_events(self):
        from painel_eventos import Editor
        self.setplay(False)
        self.event_panel=Editor(self)

    def studio(self):
        from estudio import Studio
        self.setplay(False)
        self.studio_panel=Studio(self)

    def opponents(self):
        from painel import Opponents,Origin
        self.setplay(False)
        self.panel=Origin(self) if cdmf.enemy.residual(self.key) else Opponents(self)

    def world_panel(self):
        from painel import Opponents,Origin
        self.setplay(False)
        if cdmf.enemy.group(self.key) in cdmf.enemy.EXTRAS and not cdmf.enemy.mapped(self.key):
            self.panel=Origin(self,world=True)
        else:self.panel=Opponents(self,world=True)

    def variant_category(self,k):
        if k.startswith(cdmf.enemy.OBJECT):return 'Variantes de objetos'
        if k.startswith(cdmf.enemy.DEVIL):return 'Variantes de Devils'
        return 'Variantes de IA'

    def source_key(self,k):
        return self.plan.get(k,{}).get('source',k)

    def spec(self,k):
        raw=self.plan.get(k,{})
        return dict(source=self.source_key(k),**{a:copy.deepcopy(raw[a]) for a in ('keys','chaves_origem','autoral') if a in raw})

    def show_key(self,k):
        self.key=k
        if k.startswith(cdmf.enemy.PREFIXES):self.cat.set(self.variant_category(k))
        else:self.cat.current(1 if k in self.rows else 0)
        self.filter.current(0)
        self.search.set('')
        self.select(k)

    def clear(self):
        self.cat.current(0);self.filter.current(0);self.search.set('')

    def refresh(self):
        terms=self.search.get().lower().replace('0x','').split()
        cat=self.cat.get()
        mode=self.filter.current()
        matches=[]
        seen={x[0] for x in self.recent}
        detected={self.live_ids.get(i) for i in seen}
        for k in (*self.rows,*self.idx):
            file,num=k.split('/')
            row=self.rows.get(k)
            foe=row and 'alvo' in row
            if row:file,num=('en-moves' if foe else 'movcdmf'),row['movimento'][2:]
            if cat=='Sem vínculo nativo':
                if not cdmf.enemy.residual(k):continue
            elif self.cat.current() and (self.variant_category(k) if foe else 'Comandos CDMF' if row else category(file))!=cat:continue
            if mode==1 and (not self.source or self.idx[self.source_key(self.source)][1]!=self.idx[self.source_key(k)][1]):continue
            if mode==2 and k not in self.plan:continue
            if mode==3 and (row['nome'] not in detected if row else num not in seen):continue
            if mode==4 and file not in self.opened:continue
            if mode==5 and not cdmf.enemy.mapped(k):continue
            s=(k+' '+alias(file)+' '+self.name(k)).lower()
            if terms and cdmf.enemy.residual(k):s+=' '+cdmf.enemy.classification(k).lower()
            if row:s+=' '+num.lower()+' '+row['acao'][2:].lower()+' '+file+' '+row.get('tipo','hector').lower()+' '+row['origem'].lower()+' '+row.get('alvo','').lower()
            if not all(t in s for t in terms):continue
            matches.append(k)
        matches.sort(key=lambda k:(k.split('/')[0] not in self.opened ,k not in self.plan,not bool(self.name(k)),not k.startswith('playhector/')))
        self.count.config(text=f'{len(matches):,} de {len(self.idx)+len(self.rows):,}'.replace(',','.'))
        self.tree.delete(*self.tree.get_children())
        for k in matches:
            file,num=k.split('/')
            if k in self.rows:num=self.rows[k]['movimento'][2:]
            f=self.rows[k]['duracao'] if k in self.rows else self.idx[self.plan.get(k,{}).get('source',k)][0]
            self.tree.insert('','end',iid=k,values=('0x'+num,self.name(k) or file,f),tags=('edit',) if k in self.plan else ())
        if self.key in matches:
            self.tree.selection_set(self.key);self.tree.see(self.key)
        elif matches:
            self.tree.selection_set(matches[0]);self.tree.see(matches[0])
        elif not matches:self.status.set('Nenhum resultado. A prévia mantém o último movimento selecionado.')

    def clicked(self,e):
        if self.tree.selection() and self.tree.selection()[0]!=self.key:self.select(self.tree.selection()[0])

    def select(self,k,keep=False):
        old=self.view
        self.key=k
        src=self.plan.get(k,{}).get('source',k)
        row=self.rows.get(k)
        p=self.payloads[k] if row else motion(self.idx,k,self.plan)
        target=row.get('alvo') if row else None
        v=self.view=View(self.data,target or (src if row else k),p)
        self.windows=[(r['inicio'],r['fim'],name) for name,r in self.rows.items()
                      if target and r.get('alvo')==target]
        self.window_views={k:v}
        self.time=min(self.time,v.frames) if keep else 0
        if keep and old:
            v.zoom,v.yaw,v.pitch,v.center=old.zoom,old.yaw,old.pitch,old.center
            if v.center is not None:v.span=old.span
        self.ikbox.configure(state='normal' if v.ik else 'disabled')
        self.rigline.configure(text=('Hector  •  '+str(len(v.ik))+' cadeias IK  /  amarelo = alvo   •   lilás = guia   •   azul = acessório') if v.hector else '')
        name,num=k.split('/')
        if row:name,num=('en-moves' if 'alvo' in row else 'movcdmf'),row['movimento'][2:]
        title=self.name(k) or alias(name) or name
        self.title.config(text=f'{title[:25]}   /   0x{num}',fg=MINT if k in self.plan else FG)
        self.detail.config(text=f'{name}.dar   •   {len(v.rig)} ossos   •   {v.frames} ticks   •   {v.frames/60:.2f} s')
        if row and 'alvo' in row:
            self.detail.config(text=f"{row['tipo']}  •  {row['alvo']}  •  quadros {row['inicio']}–{row['fim']}")
        elif row:
            trigger=('RT + '+row['botao']+' em guarda' if row['pai']=='guarda' else
                     f"{row['pai']} → {row['botao']}  [{row['inicio']}–{row['fim']}]")
            self.detail.config(text=f"Ação {row['acao']}   •   {trigger}   •   {v.frames} quadros")
        count=len(cdmf.enemy.variants(self.plan))
        self.nchanges.config(text=f'PROJETO   /   {len(self.plan)-len(self.rows)} edições   •   {len(self.rows)} extras')
        self.manage.config(text=f'Comandos CDMF  ·  {len(self.rows)-count}')
        world=sum(k.startswith(cdmf.enemy.EXTRAS) for k in self.rows)
        self.world.config(text=f'Objetos e Devils  ·  {world}')
        self.foes.config(text=f'Inimigos e chefes  ·  {count-world}')
        if cdmf.enemy.group(k) in cdmf.enemy.EXTRAS:
            text='Criar variante' if cdmf.enemy.mapped(k) else 'Ver destinos'
            self.world.config(text='Objetos e Devils  ·  '+text)
        if cdmf.enemy.residual(k):
            total=len(cdmf.enemy.destinations(self.idx,k))
            self.detail.config(text=f'{cdmf.enemy.classification(k)}  •  {len(v.rig)} ossos  •  {total} destinos com a mesma hierarquia')
            self.foes.config(text='Escolher destino' if total else 'Ver mapeamento')
        self.restore_btn.config(text='Limpar chaves' if row else 'Restaurar este ID')
        self.create.config(state='normal' if src.startswith('playhector/') and 5<=v.frames<=600 else 'disabled')
        self.timeline.config(to=max(v.frames,1))
        self.timeline.set(self.time)
        previous=self.bone_id()
        self.bone.config(values=[(f'Osso {b}   ·   {hr.NAMES[b]}' if v.hector else f'Osso {b}   ·   {len(ts)} amostras') for b,ts in v.bones.items()])
        self.bone.set('')
        keys=self.plan.get(k,{}).get('keys',{})
        if keep and previous in v.bones:self.bone.current(list(v.bones).index(previous))
        elif keys:self.bone.current(list(v.bones).index(int(next(iter(keys)))))
        elif v.bones:self.bone.current(0)
        self.bone_changed()
        model=f'Modelo {v.model[0]} / 0x{v.model[1]:04X}' if v.mesh else 'Sem malha compatível • prévia parcial'
        if 'autoral' in self.plan.get(k,{}):self.status.set('Hector   •   Movimento autoral')
        else:self.status.set(f'{model}    |    Movimento {src}    |    '+('Modificado' if k in self.plan else 'Original'))
        if cdmf.enemy.residual(k):
            self.status.set('Sem vínculo nativo  •  '+k+'  •  '+model)
        self.last=time.monotonic()

    def redraw(self):
        if not self.view:return
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if min(w,h)<10:return
        t=int(self.time)
        stamp=f'Quadro {t:03d}  /  {self.view.frames}     •     {self.time/60:.2f} s'
        for e in self.plan.get(self.key,{}).get('eventos',[]):
            if e['quadro']<=t<=e.get('fim',e['quadro']):
                stamp+='   •   '+(f"Contato {e['dano']}%" if 'dano' in e else e['tipo'].capitalize())
        v=self.view
        if self.windows:
            active=next((name for a,b,name in self.windows if a<=t<=b),None)
            stamp+='     •     '+('Variante ativa' if active==self.key else self.rows[active]['nome'] if active else 'Original')
            if active not in self.window_views:
                self.window_views[active]=View(self.data,v.key,self.payloads[active] if active else original(v.key))
            v=self.window_views[active]
            v.zoom,v.yaw,v.pitch,v.center=self.view.zoom,self.view.yaw,self.view.pitch,self.view.center
            if v.center is not None:v.span=self.view.span
        self.stamp.config(text=stamp)
        b=self.bone_id()
        v.use_ik=self.show_ik.get()
        im=v.draw(t,w,h,self.skel.get(),b if self.skel.get() or not self.playing else None)
        if v is not self.view:
            self.view.last,self.view.center,self.view.span=v.last,v.center,v.span
        self.image=ImageTk.PhotoImage(im)
        self.canvas.delete('all')
        self.canvas.create_image(0,0,anchor='nw',image=self.image)
        if self.view.mesh is None:
            self.canvas.create_text(w/2,35,text='Sem malha disponível para este movimento',fill=GOLD)
        if b is not None:
            self.keyinfo.config(text=f'Quadro da chave   {self.nearest()}   •   Graus adicionais')

    def setplay(self,flag):
        self.playing=flag
        self.toggle.config(text='Pausar' if flag else 'Reproduzir')
        self.last=time.monotonic()
        if not flag:self.bone_changed()

    def step(self,n):
        self.setplay(False)
        self.timeline.set((int(self.time)+n)%(self.view.frames+1))
        self.seek()

    def seek(self):
        self.time=self.timeline.get()
        self.bone_changed()

    def loop(self):
        now=time.monotonic()
        if self.playing and self.view and self.root.state()!='iconic':
            self.time=(self.time+(now-self.last)*60*float(self.speed.get()[:-1]))%(self.view.frames+1)
            self.timeline.set(int(self.time))
            self.redraw()
        self.last=now
        self.root.after(18 if self.playing else 50,self.loop)

    def mouse(self,e):
        self.anchor=(e.x,e.y,self.view.yaw,self.view.pitch)

    def drag(self,e):
        x,y,a,b=self.anchor
        self.view.yaw=a+(e.x-x)/105
        self.view.pitch=b+(y-e.y)/105
        self.redraw()

    def pick(self,e):
        if self.view.last is None or not self.view.bones or abs(e.x-self.anchor[0])+abs(e.y-self.anchor[1])>5:return
        d=np.linalg.norm(self.view.last[:,:2]-[e.x,e.y],axis=1)
        b=min(self.view.bones,key=lambda i:d[i])
        if d[b]<24:
            self.bone.current(list(self.view.bones).index(b))
            self.setplay(False)

    def zoom(self,e):
        self.view.zoom=max(.15,min(7,self.view.zoom*(1.12 if e.delta>0 else .89)))
        self.redraw()

    def center(self):
        self.view.center=None;self.view.zoom=1
        self.view.yaw=-.4;self.view.pitch=-.1
        self.redraw()

    def bone_id(self):
        return int(self.bone.get().split()[1]) if self.bone.get() else None

    def nearest(self):
        return int(self.time)

    def bone_changed(self):
        b=self.bone_id()
        keys=self.plan.get(self.key,{}).get('keys',{}).get(str(b),{})
        self.keys.config(text='Chaves   '+(', '.join(sorted(keys,key=int)) or '—'))
        if b is None:self.keyinfo.config(text='Sem canal de rotação editável')
        current=keys.get(str(self.nearest()),[0,0,0])
        if keys and 'autoral' in self.plan[self.key] and str(self.nearest()) not in keys:
            times=sorted(map(int,keys))
            current=[round(float(np.interp(self.nearest(),times,col)),4) for col in zip(*(keys[str(t)] for t in times))]
        for x,val in zip(self.xyz,current):
            x.set(str(val))
        self.redraw()

    def keyframe(self,remove=False):
        require(self.bone_id()!=None,'Selecione um osso com canal de rotação.')
        b=str(self.bone_id());frame=str(self.nearest())
        xyz=[float(x.get().replace(',','.')) for x in self.xyz]
        self.setplay(False)
        plan=copy.deepcopy(self.plan)
        spec=plan.setdefault(self.key,{})
        bones=spec.setdefault('keys',{})
        keys=bones.setdefault(b,{})
        if remove:
            require(frame in keys,'Não há chave gravada nessa amostra.')
            del keys[frame]
            if not keys:del bones[b]
            if not bones:del spec['keys']
            if spec.get('source')==self.key:del spec['source']
            if not spec:del plan[self.key]
        else:keys[frame]=xyz
        self.time=int(frame)
        self.commit(plan,True)

    def copy(self):
        self.source=self.key
        self.src.config(text='Origem   '+self.source,fg=MINT)
        self.filter.current(1);self.cat.current(0);self.search.set('')
        self.status.set('Escolha o destino na lista de esqueletos compatíveis e use Aplicar aqui ou Inverter.')

    def paste(self,swap):
        a,b=self.source,self.key
        require(a and a!=b,'Escolha uma origem e um destino diferentes.')
        require(self.idx[self.source_key(a)][1]==self.idx[self.source_key(b)][1],'Hierarquias diferentes. Escolha um destino compatível.')
        plan=copy.deepcopy(self.plan)
        for target,other in [(b,a),(a,b)] if swap else [(b,a)]:
            self.assign(plan,target,self.spec(other))
        self.commit(plan)
        self.status.set('Troca aplicada à prévia. Confira duração, pose e transições antes de exportar.')

    def assign(self,plan,target,spec):
        require('autoral' not in spec or cdmf.is_action(target),'Escolha um comando personalizado de Hector como destino.')
        if target in self.rows:
            binding={k:v for k,v in self.plan[target].items() if k not in ('source','keys','chaves_origem','autoral')}
            plan[target]={**binding,**spec}
        else:
            require('chaves_origem' not in spec,'Para manter as chaves de origem, use uma variante de inimigo.')
            plan[target]=spec
            if plan[target].get('source')==target:
                del plan[target]['source']
                if not plan[target]:del plan[target]

    def commit(self,plan,keep=False,record=True,focus=None):
        for k in cdmf.native(plan):
            require(k in self.idx and isinstance(plan[k],dict) and set(plan[k])<={'source','keys'},'Projeto inválido')
            if self.plan.get(k)!=plan[k]:motion(self.idx,k,plan)
        rows,payloads=cdmf.preview(plan,self.idx)
        if record:self.undo=(self.undo+[self.plan])[-40:]
        self.rows,self.payloads=rows,payloads
        if focus:self.key=focus
        if self.key not in self.idx and self.key not in rows:self.key='playhector/0A43'
        if self.source and self.source not in self.idx and self.source not in rows:
            self.source=None
            self.src.config(text='1. Selecione uma animação de origem',fg=DIM)
        self.plan=plan
        save(DB,dict(plan=self.plan,names=self.names))
        if focus:
            self.show_key(self.key)
            return
        self.refresh()
        self.select(self.key,keep)

    def restore(self):
        if self.key in self.rows:
            plan=copy.deepcopy(self.plan)
            plan[self.key].pop('keys',None)
            return self.commit(plan)
        self.commit({k:v for k,v in self.plan.items() if k!=self.key})

    def reset(self):
        self.clear();self.commit({})

    def revert(self):
        if self.undo:self.commit(self.undo.pop(),record=False)

    def rename(self):
        if self.key.startswith(cdmf.enemy.EXTRAS):return self.world_panel()
        if self.key.startswith(cdmf.enemy.PREFIX):return self.opponents()
        if self.key in self.rows:return self.commands()
        s=simpledialog.askstring(TITLE,'Nome para '+self.key,initialvalue=self.name(self.key))
        if s is not None:
            if s.strip():self.names[self.key]=s.strip()[:60]
            else:self.names.pop(self.key,None)
            save(DB,dict(plan=self.plan,names=self.names))
            self.refresh();self.select(self.key,True)

    def save_project(self):
        p=fd.asksaveasfilename(initialdir=USER,defaultextension='.cag.json',filetypes=[('Projeto da galeria','*.cag.json')])
        if p:save(Path(p),self.plan);self.status.set('Projeto salvo em '+p)

    def load_project(self):
        p=fd.askopenfilename(initialdir=HERE.parent,filetypes=[('Projetos da galeria','*.cag.json')])
        if p:
            plan=json.loads(Path(p).read_text('utf8'))
            require(isinstance(plan,dict),'Projeto inválido')
            self.commit(plan)
            self.clear()
            if plan:
                self.filter.current(2)
                self.select(next(iter(plan)))
                self.refresh()

    def export(self):
        require(self.plan,'Adicione uma troca, uma chave de rotação ou um comando antes de exportar.')
        p=fd.asksaveasfilename(initialdir=USER,defaultextension='.zip',filetypes=[('Mod Manager','*.zip')])
        if p:
            cdmf.export(self.idx,self.plan,Path(p))
            active=json.loads((OLD/'mod-manager/state/1.15.0/modded/.profile.json').read_text())['files']
            archives={k.split('/')[0]+'.dar' for k in cdmf.native(self.plan)}
            if cdmf.as_commands(self.plan):archives.update(['act-index.dar','movcdmf.dar'])
            if any(v.get('eventos') for v in self.plan.values()):archives.add('evt-index.dar')
            if cdmf.enemy.variants(self.plan):
                archives.update(['en-index.dar','en-moves.dar'])
            overlap={k for k in archives if 'assets/data/'+k in active}
            self.status.set(('ZIP para CDMF com expansão dinâmica • ' if self.rows else 'ZIP validado • ')+p)
            self.warn_unbound()
            if overlap:msg.showwarning(TITLE,'O perfil atual também altera '+', '.join(sorted(overlap))+'. Evite ativar os dois pacotes juntos.')

    def csv(self):
        p=fd.asksaveasfilename(initialdir=USER,defaultextension='.csv',filetypes=[('Catálogo','*.csv')])
        if p:
            with open(p,'w',encoding='utf-8-sig',newline='') as out:
                w=csv.writer(out,delimiter=';')
                w.writerow(['Categoria','DAR','ID','Nome','Ticks originais','Ossos','SHA256','Vínculo','Origem','Destino'])
                for k,r in self.rows.items():
                    w.writerow([r.get('tipo','Comandos CDMF'),'en-moves.dar' if 'alvo' in r else 'movcdmf.dar',r['movimento'],r['nome'],r['duracao'],r.get('ossos',33),hashlib.sha256(self.payloads[k]).hexdigest(),'CDMF',r['origem'],r.get('alvo','')])
                for k,(f,r,n,h) in self.idx.items():
                    name,num=k.split('/')
                    title=self.name(k)
                    state=('Tabela nativa' if cdmf.enemy.mapped(k) else 'Sem vínculo nativo · '+cdmf.enemy.classification(k) if cdmf.enemy.group(k) else '')
                    w.writerow([category(name),name+'.dar','0x'+num,"'"+title if title.startswith(('=','+','-','@')) else title,f,len(r)//2,h,state,'',''])
            self.status.set('Catálogo salvo em '+p)
    def variant(self,load=False):
        options=dict(initialdir=USER,filetypes=[('Variante de movimento','*.mov.json')])
        if load:
            path=fd.askopenfilename(**options)
            if not path:return
            spec=json.loads(Path(path).read_text('utf8'))
            require(isinstance(spec,dict) and spec.get('source') in self.idx,'Variante inválida')
            require(set(spec)<={'source','keys','chaves_origem','autoral'},'Campos inválidos na variante.')
            plan=copy.deepcopy(self.plan)
            self.assign(plan,self.key,spec)
            self.commit(plan)
        else:
            path=fd.asksaveasfilename(defaultextension='.mov.json',**options)
            if path:
                save(Path(path),self.spec(self.key))
                self.status.set('Variante independente salva em '+path)

    def warn_unbound(self):
        local=[k for k in cdmf.native(self.plan) if cdmf.enemy.group(k) and not cdmf.enemy.mapped(k)]
        if local:
            msg.showwarning(TITLE,'Edições diretas sem vínculo nativo podem ficar invisíveis no jogo. '
                'Escolha um destino compatível quando disponível.\n\n'+'\n'.join(local))

    def start(self):
        if self.busy:return
        self.warn_unbound()
        self.busy=True
        self.launch.config(state='disabled')
        self.setplay(False)
        snapshot=copy.deepcopy(self.plan)
        self.status.set('Montando perfil isolado com os movimentos atuais…')
        def worker():
            try:
                result=cdmf.launch(self.idx,snapshot) if cdmf.as_commands(snapshot) or cdmf.enemy.variants(snapshot) else (play(compile_files(self.idx,snapshot)),PROFILE,{})
                self.events.put(result)
            except Exception as err:self.events.put(err)
        threading.Thread(target=worker,daemon=False).start()

    def follow(self,e):
        if not self.live.curselection():return
        num=self.recent[self.live.curselection()[0]][0]
        if num in self.live_ids:
            prefixes=cdmf.enemy.PREFIXES if num.startswith('3F') else (cdmf.PREFIX,)
            k=next((p+self.live_ids[num] for p in prefixes if p+self.live_ids[num] in self.rows),None)
            if k not in self.rows:
                self.status.set('Abra o projeto que contém '+self.live_ids[num]+' para editar o comando registrado.')
                return
            self.show_key(k)
            self.setplay(True)
            return
        self.cat.current(0);self.filter.current(0)
        self.search.set(num)
        found=[k for k in self.tree.get_children() if k.endswith('/'+num)]
        found.sort(key=lambda k:k.split('/')[0] not in self.opened)
        if found:
            self.tree.selection_set(found[0]);self.tree.see(found[0])
            self.select(found[0]);self.setplay(True)
        else:self.status.set('ID sem entrada no catálogo base.')

    def monitor(self):
        if not self.events.empty():
            r=self.events.get()
            self.busy=False
            self.launch.config(state='normal')
            if isinstance(r,Exception):self.status.set(str(r))
            else:
                self.proc,self.log_profile,self.live_ids=r
                self.filepos=0
                self.recent=[]
                self.opened=set()
                self.live.delete(0,'end')
                self.status.set('Perfil isolado em execução. As próximas edições valerão na próxima abertura.')
        if self.proc and self.proc.poll() is None:self.launch.config(state='disabled')
        elif self.proc:
            self.proc=None
            self.launch.config(state='normal')
            self.status.set('Jogo encerrado. O registro permanece disponível.')
        log=self.log_profile/'gallery.bin'
        try:
            if self.log_profile==MANAGED and not self.busy:
                self.log_title.config(text='REGISTRO DO GERENCIADOR')
                pid=MANAGED/'.game-pid'
                stamp=(pid.stat().st_mtime_ns if pid.is_file() else 0,log.stat().st_ino if log.is_file() else 0)
                if self.managed_session!=stamp:
                    self.managed_session=stamp
                    self.live_ids=cdmf.profile_ids(MANAGED)|cdmf.enemy.ids(MANAGED)
                    self.filepos=0
                    self.opened=set()
                    self.recent=[]
                    self.live.delete(0,'end')
            else:self.log_title.config(text='REGISTRO DO JOGO')
            if log.is_file() and not self.busy:
                with log.open('rb') as f:
                    if log.stat().st_size<self.filepos:self.filepos=0
                    f.seek(self.filepos)
                    raw=f.read(1024*1024)
                raw=raw[:len(raw)//24*24]
                self.filepos+=len(raw)
                if raw:
                    path=self.log_profile/'logs/castlevania.log'
                    self.opened={line.lower().split('open d:\\data\\')[-1].strip()[:-4] for line in path.read_text('utf8',errors='ignore').splitlines() if 'open d:\\data\\' in line.lower() and line.endswith('.dar')} if path.exists() else set()
                    updated=False
                    for magic,ts,instance,num,tick,length in struct.iter_unpack('<6I',raw):
                        if magic!=0x31474143 or not num:continue
                        key=f'{num:04X}'
                        if any(row[0]==key and ts-row[1]<1100 for row in self.recent[:32]):continue
                        self.recent.insert(0,(key,ts))
                        files=[k.split('/')[0] for k in self.by_id.get(key,[]) if k.split('/')[0] in self.opened]
                        hint=files[0] if len(files)==1 else (str(len(files))+' DARs' if files else '—')
                        if key in self.live_ids:
                            hint=self.live_ids[key]
                            self.opened.add('en-moves' if key.startswith('3F') else 'movcdmf')
                        self.live.insert(0,f'0x{key}  {tick//256:>3}/{length&65535:<3}  {hint[:17]}')
                        updated=True
                    if len(self.recent)>500:
                        self.recent=self.recent[:500];self.live.delete(500,'end')
                    if updated and self.filter.current() in (3,4):self.refresh()
        except OSError:pass
        self.root.after(450,self.monitor)

if __name__=='__main__':
    root=tk.Tk()
    try:
        app=Gallery(root)
        if '--new-bones' in sys.argv:
            app.studio()
            app.studio_panel.new_bones()
        root.mainloop()
    except Exception:
        (WORK/'gallery-error.log').write_text(traceback.format_exc(),'utf8')
        msg.showerror(TITLE,traceback.format_exc()[-650:])



