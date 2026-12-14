"""Editor de eventos de comandos CDMF."""
from gallery import tk,btn,box,combo,label,field,msg,BG,DIM,GOLD,MINT,P,FG,DARK,EDGE
import integracao as cd
import copy,json
from library import require

FIELDS={'quadro':('Quadro',5),'fim':('Fim',20),'dano':('Dano (%)',100),'raio':('Raio',150),'frente':('Avanço',100),
        'forca':('Força',2),'codigo':('Código',1),'som':('Som',0)}
KINDS={'contato':('fim','dano','raio','frente'),'efeito':('forca','frente'),'marco':('codigo',),'som':('som',)}
HINTS={'contato':'Dano de 1 a 500% do valor base. Raio de 10 a 500. Avanço de −500 a 500.',
       'efeito':'Impacto no piso. Força de 1 a 3. Avanço de −500 a 500.',
       'marco':'Grava um código de 0 a 65535 no registro da partida.',
       'som':'Som nativo de Hector. Use 0 para BB ou 1 para BC.'}
class Editor:
    def __init__(self,app):
        self.app=app
        self.win=w=tk.Toplevel(app.root)
        w.title('Animation Gallery   /   Eventos')
        w.configure(bg=BG)
        w.transient(app.root)
        w.resizable(False,False)
        w.grab_set()
        w.bind('<Escape>',lambda _:w.destroy())
        w.geometry(f'+{max(0,app.root.winfo_rootx()+35)}+{max(0,app.root.winfo_rooty()+15)}')
        head=box(w,color=BG,padx=16,pady=10)
        label(head,'Eventos de Hector',GOLD,15,True).pack(side='left')
        btn(head,'Registro da partida',self.report).pack(side='right')
        body=box(w,padx=16)
        row=box(body,padx=12,pady=10)
        self.names=combo(row,[],33)
        self.names.pack(side='left')
        self.names.bind('<<ComboboxSelected>>',lambda _:self.reload())
        self.meta=label(body,'',MINT,10,True)
        self.meta.pack(anchor='w',padx=12)
        self.strip=tk.Canvas(body,width=520,height=27,highlightthickness=0,bg=DARK)
        self.strip.pack(padx=12,pady=6)
        self.items=tk.Listbox(body,bg=DARK,fg=FG,selectbackground='#365365',highlightthickness=0,bd=0,
                              exportselection=False,font=('Consolas',10),height=10)
        self.items.pack(fill='x',padx=12)
        self.items.bind('<<ListboxSelect>>',self.pick)
        r=box(body,padx=12,pady=9)
        self.kind=combo(r,list(KINDS),14)
        self.kind.pack(side='left')
        self.kind.bind('<<ComboboxSelected>>',lambda _:self.inputs())
        btn(r,'Novo',self.new).pack(side='right')
        self.caption=label(r,'',GOLD)
        self.caption.pack(side='left',padx=10)
        self.form=box(body,padx=12)
        self.hint=label(body,'',DIM,9)
        self.hint.pack(anchor='w',padx=12,pady=9)
        foot=box(w,color=BG,padx=16,pady=12)
        btn(foot,'Fechar',w.destroy).pack(side='right')
        btn(foot,'Remover',lambda:self.apply(True)).pack(side='left')
        btn(foot,'Gravar evento',self.apply,True).pack(side='left',padx=8)
        self.refresh(app.key)
    def refresh(self,k):
        keys=[x for x in self.app.plan if cd.is_action(x)]
        self.names.configure(values=[x[len(cd.PREFIX):] for x in keys])
        if keys:self.names.current(keys.index(k) if k in keys else 0)
        self.reload()
    def reload(self):
        self.key=cd.PREFIX+self.names.get()
        self.data=self.app.plan.get(self.key,{}).get('eventos',[])
        self.items.delete(0,'end')
        self.strip.delete('all')
        self.new()
        if self.key not in self.app.rows:
            self.meta.config(text='Crie um comando para começar.')
            return
        self.app.show_key(self.key)
        n=self.app.rows[self.key]['duracao']
        self.meta.config(text=f'{len(self.data)} / 10 eventos     •     Quadros 1 a {n-2}     •     60 quadros/s')
        for e in self.data:
            k=e['tipo']
            a,b=e['quadro'],e.get('fim',e['quadro'])
            span=f'{a:03}–{b:03}' if a!=b else f'{a:03}'
            detail='   '.join(f"{FIELDS[f][0]} {e[f]}" for f in KINDS[k] if f!='fim')
            self.items.insert('end',f' {span:8} {k.capitalize():9} {detail}')
            self.strip.create_rectangle(5+510*a/n,7,8+510*b/n,20,fill=MINT if k=='contato' else GOLD,outline='')
    def inputs(self,e=None):
        for v in self.form.winfo_children():v.destroy()
        self.vars={}
        for f in ('quadro',*KINDS[self.kind.get()]):
            name,default=FIELDS[f]
            col=box(self.form,'left','y',padx=(0,10))
            label(col,name,DIM,9).pack(anchor='w')
            self.vars[f]=tk.StringVar(value=(e or {}).get(f,default))
            field(col,self.vars[f],width=9).pack()
        self.hint.config(text=HINTS[self.kind.get()])
    def new(self):
        self.index=None
        self.items.selection_clear(0,'end')
        self.caption.config(text='Novo evento')
        self.inputs()
    def pick(self,_=None):
        if not self.items.curselection():return
        self.index=self.items.curselection()[0]
        e=self.data[self.index]
        self.kind.set(e['tipo'])
        self.caption.config(text='Editando evento '+str(self.index+1))
        self.inputs(e)
        self.app.timeline.set(e['quadro'])
        self.app.seek()
    def apply(self,remove=False):
        try:
            p=copy.deepcopy(self.app.plan)
            require(self.key in p,'Escolha um comando de Hector.')
            data=p[self.key].setdefault('eventos',[])
            if self.index is not None:data.pop(self.index)
            elif remove:raise ValueError('Selecione o evento que deseja remover.')
            if not remove:
                require(all(v.get().strip().lstrip('-').isdigit() for v in self.vars.values()),'Preencha os campos com números inteiros.')
                data.append(dict(tipo=self.kind.get(),**{k:int(v.get()) for k,v in self.vars.items()}))
                data.sort(key=lambda e:e['quadro'])
            if not data:p[self.key].pop('eventos')
            self.app.commit(p,focus=self.key)
            self.reload()
        except (ValueError,KeyError) as e:msg.showerror('Eventos',str(e),parent=self.win)
    def report(self):
        lines=cd.timeline.report(self.app.log_profile)
        msg.showinfo('Últimos eventos do perfil','\n'.join(lines) or 'Sem registro de eventos neste perfil.',parent=self.win)
