"""Local CDMF keyframe inspector for the fourteen authored attacks."""
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from PIL import ImageTk
import time,copy
from converter import *
BG='#101621'; P='#192233'; FG='#edf4fa'; GOLD='#f3c77f'; DIM='#b4c4da'; CYAN='#70daca'; EDGE='#2e3e56'
BONES=(29,30,31,32,6,7,12,13)
def label(parent,text,color=FG,size=10,bold=False):
    w=tk.Label(parent,text=text,bg=parent['bg'],fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'),anchor='w',justify='left')
    w.pack(fill='x',pady=4)
    return w
def button(parent,text,fn,gold=False):
    return tk.Button(parent,text=text,command=fn,font=('Segoe UI',10,'bold' if gold else 'normal'),fg=BG if gold else FG,bg=GOLD if gold else EDGE,bd=0,padx=11,pady=6,cursor='hand2')
def combo(parent,values):
    w=ttk.Combobox(parent,state='readonly',values=values,font=('Segoe UI',10))
    w.pack(fill='x',pady=5)
    w.current(0)
    return w

class Editor:
    def __init__(self,root,project=None):
        check()
        self.root=root
        self.db=project or OUT/'meus-ajustes.json'
        self.edits=json.loads(self.db.read_text('utf8')) if self.db.exists() else {}
        self.defaults=json.loads((OUT/'controles.json').read_text('utf8'))
        self.raw={}; self.built={}; self.names={}
        for label_,(file,first,num,grip,digest) in PACKS.items():
            path='assets/data/'+file
            data=locate(label_)[path]
            require(sha(data)==digest)
            with zipfile.ZipFile(filename(label_)) as z:tested=z.read(path)
            for target,body in ((self.raw,data),(self.built,tested)):
                for k,c,p in entries(body):
                    if c==18:target[k]=p;self.names[k]=label_
        self.playing=False
        self.view=None
        root.title('CDMF   /   Controles de Hector')
        root.geometry('1080x740')
        root.minsize(930,680)
        root.configure(bg=BG)
        top=tk.Frame(root,bg=BG,padx=18,pady=11);top.pack(fill='x')
        button(top,'Exportar variante ZIP',self.export,True).pack(side='right')
        label(top,'CDMF    /    Controles de Hector',GOLD,16,True)
        panel=tk.Frame(root,bg=P,padx=16,pady=10,width=330)
        panel.pack(side='right',fill='y');panel.pack_propagate(False)
        label(panel,'MOVIMENTO',GOLD,10,True)
        self.ids=sorted(self.raw)
        self.clip=combo(panel,[f'{self.names[k]}    /    0x{k:04X}' for k in self.ids])
        self.clip.current(self.ids.index(0x3d83))
        self.clip.bind('<<ComboboxSelected>>',lambda _:self.load())
        self.mode=combo(panel,['Fase 2  •  com meus ajustes','Fase 2  •  pacote testado','Antes  •  controles herdados'])
        self.mode.bind('<<ComboboxSelected>>',lambda _:self.load(True))
        label(panel,'CONTROLE DE IK',GOLD,10,True)
        self.bone=combo(panel,[f'{i:02d}    {hr.NAMES[i]}' for i in BONES])
        self.bone.current(1)
        self.bone.bind('<<ComboboxSelected>>',lambda _:self.draw())
        label(panel,'Deslocamento no modelo  ·  Y cresce para baixo',DIM,9)
        row=tk.Frame(panel,bg=P);row.pack(fill='x',pady=6)
        self.coords=[]
        for ch in 'XYZ':
            tk.Label(row,text=ch,bg=P,fg=CYAN).pack(side='left',padx=4)
            var=tk.StringVar(value='0')
            self.coords.append(var)
            tk.Entry(row,textvariable=var,width=7,bg=BG,fg=FG,insertbackground=FG,font=('Consolas',11),bd=3,relief='flat').pack(side='left',padx=3)
        row=tk.Frame(panel,bg=P);row.pack(fill='x',pady=6)
        button(row,'Gravar chave',lambda:self.keyframe(False),True).pack(side='left')
        button(row,'Excluir chave',lambda:self.keyframe(True)).pack(side='right')
        self.keys=label(panel,'',CYAN,9)
        self.keys.configure(wraplength=290)
        label(panel,'POSE ATUAL',GOLD,10,True)
        self.metrics=label(panel,'',FG,10)
        self.note=label(panel,'',DIM,9)
        self.note.configure(wraplength=285)
        button(panel,'Restaurar este movimento',self.restore).pack(fill='x',pady=8)
        self.status=label(panel,'',CYAN,9)
        self.status.configure(wraplength=282)
        main=tk.Frame(root,bg=BG,padx=14,pady=10);main.pack(fill='both',expand=True)
        row=tk.Frame(main,bg=BG);row.pack(side='bottom',fill='x',pady=6)
        self.toggle=button(row,'Reproduzir',self.play,True);self.toggle.pack(side='left')
        for step in (-1,1):button(row,f'{step:+d}',lambda s=step:self.step(s)).pack(side='left',padx=3)
        self.overlay=tk.BooleanVar(value=True)
        tk.Checkbutton(row,text='Ossos',variable=self.overlay,bg=BG,fg=FG,selectcolor=P,command=self.draw).pack(side='left')
        button(row,'Centrar',self.center).pack(side='right')
        self.clock=tk.Label(row,bg=BG,fg=GOLD,font=('Consolas',11));self.clock.pack(side='right',padx=8)
        self.slider=tk.Scale(main,showvalue=False,orient='horizontal',bg=BG,fg=GOLD,troughcolor=EDGE,bd=0,highlightthickness=0,command=lambda _:self.draw())
        self.slider.pack(side='bottom',fill='x')
        self.slider.bind('<ButtonPress-1>',lambda _:self.pause())
        label(main,'Arraste para girar   ·   Roda para ampliar   ·   Amarelo indica alvos e lilás indica guias',DIM,9)
        self.canvas=tk.Canvas(main,bg=BG,bd=0,highlightthickness=0)
        self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda _:self.draw())
        self.canvas.bind('<Button-1>',lambda e:setattr(self,'origin',(e.x,e.y,self.yaw,self.pitch)))
        self.canvas.bind('<B1-Motion>',self.drag)
        self.canvas.bind('<MouseWheel>',self.zoom)
        self.load()
        root.after(40,self.loop)
    def payload(self,k,edits):
        if not edits:return self.built[k]
        grip=PACKS[self.names[k]][3]
        return convert(self.raw[k],grip=grip,air_windows=self.defaults.get(f'{k:04X}',{}).get('voo',[]),offsets=edits)
    def load(self,keep=False):
        self.pause()
        self.k=self.ids[self.clip.current()]
        self.code=f'{self.k:04X}'
        mode=self.mode.current()
        p=self.raw[self.k] if mode==2 else self.built[self.k] if mode==1 else self.payload(self.k,self.edits.get(self.code))
        self.view=View(library(),'playhector/0A43',p)
        self.slider.configure(to=self.view.frames)
        if not keep:
            self.slider.set(45 if self.k==0x3d83 else 11)
            self.center()
        self.draw()
    def center(self):
        self.yaw=-.92;self.pitch=-.05;self.scale=1
        self.draw()
    def drag(self,e):
        x,y,a,b=self.origin
        self.yaw=a+(e.x-x)*.01
        self.pitch=b+(e.y-y)*.01
        self.draw()
    def zoom(self,e):
        self.scale=np.clip(self.scale*1.12**(e.delta/120),.45,3)
        self.draw()
    def draw(self):
        v=self.view
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        if not v or min(w,h)<30:return
        t=self.slider.get()
        bone=BONES[self.bone.current()]
        v.yaw,v.pitch,v.zoom=self.yaw,self.pitch,self.scale
        mat=v.matrices(t)
        v.center=(mat[1,3,:3]+mat[19,3,:3]+mat[21,3,:3]+mat[22,3,:3])/4
        v.span=427
        show=self.overlay.get()
        self.image=ImageTk.PhotoImage(v.draw(t,w,h,show,bone if show else None))
        self.canvas.delete('all')
        self.canvas.create_image(0,0,image=self.image,anchor='nw')
        self.clock.configure(text=f'{t:03d} / {v.frames:03d}')
        pts=mat[:,3,:3]
        target,_,start,end,guide=next(c for c in hr.CHAINS if bone in (c[0],c[4]))
        gap=np.linalg.norm(pts[target]-pts[end])
        right,left=soles(mat[None])[0]
        self.metrics.configure(text=f'{start}   →   {hr.RIG[end]}   →   {end}      ·      Guia {guide}    Alvo {target}\nDistância ao alvo    {gap:.3f}\nY da sola D    {right:.2f}      E    {left:.2f}')
        points=self.edits.get(self.code,{}).get(str(bone),{})
        self.keys.configure(text='Chaves pessoais    '+(', '.join(sorted(points,key=int)) or '—'))
        self.note.configure(text='A guia orienta a dobra. O alvo posiciona a mão ou o pé. A primeira chave adiciona limites de valor zero. Cada chave é salva no seu projeto local.')
        for i,var in enumerate(self.coords):
            times=sorted(map(int,points))
            val=np.interp(t,times,[points[str(j)][i] for j in times]) if times else 0.
            var.set(f'{val:.3f}'.rstrip('0').rstrip('.') or '0')
    def save(self,points):
        plan=copy.deepcopy(self.edits)
        if points:plan[self.code]=points
        else:plan.pop(self.code,None)
        self.payload(self.k,points)
        tmp=self.db.with_suffix('.tmp')
        tmp.write_text(json.dumps(plan,indent=2,allow_nan=False),'utf8')
        tmp.replace(self.db)
        self.edits=plan
        self.mode.current(0)
        self.load(True)
        self.status.configure(text='Projeto salvo. Os pacotes testados permanecem intactos.')
    def keyframe(self,remove):
        self.pause()
        try:
            require(self.mode.current()==0,'Selecione a prévia com meus ajustes.')
            b=str(BONES[self.bone.current()])
            data=copy.deepcopy(self.edits.get(self.code,{}))
            t=str(self.slider.get())
            if remove:
                if t not in data.get(b,{}):return
                del data[b][t]
                if not any(any(row) for row in data[b].values()):data.pop(b)
            else:
                vals=[float(v.get().replace(',','.')) for v in self.coords]
                data.setdefault(b,{'0':[0,0,0],str(self.view.frames):[0,0,0]})[t]=vals
            self.save(data)
        except Exception as exc:messagebox.showerror('Chave de IK',str(exc))
    def restore(self):
        self.pause()
        if self.code in self.edits and messagebox.askyesno('Restaurar','Apagar todas as chaves pessoais deste clipe?'):self.save({})
    def pause(self):
        self.playing=False
        self.toggle.configure(text='Reproduzir')
    def play(self):
        if self.playing:return self.pause()
        self.playing=True;self.start=time.monotonic()-self.slider.get()/60
        self.toggle.configure(text='Pausar')
    def step(self,s):
        self.pause()
        self.slider.set(np.clip(self.slider.get()+s,0,self.view.frames))
    def loop(self):
        if self.playing:self.slider.set(int((time.monotonic()-self.start)*60)%(self.view.frames+1))
        self.root.after(18,self.loop)
    def export(self):
        self.pause()
        label_=self.names[self.k]
        path=filedialog.asksaveasfilename(initialdir=OUT,initialfile=label_+' - Minha variante.zip',defaultextension='.zip',filetypes=[('Pacote ZIP','*.zip')])
        if not path:return
        try:
            self.package(Path(path))
            self.status.configure(text='Variante exportada com os ajustes pessoais de '+label_+'.')
        except Exception as exc:messagebox.showerror('Exportação',str(exc))
    def package(self,dest):
        label_=self.names[self.k]
        require(dest.suffix.lower()=='.zip' and all(dest.resolve()!=filename(s).resolve() for s in PACKS),'Escolha outro nome para preservar os ZIPs testados.')
        file=PACKS[label_][0]
        path='assets/data/'+file
        with zipfile.ZipFile(filename(label_)) as z:files={k:z.read(k) for k in z.namelist()}
        edits={}
        for k,name in self.names.items():
            if name!=label_ or f'{k:04X}' not in self.edits:continue
            p=self.payload(k,self.edits[f'{k:04X}'])
            m=evaluate(p)
            resid=lengths(m[:,[21,22,27,28],3,:3]-m[:,29:33,3,:3]).max()
            require(resid<1,f'0x{k:04X} tem alvo fora do alcance por {resid:.2f} unidades.')
            require(soles(m).max()<1,f'0x{k:04X} atravessa o piso. Ajuste o Y do pé.')
            edits[k]=p
        require(edits,'Grave uma chave pessoal no pacote selecionado.')
        files[path]=repack(files[path],edits)
        info=json.loads(files['mod.json']);info['name']=label_+' - IK • '+dest.stem
        files['mod.json']=json.dumps(info).encode('utf8')
        tmp=dest.with_name(dest.name+'.partial')
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED) as z:
            for k,v in files.items():z.writestr(k,v)
        with zipfile.ZipFile(tmp) as z:require(z.testzip() is None)
        tmp.replace(dest)
if __name__=='__main__':
    root=tk.Tk()
    try:app=Editor(root)
    except Exception as e:messagebox.showerror('CDMF',str(e));root.destroy();raise
    root.mainloop()
