"""Edit command bindings without leaving the current Gallery project."""
from gallery import tk,btn,box,combo,label,field,fd,msg,BG,DIM,GOLD,MINT,P,FG
import integracao as cd
import copy,json
from pathlib import Path
from library import require

GUARD='Guarda parada (RT)'
class Panel:
    def __init__(self,app,new):
        self.app=app
        self.rows={k:r for k,r in app.rows.items() if cd.is_action(k)}
        self.origin=app.key
        self.create=new
        self.win=w=tk.Toplevel(app.root)
        w.title('Animation Gallery   /   Comandos CDMF')
        w.configure(bg=BG)
        w.transient(app.root)
        w.resizable(False,False)
        w.grab_set()
        w.bind('<Escape>',lambda _:w.destroy())
        w.geometry(f'+{max(0,app.root.winfo_rootx()+app.root.winfo_width()//2-250)}+{max(0,app.root.winfo_rooty()+40)}')
        top=box(w,padx=16,pady=12,color=BG)
        label(top,'Criar comando' if new else 'Comandos CDMF',GOLD,15,True).pack(side='left')
        label(top,f'{len(self.rows)} / 128',MINT).pack(side='right')
        names=[r['nome'] for r in self.rows.values()]
        if not new:
            tools=box(w,padx=16,pady=(0,10),color=BG)
            btn(tools,'Importar lista JSON',self.browse).pack(side='right')
            if not names:
                label(box(w,padx=16,pady=(0,15),color=BG),'Escolha uma animação de Hector e use + Criar comando.',DIM,10,justify='left').pack()
                return
        body=box(w,padx=16,pady=(0,12))
        if not new:
            line=box(body,padx=12,pady=(12,0))
            self.choice=combo(line,names,30)
            self.choice.pack(side='left')
            if self.origin in self.rows:self.choice.set(app.name(self.origin))
            self.choice.bind('<<ComboboxSelected>>',lambda _:self.load())
            btn(line,'Ver na galeria',self.view).pack(side='right',padx=(9,0))
        self.info=label(body,'',MINT,10,True)
        self.info.pack(anchor='w',padx=12,pady=(12,4))
        self.name=tk.StringVar()
        line=box(body,padx=12)
        label(line,'Nome único   ·   grupo:nome',DIM).pack(anchor='w')
        field(line,self.name,width=42).pack(fill='x',pady=(4,8))
        line=box(body,padx=12)
        label(line,'Iniciar durante',DIM).pack(side='left')
        label(line,'Botão',DIM).pack(side='right',padx=8)
        line=box(body,padx=12,pady=5)
        self.parent=combo(line,[],31)
        self.parent.pack(side='left')
        self.parent.bind('<<ComboboxSelected>>',lambda _:self.window())
        self.button=combo(line,['X','Y'],4)
        self.button.pack(side='right')
        self.hint=label(body,'',DIM,9)
        self.hint.pack(anchor='w',pady=(6,3),padx=12)
        row=box(body,padx=12,pady=(0,12))
        self.lo,self.hi=tk.StringVar(),tk.StringVar()
        self.bounds=[field(row,v,width=9) for v in (self.lo,self.hi)]
        self.bounds[0].pack(side='left')
        label(row,'  até  ',DIM).pack(side='left')
        self.bounds[1].pack(side='left')
        self.keep=tk.BooleanVar(value=False)
        if new and self.origin in app.plan and self.origin not in app.rows:
            tk.Checkbutton(body,text='Manter a edição também no movimento original',variable=self.keep,
                bg=P,fg=FG,selectcolor=BG,activebackground=P,activeforeground=GOLD).pack(anchor='w',padx=9,pady=(0,10))
        row=box(w,padx=16,pady=(0,13),color=BG)
        if not new:btn(row,'Remover',self.remove).pack(side='left')
        btn(row,'Criar e editar' if new else 'Aplicar',self.apply,True).pack(side='right')
        btn(row,'Cancelar',w.destroy).pack(side='right',padx=6)
        self.load()
    def load(self):
        app=self.app
        self.key=self.origin if self.create else cd.PREFIX+self.choice.get()
        spec=app.plan.get(self.key,{})
        row=app.rows.get(self.key)
        origin=app.source_key(self.key)
        self.info.config(text=f"{origin}    •    {app.idx[origin][0]} quadros"+(f"    •    {row['acao']} / {row['movimento']}" if row and not self.create else ''))
        if 'autoral' in spec:self.info.config(text=f"Hector autoral   •   {row['duracao']} quadros   •   {row['movimento']}")
        self.parent.config(values=[GUARD]+[v['nome'] for k,v in self.rows.items() if self.create or k!=self.key])
        if self.create:
            i=1
            while cd.PREFIX+f'meu:gesto{i}' in app.rows:i+=1
            self.name.set(f'meu:gesto{i}')
            used={v['botao'] for v in self.rows.values() if v['pai']=='guarda'}
            self.parent.set(row['nome'] if row else GUARD)
            self.button.set('X' if 'X' not in used else 'Y')
        else:
            self.name.set(row['nome'])
            self.parent.set(spec.get('pai',GUARD))
            self.button.set(spec['botao'])
        self.window()
        if not self.create and 'janela' in spec:
            self.lo.set(spec['janela'][0])
            self.hi.set(spec['janela'][1])
    def window(self):
        row=self.app.rows.get(cd.PREFIX+self.parent.get())
        for entry in self.bounds:entry.configure(state='normal' if row else 'disabled')
        self.lo.set('1' if row else '')
        self.hi.set(str(row['duracao']-1) if row else '')
        self.hint.config(text=f"Janela em quadros   ·   1 a {row['duracao']-1}" if row else 'Segure RT, entre em guarda parada e toque o botão.')
    def apply(self):
        app=self.app
        plan=copy.deepcopy(app.plan)
        target=cd.PREFIX+self.name.get().strip()
        require(target not in plan or (not self.create and target==self.key),'Este nome já existe no projeto.')
        spec=app.spec(self.key)
        if not self.create and 'eventos' in plan[self.key]:
            spec['eventos']=plan[self.key]['eventos']
        spec['botao']=self.button.get()
        if self.parent.get()!=GUARD:
            require(self.lo.get().isdigit() and self.hi.get().isdigit(),'Informe os dois quadros da janela.')
            spec.update(pai=self.parent.get(),janela=[int(self.lo.get()),int(self.hi.get())])
        if self.create:
            if not self.keep.get() and self.key not in app.rows:plan.pop(self.key,None)
        else:
            old=self.choice.get()
            plan.pop(self.key)
            for v in plan.values():
                if v.get('pai')==old:v['pai']=target[len(cd.PREFIX):]
        plan[target]=spec
        app.commit(plan,focus=target)
        self.win.destroy()
    def remove(self):
        app=self.app
        name=self.choice.get()
        require(not any(v.get('pai')==name for v in app.plan.values()),'Redirecione ou remova as continuações antes.')
        if msg.askyesno('Comandos CDMF',f'Remover {name} deste projeto?',parent=self.win):
            app.commit({k:v for k,v in app.plan.items() if k!=self.key},focus=app.source_key(self.key))
            self.win.destroy()
    def view(self):
        self.app.show_key(self.key)
        self.win.destroy()
    def browse(self):
        p=fd.askopenfilename(parent=self.win,initialdir=cd.F3,filetypes=[('Lista de comandos','*.json')])
        if p:self.add(Path(p))
    def add(self,path):
        items=cd.from_commands(json.loads(path.read_text('utf-8-sig')))
        require(not (items.keys() & self.app.plan.keys()),'O projeto já contém um dos nomes desta lista.')
        self.app.commit({**self.app.plan,**items},focus=next(iter(items)))
        self.win.destroy()

