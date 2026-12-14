"""Review automatic joint matches before writing a Gallery command."""
from pathlib import Path
import json,time
from gallery import tk,btn,box,combo,label,field,fd,msg,save,BG,DIM,GOLD,MINT,DARK,P,FG
from library import require
import squeletion as sg
EMPTY='—'
class Bones:
    def __init__(self,studio):
        self.studio=studio
        self.data=None
        self.loading=False
        self.path=None
        self.job=None
        self.win=w=tk.Toplevel(studio.win)
        w.title(sg.TITLE)
        w.configure(bg=BG)
        w.transient(studio.win)
        w.resizable(False,False)
        w.grab_set()
        w.protocol('WM_DELETE_WINDOW',self.back)
        w.bind('<Destroy>',self.cancel)
        w.bind('<Escape>',lambda _:self.back())
        w.geometry(f'+{max(0,studio.app.root.winfo_rootx()+45)}+{max(0,studio.app.root.winfo_rooty())}')
        top=box(w,color=BG,padx=14,pady=10)
        label(top,sg.TITLE,GOLD,15,True).pack(side='left')
        self.open=btn(top,'Abrir animação',self.browse,True)
        self.open.pack(side='right')
        self.info=label(w,'Abra um FBX, BVH, GLB ou glTF com armadura. O Blender fará a leitura em segundo plano.',MINT,10)
        self.info.pack(anchor='w',padx=14,pady=(0,8))
        bar=box(w,padx=14,pady=(0,6))
        label(bar,'Armadura',DIM,9).pack(side='left',padx=(9,4))
        self.rig=combo(bar,[],18)
        self.rig.pack(side='left',pady=6)
        label(bar,'Clipe',DIM,9).pack(side='left',padx=(12,4))
        self.clip=combo(bar,[],24)
        self.clip.pack(side='left')
        self.rig.bind('<<ComboboxSelected>>',lambda _:self.read(self.path,self.rig.current(),0))
        self.clip.bind('<<ComboboxSelected>>',lambda _:self.read(self.path,self.rig.current(),self.clip.current()))
        self.count=label(bar,'Hector  ·  33 ossos',GOLD,10,True)
        self.count.pack(side='right',padx=10)
        self.picks={}
        body=box(w,padx=14)
        for j,b in enumerate(sg.LABELS):
            col,row=divmod(j,11)
            required=b in (1,19,18,20)
            label(body,sg.LABELS[b]+(' *' if required else ''),GOLD if required else FG,9).grid(column=col*2,row=row,sticky='w',padx=(10,5))
            pick=combo(body,[EMPTY],24)
            pick.grid(column=col*2+1,row=row,sticky='ew',padx=(0,12),pady=1)
            pick.bind('<<ComboboxSelected>>',lambda _:self.recount())
            self.picks[b]=pick
        row=box(w,padx=14,pady=(4,0))
        label(row,'* obrigatório    D direita    E esquerda',DIM,9).pack(side='left',padx=8,pady=6)
        for text,cmd in [('Salvar mapa',self.write_map),('Abrir mapa',self.read_map),('Automático',self.auto)]:
            btn(row,text,cmd).pack(side='right',padx=3,pady=6)
        bar=box(w,padx=14,pady=(6,0))
        label(bar,'Comando',DIM,9).pack(side='left',padx=(8,4))
        field(bar,studio.name,width=18).pack(side='left',pady=6,ipady=3)
        self.button=combo(bar,['X','Y'],3)
        self.button.set(studio.button.get())
        self.button.pack(side='left',padx=6)
        self.travel=tk.BooleanVar(value=True)
        self.flip=tk.BooleanVar(value=False)
        for title,v in [('Deslocamento horizontal',self.travel),('Inverter frente',self.flip)]:
            tk.Checkbutton(bar,text=title,variable=v,bg=P,fg=FG,selectcolor=DARK,activebackground=P,
                           activeforeground=GOLD,font=('Segoe UI',9)).pack(side='left',padx=3)
        bot=box(w,color=BG,padx=14,pady=10)
        btn(bot,'Voltar',self.back).pack(side='left')
        self.apply_btn=btn(bot,'Adaptar e editar',self.apply,True)
        self.apply_btn.pack(side='right')
        self.apply_btn.config(state='disabled')
        label(bot,studio.parent.get()[:30],DIM,9).pack(side='right',padx=9)
    def cancel(self,event):
        if event.widget==self.win and self.job:self.job.close()
    def back(self):
        self.win.destroy()
        self.studio.win.grab_set()
    def mapping(self):
        return {b:p.get() for b,p in self.picks.items() if p.get()!=EMPTY}
    def recount(self):
        self.count.config(text=f'{len(self.mapping())} / 21 associados')
    def fill(self,links):
        for b,p in self.picks.items():p.set(links.get(b,EMPTY))
        self.recount()
    def auto(self):
        if self.data:self.fill(sg.automatic(self.data['names']))
    def write_map(self):
        if not self.data:return
        links=self.mapping()
        sg.validate_map(self.data,links)
        name=fd.asksaveasfilename(parent=self.win,defaultextension='.json',initialfile='ossos.json',filetypes=[('Mapa de ossos','*.json')])
        if name:save(Path(name),dict(versao=1,ossos=links))
    def read_map(self):
        if not self.data:return
        name=fd.askopenfilename(parent=self.win,filetypes=[('Mapa de ossos','*.json')])
        if not name:return
        doc=json.loads(Path(name).read_bytes())
        require(isinstance(doc,dict) and doc.get('versao')==1 and isinstance(doc.get('ossos'),dict),'Mapa inválido.')
        links={int(k):v for k,v in doc['ossos'].items()}
        sg.validate_map(self.data,links)
        self.fill(links)
    def browse(self):
        path=fd.askopenfilename(parent=self.win,initialdir=sg.BASE,
                filetypes=[('Animações','*.fbx *.bvh *.glb *.gltf')])
        if path:self.read(Path(path))
    def read(self,path,rig=0,clip=0):
        if self.loading:return
        self.job=sg.ImportJob(path,rig,clip)
        deadline=time.monotonic()+150
        self.loading=True
        self.info.config(text='Lendo '+path.name[:58]+' no Blender…',fg=MINT)
        for w in [self.rig,self.clip,self.open,self.apply_btn]:w.config(state='disabled')
        def poll():
            if self.job.process.poll() is None and time.monotonic()<deadline:
                self.win.after(80,poll)
                return
            self.loading=False
            self.open.config(state='normal')
            for w in (self.rig,self.clip):w.config(state='readonly')
            job,self.job=self.job,None
            try:
                if job.process.poll() is None:
                    job.close()
                    raise ValueError('O Blender excedeu 150 segundos. Reduza a cena ao esqueleto animado.')
                d=job.result()
            except (OSError,ValueError) as err:
                self.info.config(text='Falha ao ler o arquivo. Confira o formato e a animação.',fg=GOLD)
                if self.data:
                    self.rig.current(self.data['rig']);self.clip.current(self.data['clip'])
                    self.apply_btn.config(state='normal')
                msg.showerror(sg.TITLE,str(err),parent=self.win)
                return
            keep=self.path==path and self.data and self.data['rig']==rig and self.data['names']==d['names']
            self.path=path
            self.data=d
            self.rig.config(values=d['rigs']);self.rig.current(rig)
            self.clip.config(values=d['clips']);self.clip.current(clip)
            for p in self.picks.values():p.config(values=[EMPTY]+d['names'])
            if not keep:self.auto()
            self.info.config(text=f"{path.name[:38]}    •    {len(d['names'])} ossos    •    {len(d['frames'])-1} quadros a 60 Hz    •    Blender {d['blender']}")
            self.apply_btn.config(state='normal')
        self.win.after(80,poll)
    def apply(self):
        if self.data and not self.loading:
            try:
                spec=sg.retarget(self.data,self.mapping(),self.travel.get(),self.flip.get())
                self.studio.button.set(self.button.get())
                self.studio.create(spec)
            except ValueError as err:msg.showerror(sg.TITLE,str(err),parent=self.win)
