"""Creation, interchange and body trajectory controls for the Gallery."""
import copy,json
from pathlib import Path
from tkinter import simpledialog
from gallery import tk,btn,box,combo,label,field,fd,msg,BG,DIM,GOLD,MINT,DARK,P
import integracao as cd
from library import require
import autoral as au
import intercambio as io
HERE=Path(__file__).resolve().parents[1]/'CDMF/Fase8'
GUARD='Guarda parada (RT)'

class Studio:
    def __init__(self,app):
        self.app=app
        self.win=w=tk.Toplevel(app.root)
        w.title('Animation Gallery   /   Criação de movimentos')
        w.configure(bg=BG)
        w.transient(app.root)
        w.resizable(False,False)
        w.grab_set()
        w.bind('<Escape>',lambda _:w.destroy())
        w.geometry(f'+{max(0,app.root.winfo_rootx()+35)}+{max(0,app.root.winfo_rooty()+15)}')
        head=box(w,color=BG,padx=16,pady=12)
        label(head,'Criar movimento',GOLD,16,True).pack(side='left')
        label(head,'Hector    /    33 ossos    /    60 Hz',MINT).pack(side='right')
        body=box(w,padx=16)
        row=box(body,padx=14,pady=(10,6))
        actions=[k[len(cd.PREFIX):] for k in app.rows if cd.is_action(k)]
        number=1
        while 'meu:livre'+str(number) in actions:number+=1
        self.name=tk.StringVar(value='meu:livre'+str(number))
        self.duration=tk.StringVar(value='90')
        def group(title):
            col=box(row,'left','y',padx=(0,12))
            label(col,title,DIM,9).pack(anchor='w')
            return col
        field(group('Nome do novo comando'),self.name,width=23).pack(ipady=3)
        field(group('Quadros (5 a 600)'),self.duration,width=13).pack(ipady=3)
        self.button=combo(group('Botão'),['X','Y'],5)
        self.button.pack()
        used={v['botao'] for k,v in app.rows.items() if cd.is_action(k) and v['pai']=='guarda'}
        if 'X' in used:self.button.set('Y')
        row=box(body,padx=14,pady=6)
        self.parent=combo(group('Iniciar durante'),[GUARD,*actions],23)
        self.parent.pack()
        self.start,self.end=tk.StringVar(),tk.StringVar()
        self.bounds=[]
        for title,var in [('De',self.start),('Até',self.end)]:
            e=field(group(title),var,width=9)
            e.pack(ipady=3)
            self.bounds.append(e)
        self.parent.bind('<<ComboboxSelected>>',self.range)
        if len(used)==2:self.parent.current(1)
        self.range()
        row=box(body,padx=14,pady=8)
        btn(row,'Criar do zero',self.blank,True).pack(side='left')
        btn(row,'Importar GLB / glTF',self.browse).pack(side='left',padx=8)
        btn(row,'Salvar esqueleto GLB',self.template).pack(side='right')
        row=box(body,padx=14,pady=(1,10))
        self.bones_btn=btn(row,'New Bones',self.new_bones)
        self.bones_btn.pack(side='left')
        label(row,'FBX, BVH e glTF com outros esqueletos humanos',MINT,9).pack(side='left',padx=8)
        tools=box(w,padx=16,pady=(12,0))
        self.key=app.key
        self.spec=app.plan.get(self.key,{})
        if 'autoral' in self.spec:
            title=box(tools,padx=14,pady=(10,6))
            label(title,app.name(self.key),MINT,11,True).pack(side='left')
            btn(title,'Exportar GLB',self.write).pack(side='right')
            self.frame=tk.StringVar(value=str(int(app.time)))
            self.shift=[tk.StringVar() for _ in range(3)]
            row=box(tools,padx=14,pady=6)
            for name,var in zip(['Quadro','X','Y','Z'],[self.frame,*self.shift]):
                field(group(name),var,width=9).pack(ipady=2)
            btn(row,'Ler',self.read).pack(side='right',anchor='s')
            self.read()
            row=box(tools,padx=14,pady=6)
            btn(row,'Gravar quadril',self.hip,True).pack(side='left')
            btn(row,'Excluir chave',lambda:self.hip(True)).pack(side='left',padx=8)
            label(row,'Y negativo sobe',DIM,9).pack(side='right')
            keys=sorted(self.spec['autoral'].get('quadril',{}),key=int)
            preview=', '.join(keys) if len(keys)<=10 else f'{len(keys)} chaves'
            label(tools,'Quadril   •   '+(preview or 'sem deslocamento'),DIM,9).pack(anchor='w',padx=14,pady=(0,10))
        else:
            label(tools,'Selecione um movimento autoral para editar o quadril ou exportar GLB.',DIM,9).pack(padx=14,pady=12)
        foot=box(w,color=BG,padx=16,pady=12)
        btn(foot,'Fechar',w.destroy).pack(side='right')
    def new_bones(self):
        from painel_ossos import Bones
        self.bones=Bones(self)
    def range(self,_=None):
        row=self.app.rows.get(cd.PREFIX+self.parent.get())
        for e in self.bounds:e.configure(state='normal' if row else 'disabled')
        self.start.set('1' if row else '')
        self.end.set(str(row['duracao']-1) if row else '')
    def add(self,entries):
        require(not self.app.plan.keys()&entries.keys(),'Já existe um comando com esse nome.')
        key=next(iter(entries))
        self.app.commit(self.app.plan|entries,focus=key)
        self.win.destroy()
    def create(self,spec):
        key=cd.PREFIX+self.name.get().strip()
        item={'source':au.MODEL_KEY,'autoral':spec,'botao':self.button.get()}
        if self.parent.get()!=GUARD:
            item.update(pai=self.parent.get(),janela=[int(self.start.get()),int(self.end.get())])
        self.add({key:item})
    def blank(self):
        self.create({'duracao':int(self.duration.get())})
    def browse(self):
        name=fd.askopenfilename(parent=self.win,initialdir=HERE,filetypes=[('Animação glTF','*.glb *.gltf')])
        if not name:return
        try:
            doc,data=io.document(Path(name))
            animations=doc['animations']
            index=1
            if len(animations)>1:
                names='\n'.join(f"{j+1}. {a.get('name','')[:40]}" for j,a in enumerate(animations[:12]))
                index=simpledialog.askinteger('Animação',names+f'\nEscolha de 1 a {len(animations)}',parent=self.win,minvalue=1,maxvalue=len(animations))
                if index is None:return
            self.create(io.convert(doc,data,index-1))
        except (ValueError,OSError,KeyError,TypeError,AttributeError,IndexError,OverflowError,RecursionError,io.struct.error) as err:
            msg.showerror('Importar movimento',str(err) or 'Arquivo inválido.',parent=self.win)
    def export(self,spec,keys,title):
        name=fd.asksaveasfilename(parent=self.win,defaultextension='.glb',initialfile=title+'.glb',filetypes=[('GLB','*.glb')])
        if not name:return
        path=Path(name)
        data=io.glb(spec,keys,title)
        tmp=path.with_suffix('.glb.partial')
        tmp.write_bytes(data)
        tmp.replace(path)
        self.app.status.set('GLB salvo em '+str(path))
    def template(self):self.export({'duracao':60},{},'Esqueleto')
    def write(self):self.export(self.spec['autoral'],self.spec.get('keys',{}),self.app.name(self.key).replace(':','-'))
    def tick(self):
        n=int(self.frame.get())
        require(0<=n<=self.spec['autoral']['duracao'],'Quadro fora do movimento.')
        return n
    def read(self):
        t=self.tick()
        spec=self.spec['autoral']
        values=au.interpolate(spec.get('quadril',{'0':[0,0,0]}),spec['duracao'],600)[t]
        for var,value in zip(self.shift,values):var.set(str(round(float(value),5)))
        self.app.timeline.set(t)
        self.app.seek()
    def hip(self,remove=False):
        plan=copy.deepcopy(self.app.plan)
        data=plan[self.key]['autoral']
        key=str(self.tick())
        pts=data.setdefault('quadril',{})
        if remove:
            require(key in pts,'Não há chave do quadril neste quadro.')
            del pts[key]
            if not pts:data.pop('quadril')
        else:pts[key]=[float(x.get().replace(',','.')) for x in self.shift]
        self.app.time=int(key)
        self.app.commit(plan,keep=True)
        self.win.destroy()
