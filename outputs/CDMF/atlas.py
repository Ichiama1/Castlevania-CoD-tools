"""Inspeção de capturas estáticas. Requer somente Python e Tk."""
import math,json,tkinter as tk
from tkinter import ttk
from pathlib import Path
D=json.loads(Path(__file__).with_name('Hector.json').read_text('utf8'))
N=D['nodes']
P=D['poses']+json.loads(Path(__file__).with_name('Simulacoes.json').read_text('utf8'))
C=D['chains']
measured=D['vigilia_test']
P.append(dict(measured,label='0x3D83   ·   tick 45',reference=None))
BG='#0e141f';PANEL='#172131';INK='#eaf2fc';MUTE='#a4b5ce';AQUA='#71dcd0';GOLD='#f4c583';LILAC='#dca0ff';BLUE='#8cbcff'
def color(i):
    return GOLD if i>=29 else LILAC if i in (6,7,12,13) else BLUE if i in (10,15) else AQUA
def label(parent,text,fg=INK,size=10,bold=False,**kw):
    a=tk.Label(parent,text=text,bg=parent['bg'],fg=fg,font=('Segoe UI',size,'bold' if bold else 'normal'),anchor='w',justify='left',**kw)
    a.pack(fill='x',pady=4)
    return a
def panel(parent,side,expand=False,bg=PANEL):
    p=tk.Frame(parent,bg=bg,padx=15,pady=10)
    p.pack(side=side,fill='both' if expand else 'y',expand=expand)
    return p