class Origin:
    """Map an unbound DAR clip to an existing enemy, never to a guessed slot."""
    def __init__(self,app,world=False):
        self.app=app
        self.world=world
        self.key=app.key
        self.targets=cd.enemy.destinations(app.idx,self.key)
        w=self.win=tk.Toplevel(app.root)
        w.title('Animation Gallery   /   Sem vínculo nativo')
        w.configure(bg=BG)
        w.transient(app.root)
        w.resizable(False,False)
        w.grab_set()
        w.bind('<Escape>',lambda _:w.destroy())
        w.geometry(f'+{max(0,app.root.winfo_rootx()+app.root.winfo_width()//2-220)}+{max(0,app.root.winfo_rooty()+90)}')
        top=box(w,padx=16,pady=12,color=BG)
        label(top,self.key,GOLD,15,True).pack(anchor='w')
        n,rig,_,_=app.idx[self.key]
        label(top,f'{cd.enemy.classification(self.key)}  •  {len(rig)//2} ossos  •  quadro 0 a {n}',MINT).pack(anchor='w')
        body=box(box(w,padx=16,pady=(0,12)),padx=14,pady=12)
        if self.targets:
            label(body,f'Destinos  ·  {len(self.targets)} clipes com a mesma hierarquia',FG,10,True).pack(anchor='w')
            self.choice=combo(body,self.targets,38)
            self.choice.pack(fill='x',pady=8)
            self.help=label(body,'',MINT,10)
            self.help.pack(anchor='w')
            self.choice.bind('<<ComboboxSelected>>',self.changed)
            self.changed()
            note=('As rotações usam os tempos do destino. A raiz e os deslocamentos originais são preservados. '
                  'A correção de pose estática é limitada a 22° por osso. '
                  'Revise a pose na prévia e ajuste o intervalo em Inimigos e chefes.')
            if world:note='O destino tem a mesma duração e hierarquia. O clipe de origem fornece as rotações e os deslocamentos. Confira a prévia e ajuste o intervalo em Objetos e Devils.'
            if self.key in app.plan:note+=' As edições desta origem passam para a variante.'
        elif cd.enemy.classification(self.key)=='Sem canais':
            note='A tabela de canais está vazia. Este registro contém uma hierarquia, mas nenhuma pose ou rotação para transferir.'
        else:
            note='Nenhum inimigo ou chefe da tabela de carregamento tem esta hierarquia de ossos. Você pode estudar o clipe e salvar uma variante local. O uso em outra hierarquia exige adaptação do esqueleto.'
            if world:note='Sem destino com a mesma duração e hierarquia nesta categoria. Você pode abrir a prévia ou salvar uma variante local.'
        label(body,note,DIM,10,wraplength=360,justify='left').pack(anchor='w',pady=5)
        bar=box(w,padx=16,pady=(0,14),color=BG)
        if self.targets:btn(bar,'Criar e editar',self.apply,True).pack(side='right')
        btn(bar,'Fechar',w.destroy).pack(side='right',padx=6)
    def changed(self,event=None):
        target=self.choice.get()
        self.help.config(text=f'Duração do destino  ·  quadro 0 a {self.app.idx[target][0]}')
    def apply(self):
        target=self.choice.get()
        app=self.app
        require(target in self.targets,'Selecione uma ação de destino compatível.')
        require(target not in app.plan,'O destino já tem uma edição direta. Escolha outra ação.')
        plan=copy.deepcopy(app.plan)
        origin=plan.pop(self.key,{})
        require(origin.get('source',self.key)==self.key,'Restaure a origem antes de transferir uma animação trocada.')
        n=app.idx[target][0]
        occupied=sorted(v['janela'] for v in cd.enemy.variants(plan).values() if v['alvo']==target)
        gaps=[(a,b) for a,b in zip([0]+[y+1 for x,y in occupied],[x-1 for x,y in occupied]+[n]) if a<=b]
        require(gaps,'O destino já está ocupado em todos os quadros.')
        a,b=max(gaps,key=lambda p:p[1]-p[0])
        name=cd.enemy.group(self.key)+'origem:'+self.key.split('/')[1].lower()
        key=name
        j=1
        while key in plan:
            j+=1
            key=name+'_'+str(j)
        spec=dict(source=self.key,alvo=target,janela=[a,b])
        if origin.get('keys'):spec['keys' if self.world else 'chaves_origem']=origin['keys']
        plan[key]=spec
        app.commit(plan,focus=key)
        app.timeline.set((a+b)//2)
        app.seek()
        self.win.destroy()

class Opponents:
    """Bind an extra clip to frames of a native motion, without changing its event clock."""
    def __init__(self,app,world=False):
        self.app=app
        self.world=world
        groups=cd.enemy.EXTRAS if world else (cd.enemy.PREFIX,)
        self.rows={k:v for k,v in app.rows.items() if k.startswith(groups)}
        self.keys={r['nome']:k for k,r in self.rows.items()}
        self.origin=app.key
        selected=cd.enemy.group(self.origin) in groups
        can_create=selected and cd.enemy.mapped(self.origin)
        self.title='Objetos e Innocent Devils' if world else 'Inimigos e chefes'
        w=self.win=tk.Toplevel(app.root)
        w.title('Animation Gallery   /   '+self.title)
        w.configure(bg=BG)
        w.transient(app.root)
        w.resizable(False,False)
        w.grab_set()
        w.bind('<Escape>',lambda _:w.destroy())
        w.geometry(f'+{max(0,app.root.winfo_rootx()+app.root.winfo_width()//2-250)}+{max(0,app.root.winfo_rooty()+40)}')
        top=box(w,padx=16,pady=12,color=BG)
        label(top,self.title,GOLD,15,True).pack(side='left')
        label(top,f'   {len(cd.enemy.variants(app.plan))} / 128',MINT).pack(side='right')
        bar=box(w,padx=16,pady=(0,12),color=BG)
        if world and self.origin.startswith(('bgobgrwheel','bgobsavezou/')):
            room='clka009' if self.origin.startswith('bgobgrwheel') else 'mcmn000'
            target=room+'/'+self.origin.split('/')[1]
            if target in app.idx:
                row=box(w,padx=16,pady=(0,10),color=BG)
                label(row,'A sala usa '+target,GOLD,10).pack(side='left')
                def open_room():
                    w.destroy()
                    app.show_key(target)
                    app.world_panel()
                btn(row,'Abrir clipe da sala',open_room).pack(side='right')
        if can_create or self.origin in self.rows:
            btn(bar,'Nova a partir da prévia',lambda:self.load(None)).pack(side='right',padx=(14,0))
        elif not self.rows:
            helptext=('Selecione um clipe em Objetos ou Innocent Devils.' if world else 'Selecione um clipe em Inimigos ou Chefes na Gallery.')
            label(box(w,padx=16,pady=(0,14),color=BG),helptext,DIM,10,justify='left').pack()
            return
        if self.rows:
            bar=box(w,padx=16,pady=(0,12),color=BG)
            self.choice=combo(bar,[r['nome'] for r in self.rows.values()],30)
            self.choice.pack(side='left')
            self.choice.bind('<<ComboboxSelected>>',lambda _:self.load(self.keys[self.choice.get()]))
            btn(bar,'Ver na galeria',self.view).pack(side='right',padx=(8,0))
        body=box(box(w,padx=16,pady=(0,12)),padx=12,pady=12)
        self.details=label(body,'',MINT,10,True)
        self.details.pack(anchor='w',pady=(0,10))
        self.name=tk.StringVar()
        label(body,'Nome único   ·   grupo:nome',DIM).pack(anchor='w')
        field(body,self.name,width=42).pack(fill='x',pady=(4,10))
        self.hint=label(body,'',DIM)
        self.hint.pack(anchor='w')
        self.lo,self.hi=tk.StringVar(),tk.StringVar()
        row=box(body,pady=6)
        field(row,self.lo,width=9).pack(side='left')
        label(row,' até ',DIM).pack(side='left')
        field(row,self.hi,width=9).pack(side='left')
        label(body,'A variante assume a pose nesse intervalo.\nFora dele, o jogo usa a animação original.',DIM,9,justify='left').pack(anchor='w',pady=4)
        self.notice=label(body,'',GOLD,9,justify='left')
        self.notice.pack(anchor='w')
        row=box(w,padx=16,pady=(0,12),color=BG)
        self.remove_btn=btn(row,'Remover',self.remove)
        self.remove_btn.pack(side='left')
        self.apply_btn=btn(row,'Aplicar',self.apply,True)
        self.apply_btn.pack(side='right')
        btn(row,'Cancelar',w.destroy).pack(side='right',padx=6)
        self.load(self.origin if self.origin in self.rows else None if can_create else next(iter(self.rows)))
    def load(self,key):
        self.key=key
        app=self.app
        ref=key or self.origin
        self.target=self.rows[ref]['alvo'] if ref in self.rows else ref
        self.prefix=cd.enemy.group(self.target)
        self.spec=app.spec(ref)
        n=app.idx[self.target][0]
        if key:
            self.choice.set(self.rows[key]['nome'])
            self.name.set(self.rows[key]['nome'])
            a,b=app.plan[key]['janela']
        else:
            if self.rows:self.choice.set('')
            i=1
            while any(p+f'meu:variante{i}' in app.plan for p in cd.enemy.PREFIXES):i+=1
            self.name.set(f'meu:variante{i}')
            a,b=0,n
        self.lo.set(a)
        self.hi.set(b)
        self.details.config(text=self.target+('    →    '+self.rows[key]['movimento'] if key else '    →    nova variante'))
        self.hint.config(text=f'Intervalo da animação original   ·   0 a {n}')
        self.apply_btn.config(text='Aplicar' if key else 'Criar e editar')
        self.remove_btn.config(state='normal' if key else 'disabled')
        self.notice.config(text='As chaves atuais passam para a nova variante.' if self.target in app.plan else '')
    def apply(self):
        plan=copy.deepcopy(self.app.plan)
        name=self.prefix+self.name.get().strip()
        require(name==self.key or name not in plan,'Nome repetido.')
        require(self.lo.get().isdigit() and self.hi.get().isdigit(),'Informe o primeiro e o último quadro.')
        if self.key:plan.pop(self.key)
        else:plan.pop(self.target,None)
        plan[name]=dict(self.spec,alvo=self.target,janela=[int(self.lo.get()),int(self.hi.get())])
        self.app.commit(plan,focus=name)
        self.win.destroy()
    def view(self):
        require(self.key,'Escolha uma variante da lista.')
        self.app.show_key(self.key)
        self.win.destroy()
    def remove(self):
        if self.key and msg.askyesno(self.title,'Remover esta variante do projeto?',parent=self.win):
            self.app.commit({k:v for k,v in self.app.plan.items() if k!=self.key},focus=self.target)
            self.win.destroy()