def fmt(x):return f'{x:.2f}'.replace('.',',')
class Atlas:
    def __init__(self,win):
        win.title('CDMF   /   Atlas de Hector')
        win.geometry('1140x720')
        win.minsize(990,640)
        win.configure(bg=BG)
        self.angle=-.52
        self.j=16
        self.zoom=1
        top=tk.Frame(win,bg=BG,padx=17,pady=10)
        top.pack(fill='x')
        self.choice=ttk.Combobox(top,width=30,state='readonly',font=('Segoe UI',11),values=[('Teste %02d   '%i if i<16 else 'Sim.   ·   ' if 'fk' in p else 'Jogo   ·   ')+p['label'] for i,p in enumerate(P)])
        self.choice.pack(side='right',pady=4)
        self.choice.current(6)
        self.choice.bind('<<ComboboxSelected>>',self.update)
        label(top,'CDMF   /   Hector     ·     Esqueleto',GOLD,15,True)
        left=panel(win,'left')
        label(left,'33 NÓS     /     0x0A18',MUTE,10,True)
        self.list=tk.Listbox(left,bg=PANEL,fg=INK,selectbackground='#304668',selectforeground=INK,bd=0,exportselection=0,highlightthickness=0,activestyle='none',font=('Segoe UI',10),width=27)
        bar=ttk.Scrollbar(left,command=self.list.yview)
        bar.pack(side='right',fill='y')
        self.list.configure(yscrollcommand=bar.set)
        self.list.pack(fill='both',expand=True,side='left')
        for n in N:
            i=n['id']
            self.list.insert('end',f"  {i:02d}    {n['name']}")
            self.list.itemconfig(i,fg=color(i))
        self.list.bind('<<ListboxSelect>>',self.pick)
        right=panel(win,'right')
        right.configure(width=294)
        right.pack_propagate(False)
        label(right,'NÓ SELECIONADO',MUTE,9,True)
        self.title=label(right,'',GOLD,13,True)
        self.desc=label(right,'',INK,10,wraplength=258)
        label(right,'CADEIA DE IK',MUTE,9,True)
        self.chain=label(right,'',AQUA,10,wraplength=258)
        label(right,'POSIÇÃO RELATIVA À RAIZ',MUTE,9,True)
        self.coords=label(right,'')
        self.origin=label(right,'CAPTURA DO PORT',MUTE,9,True)
        self.info=label(right,'',INK,10,wraplength=256)
        self.center=panel(win,'left',True,BG)
        controls=tk.Frame(self.center,bg=BG)
        controls.pack(side='bottom',fill='x')
        tk.Button(controls,text='Centrar',command=self.reset,bg='#304668',fg=INK,bd=0,padx=10,pady=4).pack(side='right')
        label(controls,'Arraste para girar   ·   Roda para ampliar',MUTE,9)
        for text,tint in [('Corpo',AQUA),('Alvo',GOLD),('Guia',LILAC),('Auxiliar',BLUE)]:
            tk.Label(self.center,text='  ●  '+text+'   ',bg=BG,fg=tint,font=('Segoe UI',10)).pack(side='left',anchor='n')
        self.canvas=tk.Canvas(self.center,bg=BG,highlightthickness=0)
        self.canvas.place(x=0,y=32,relwidth=1,relheight=1,height=-70)
        self.canvas.bind('<Configure>',self.draw)
        self.canvas.bind('<ButtonPress-1>',self.start)
        self.canvas.bind('<B1-Motion>',self.turn)
        self.canvas.bind('<ButtonRelease-1>',self.click)
        self.canvas.bind('<MouseWheel>',self.scale)
        self.select(16)
    def reset(self):
        self.angle=-.52
        self.zoom=1
        self.draw()
    def scale(self,e):
        self.zoom=min(2,max(.55,self.zoom*1.1**(e.delta/120)))
        self.draw()
    def start(self,e):self.mouse=(e.x,e.y,self.angle)
    def turn(self,e):
        self.angle=self.mouse[2]+(e.x-self.mouse[0])*.012
        self.draw()
    def click(self,e):
        if math.dist(self.mouse[:2],(e.x,e.y))>4:return
        hits=[i for i,(x,y) in enumerate(self.xy) if math.hypot(x-e.x,y-e.y)<12]
        if hits:self.select(hits[(hits.index(self.j)+1)%len(hits)] if self.j in hits else hits[0])
    def pick(self,event):
        if self.list.curselection():self.j=self.list.curselection()[0];self.update()
    def select(self,j):
        self.j=j
        self.list.selection_clear(0,'end')
        self.list.selection_set(j)
        self.list.see(j)
        self.update()
    def update(self,*_):
        j=self.j
        n=N[j]
        pose=P[self.choice.current()]
        x=pose['xyz']
        self.title.configure(text=f"{j:02d}   {n['name']}",fg=color(j))
        p=n['parent']
        desc=f"Pai   {p} · {N[p]['name']}" if p!=None else "Raiz sem pai"
        desc+=f"\nVértices com peso   {n['skin']}\n\nDos 63 clipes de Hector\nRotação   {n['rotation_clips']}     Posição   {n['translation_clips']}"
        self.desc.configure(text=desc)
        self.active=None
        chain='Fora das quatro cadeias diretas.'
        for c in C:
            ids=[c[k] for k in ('start','mid','end','guide','target')]
            if j in ids or (j in (25,26) and j-4==ids[2]):
                self.active=ids
                a,b,e,g,t=ids
                chain=f"{a}   →   {b}   →   {e}\nGuia   {g}      Alvo   {t}\nDistância até o alvo   {fmt(math.dist(x[e],x[t]))}"
        if j in (10,15):chain='Auxiliar do equipamento. A ligação visual depende do clipe e do modelo equipado.'
        self.chain.configure(text=chain)
        self.coords.configure(text='    '.join(k+'  '+fmt(v) for k,v in zip('XYZ',x[j])))
        info=f"Quadro {pose['frame']}\n"
        ref=pose['reference']
        self.origin.configure(text='SIMULAÇÃO DO CDMF' if 'fk' in pose else 'CAPTURA DO PORT')
        if 'fk' in pose:
            info=f"{pose['source']}   ·   tick {pose['frame']}\nCinza   ·   sem IK\nDeslocamento com IK   {fmt(math.dist(x[j],pose['fk'][j]))}\nDistância do pé até o alvo\nD   {fmt(math.dist(x[21],x[29]))}      E   {fmt(math.dist(x[22],x[30]))}"
        elif ref is not None:
            q=pose['quaternion_xyzw'][j]
            q0=P[ref]['quaternion_xyzw'][j]
            angle=2*math.degrees(math.acos(min(1,abs(sum(a*b for a,b in zip(q,q0)))/math.sqrt(sum(a*a for a in q)*sum(a*a for a in q0)))))
            info+=f"Base em cinza   ·   {P[ref]['label']}\nDeslocamento   {fmt(math.dist(x[j],P[ref]['xyz'][j]))}\nGiro global   {fmt(angle)}°"
        elif 'gaps' in pose:
            info+=f"0x3D83 em repouso   ·   tick 45\nDistância do pé até o alvo\nD   {fmt(pose['gaps'][0])}      E   {fmt(pose['gaps'][1])}\nErro da prévia neste nó\n{fmt(pose['position_error'][j])} un.   ·   {fmt(pose['angle_error_degrees'][j])}°"
        else:info+=f"Y da sola no cenário\nD   {fmt(pose['soles'][0])}      E   {fmt(pose['soles'][1])}\nChão em Y = 0. Altura negativa indica elevação."
        self.info.configure(text=info)
        self.draw()
    def draw(self,*args):
        c=self.canvas
        c.delete('all')
        w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<30:return
        pose=P[self.choice.current()]
        x=pose['xyz']
        co,si=math.cos(self.angle),math.sin(self.angle)
        extent=list(x)+pose.get('fk',[])
        s=min(w/max(440,2.35*max(abs(a*co-z*si) for a,b,z in extent)),h/max(425,2.24*max(abs(b+171) for a,b,z in extent)))*self.zoom
        def proj(x):return [(w/2+(a*co-z*si)*s,h/2+(b+171)*s) for a,b,z in x]
        self.xy=proj(x)
        for i in range(-3,4):
            y=h/2+(171+8*i)*s
            c.create_line(10,y,w-10,y,fill='#18283a' if i else '#30415b')
        for i in range(-7,8):
            y=self.xy[0][1]
            c.create_line(w/2+i*30,y-24*s,w/2+i*48,y+24*s,fill='#19293a')
        def body(nodes,ghost):
            for i,n in enumerate(N):
                if i in (0,1) or color(i)!=AQUA:continue
                col='#3e4c61' if ghost else GOLD if self.active and i in self.active and n['parent'] in self.active else AQUA
                c.create_line(*nodes[i],*nodes[n['parent']],width=6 if ghost else 4,fill=col,capstyle='round')
        if pose['reference']!=None:body(proj(P[pose['reference']]['xyz']),True)
        if 'fk' in pose:body(proj(pose['fk']),True)
        body(self.xy,False)
        for e,t in ((21,29),(22,30),(27,31),(28,32)):
            if math.dist(x[e],x[t])>1:c.create_line(*self.xy[e],*self.xy[t],fill=GOLD,dash=(5,5))
        for ch in C:
            c.create_line(*self.xy[ch['guide']],*self.xy[ch['mid']],fill=LILAC,dash=(3,3))
        for i,(u,v) in enumerate(self.xy):
            col=color(i)
            if col==GOLD:c.create_rectangle(u-8,v-8,u+8,v+8,outline=col,width=2)
            elif col==LILAC:c.create_polygon(u,v-6,u+6,v,u,v+6,u-6,v,fill=col)
            else:c.create_oval(u-4,v-4,u+4,v+4,fill=col,outline=BG)
            if (col!=AQUA or i in (16,17,23,24,0)) and i!=self.j:
                c.create_text(u+12,v-9,text=str(i),fill=col,anchor='w',font=('Segoe UI',9,'bold'))
        u,v=self.xy[self.j]
        c.create_oval(u-11,v-11,u+11,v+11,outline=INK,width=2)
        c.create_text(u-14,v-12,text=f'{self.j:02d}',anchor='e',fill=INK,font=('Segoe UI',12,'bold'))
if __name__=='__main__':
    win=tk.Tk()
    atlas=Atlas(win)
    win.mainloop()
