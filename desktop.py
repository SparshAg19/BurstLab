"""BurstLab native desktop application. Run with python desktop.py."""
import json
import os
import multiprocessing as mp
import re
import time
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import numpy as np
import pandas as pd
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from burstlab.reporting.gallery import Gallery
from scripts.study import replay, simpy
from burstlab.stats.study import inference

ROOT = Path(__file__).resolve().parent
DATA = ROOT / 'docs/evidence/wide'
CACHE = ROOT / 'data/cache/study'
LOCAL = ROOT / 'results/desktop'
FOLLOW = ROOT / 'docs/evidence/reuse_v1'
FOLLOW_CACHE = ROOT / 'data/cache/reuse_v1'
CASES={'Recorded':('normal','original'), 'Uniform':('normal','uniform'),
       'Sudden':('sudden','original'), 'Bursty':('bursty','original'),
       'Overloaded':('overloaded','original')}
HOST = {'Alpine':'image1','Slim':'image0','Standard':'image2','4 cores':'small','Flat cost':'flat_cost'}
NAMES = dict(adaptive='Original AIMD',fixed='Fixed K',cidre='CIDRE',iluvatar='Ilúvatar',
             kpa='Knative KPA',rate='Launch rate',cpu='CPU feedback',off='Feedback off',
             race='Always race',threshold0='1.1 / 1.4',threshold1='1.2 / 1.8',threshold2='1.4 / 2.2',
             reuse='BurstLab',reuse_fixed='Reuse fixed')
METRICS = {
    'P95 latency':('p95','s'), 'P99 latency':('p99','s'), 'Throughput':('throughput','req/s'),
    'Failure rate':('failure_pct','%'), 'SLO violations':('slo_violation_pct','%'),
    'Cold starts':('cold_count','starts'), 'Startup time':('cold_mean','ms'),
    'Queue time':('queue_mean','ms'), 'CPU usage':('cpu_pct','%'),
    'Mean memory':('memory_pct','%'), 'Peak memory':('peak_memory_pct','%')}
BG, PANEL, SURF, RULE = '#121621','#1b2130','#262e40','#343e54'
FG, MUTED, LILAC, SKY, MINT, PEACH = '#eef1fa','#aebbd2','#b8aff8','#80bdeb','#83d8c4','#f6bd92'
FONT, MONO = 'Segoe UI','Consolas'
PAGES = ['Results','Graphs','Docker','Statistics','Experiments','Walkthrough','Reading list']


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def folder(host, load, timing):
    return DATA / HOST[host] / load.lower() / ('original' if timing=='Recorded' else 'uniform')


def execute(path, windows, seeds, events, stop, case='Recorded'):
    """Replay the frozen settings against the prepared trace. No Tk calls in worker."""
    try:
        if simpy is None:
            raise RuntimeError('SimPy is required to replay the trace.')
        follow=path==FOLLOW
        cfg=read(path/'settings.json')
        cache=FOLLOW_CACHE if follow else CACHE
        spec=read(cache/'manifest.json')
        if not follow:
            spec=spec['windows']
        expected=cfg['test_windows'] if follow else read(DATA/'manifest.json')['windows']
        if spec!=expected:
            raise ValueError('Prepared windows differ from the archived study.')
        chosen=cfg['selected'] if follow else {k:v for k,v in cfg['selected'].items() if k in list(NAMES)[:6]}
        load,timing=CASES[case] if follow else (path.parent.name,path.name)
        work = [w for w in spec if w['name'] in windows]
        if len(work)!=len(windows):
            raise ValueError('Missing test windows')
        out = LOCAL / datetime.now().strftime('%Y-%m-%d_%H-%M-%S-%f')
        out.mkdir(parents=True,exist_ok=False)
        rows = []
        for win in work:
            for seed in seeds:
                if stop.is_set():
                    events.put(('cancel',None))
                    return
                rows.extend(replay((cache,win,cfg,seed,chosen,out,load,timing=='uniform'), capture_graphs=True))
                events.put(('step',len(rows)//len(chosen)))
        df = pd.DataFrame(rows)
        if stop.is_set():
            events.put(('cancel',None))
            return
        meta = dict(profile='BurstLab study' if follow else path.parent.parent.name,load=load,timing=timing,
                    windows=windows,seeds=seeds,settings=dict(cfg,selected=chosen,seeds=seeds))
        (out/'run.json').write_text(json.dumps(meta,indent=2))
        if len(windows)>1:
            if follow:
                from scripts.reuse_study import compare
                stats=[compare(df,k) for k in chosen if k!='reuse']
            else:
                stats=[inference(df)]
            pd.DataFrame(stats).to_csv(out/'inference.csv',index=False)
        df.to_csv(out/'pending.csv',index=False)
        (out/'pending.csv').rename(out/'metrics.csv')
        events.put(('done',out))
    except Exception as error:
        events.put(('error',str(error)))


def box(parent, color=None, **kw):
    return tk.Frame(parent,bg=color or parent['bg'],**kw)


def label(parent,text,size=10,color=FG,bold=False,mono=False,**kw):
    return tk.Label(parent,text=text,fg=color,bg=parent['bg'],bd=0,anchor='w',
                    font=(MONO if mono else FONT,size,'bold' if bold else 'normal'),**kw)


def button(parent,text,fn,active=False,primary=False):
    bg = MINT if primary else '#373754' if active else parent['bg']
    b = tk.Button(parent,text=text,command=fn,relief='flat',borderwidth=0,
                  highlightthickness=0,bg=bg,fg=BG if primary else LILAC if active else MUTED,
                  font=(FONT,10,'bold'),padx=13,pady=8,activebackground=SURF,
                  activeforeground=FG,cursor='hand2')
    b.bind('<Enter>',lambda e:b.configure(bg='#a3e5d6' if primary else '#343d53'))
    b.bind('<Leave>',lambda e:b.configure(bg=bg))
    return b


def pixel(c,x,y,n=2,color=MINT,mode=1):
    for j,row in enumerate(['  aaaaaaaaaa  ',' abbbbbbbbbba ',' ab........ba ',' ab........ba ',
                            ' ab........ba ',' ab........ba ',' ab........ba ',' ab........ba ',
                            ' abbbbbbbbbba ','  aaaaaaaaaa  ','     aa       ',' aaaaaaaaaaaa ',
                            ' bbbbaaaabbcb ']):
        for i,ch in enumerate(row):
            if ch!=' ':
                c.create_rectangle(x+i*n,y+j*n,x+(i+1)*n,y+(j+1)*n,
                                   fill={'a':'#847ebe','b':LILAC,'c':color,'.':BG}[ch],outline='')
    for i,j in [[(4,5),(6,5),(8,5)],[(4,3),(5,4),(6,5),(5,6),(4,7),(8,7),(9,7)],[(4,4),(9,4),(5,6),(6,7),(7,7),(8,6)]][mode]:
        c.create_rectangle(x+i*n,y+j*n,x+(i+1)*n,y+(j+1)*n,fill=color,outline='')


class Plot:
    """Embedded chart with point inspection, animation and vector export."""
    def __init__(self, parent,title,subtitle,margin=.24):
        bar=box(parent)
        bar.pack(fill='x')
        label(bar,title,13,FG,True).pack(side='left')
        for ext in ['PNG','SVG']:
            b=button(bar,ext,lambda x=ext:self.save(x))
            b.configure(font=(MONO,9),padx=6,pady=3)
            b.pack(side='right')
        label(parent,subtitle,9,MUTED).pack(fill='x',pady=(4,2))
        self.title=title
        self.fig=Figure(figsize=(3,2),dpi=100,facecolor=PANEL)
        self.fig.subplots_adjust(left=margin,bottom=.14,right=.94,top=.95)
        self.ax=ax=self.fig.add_subplot(facecolor=PANEL)
        for s in ax.spines.values():
            s.set_visible(False)
        ax.tick_params(colors=MUTED,length=0,labelsize=10,pad=8)
        ax.grid(axis='x',color=RULE,linewidth=.8)
        ax.set_axisbelow(True)
        ax.xaxis.set_major_locator(MaxNLocator(5))
        self.canvas=FigureCanvasTkAgg(self.fig,parent)
        self.widget=self.canvas.get_tk_widget()
        self.widget.configure(bg=PANEL,highlightthickness=0)
        self.widget.pack(fill='both',expand=True)
        self.items=[]
        self.anim=[]
        self.tip=ax.annotate('',(0,0),xytext=(6,8),textcoords='offset points',color=BG,
                             bbox=dict(boxstyle='round,pad=.45',fc=FG,ec='none'),fontsize=9,zorder=20)
        self.tip.set_visible(False)
        self.widget.plot=self
        self.canvas.mpl_connect('motion_notify_event',self.hover)
        self.canvas.mpl_connect('button_press_event',self.click)
        self.canvas.mpl_connect('figure_leave_event',self.hover)

    def hover(self,e):
        if not self.widget.winfo_exists():
            return
        for mark,msg,action in reversed(self.items):
            if e.inaxes==self.ax and mark.contains(e)[0]:
                self.tip.set_text(msg)
                self.tip.xy=(e.xdata,e.ydata)
                self.tip.set_ha('right' if e.x>self.widget.winfo_width()*.58 else 'left')
                self.tip.set_visible(True)
                self.widget.configure(cursor='hand2' if action else 'crosshair')
                self.canvas.draw_idle()
                return
        if self.tip.get_visible():
            self.tip.set_visible(False)
            self.widget.configure(cursor='')
            self.canvas.draw_idle()

    def click(self,e):
        for mark,_,action in reversed(self.items):
            if action and e.inaxes==self.ax and mark.contains(e)[0]:
                self.widget.after_idle(action)
                break

    def bars(self,y,v,h,color,msg,action=None):
        mark=self.ax.barh(y,v,height=h,color=color)[0]
        self.items.append((mark,msg,action))
        self.anim.append((mark,v))
        return mark

    def show(self):
        start=time.monotonic()
        def frame():
            pct=min(1,(time.monotonic()-start)/.52)
            for mark,value in self.anim:
                mark.set_width(value*(1-(1-pct)**3))
            self.canvas.draw_idle()
            if pct<1 and self.anim:
                self.widget.after(28,frame)
        frame()

    def save(self,ext):
        path=filedialog.asksaveasfilename(defaultextension='.'+ext.lower(),initialfile='BurstLab-'+self.title.split(' ·')[0].replace('/','-')+'.'+ext.lower(),filetypes=[(ext,'*.'+ext.lower())])
        if path:
            for mark,value in self.anim:
                mark.set_width(value)
            self.tip.set_visible(False)
            title=self.ax.set_title(self.title,color=FG,pad=14)
            try:
                self.fig.savefig(path,bbox_inches='tight',dpi=180,facecolor=PANEL)
            except OSError as exc:
                messagebox.showerror('Save chart',str(exc))
            finally:
                title.set_text('')
                self.canvas.draw_idle()

class Desktop(tk.Tk):
    def __init__(self, start_page="Results"):
        super().__init__()
        self.title('BurstLab   /   Serverless scheduling')
        self.geometry('1480x880')
        self.minsize(1100,710)
        self.configure(bg=BG)
        if os.name=='nt':
            self.state('zoomed')
        style=ttk.Style(self)
        style.theme_use('clam')
        style.configure('TCombobox',padding=6,arrowcolor=LILAC,background=SURF,bordercolor=RULE,
                        lightcolor=SURF,darkcolor=SURF)
        style.map('TCombobox',fieldbackground=[('readonly',SURF)],foreground=[('readonly',FG)],
                  selectbackground=[('readonly',SURF)],selectforeground=[('readonly',FG)])
        self.option_add('*TCombobox*Listbox.background',SURF)
        self.option_add('*TCombobox*Listbox.foreground',FG)
        style.configure('Treeview',font=(MONO,10),rowheight=27,background=PANEL,
                        fieldbackground=PANEL,foreground=FG,borderwidth=0)
        style.configure('Treeview.Heading',font=(FONT,9,'bold'),foreground=MUTED,background=SURF,
                        relief='flat',padding=5)
        style.map('Treeview.Heading',background=[('active',RULE)])
        style.map('Treeview',background=[('selected','#393d60')],foreground=[('selected',FG)])
        style.configure('Horizontal.TScrollbar',background=RULE,troughcolor=PANEL,arrowcolor=MUTED,bordercolor=PANEL,lightcolor=RULE,darkcolor=RULE)
        style.configure('Vertical.TScrollbar',background=RULE,troughcolor=PANEL,arrowcolor=MUTED,bordercolor=PANEL,lightcolor=RULE,darkcolor=RULE)
        style.configure('TScrollbar',background=RULE,troughcolor=PANEL,arrowcolor=MUTED,borderwidth=0)
        style.configure('Horizontal.TProgressbar',troughcolor=BG,background=MINT)
        self.events=mp.Queue()
        self.worker=None
        self.status=tk.StringVar(value='Archived study   /   9,600 policy runs')
        self.followcase='Recorded'
        self.host='Alpine'
        self.load='Normal'
        self.timing='Recorded'
        self.scope='Policies'
        self.metric='P95 latency'
        self.selected='reuse'
        self.source='BurstLab study' if (FOLLOW/'metrics.csv').exists() else 'Archive'
        self.seed=self.window=self.method='All'
        self.image='Alpine'
        self.check='P95'
        self.scenario='Traffic burst'
        self.request=4
        self.speed='1×'
        self.running=False
        head=box(self,PANEL,padx=20,pady=13)
        head.pack(fill='x')
        logo=tk.Canvas(head,width=35,height=30,bg=PANEL,highlightthickness=0)
        logo.pack(side='left')
        pixel(logo,1,2)
        label(head,'BurstLab',17,FG,True,True).pack(side='left',padx=(1,24))
        self.tabs={}
        for tab in PAGES:
            b=button(head,tab,lambda x=tab:self.goto(x))
            b.configure(padx=8)
            b.pack(side='left',padx=1)
            self.tabs[tab]=b
        self.runbtn=button(head,'▶   Run replay',self.run_dialog,primary=True)
        self.runbtn.pack(side='right')
        foot=box(self,PANEL,padx=22,pady=7)
        foot.pack(side='bottom',fill='x')
        label(foot,'●   LOCAL    /    HUAWEI R5   ·   DAY 30',9,MINT,mono=True).pack(side='left')
        label(foot,'',9,MUTED,textvariable=self.status).pack(side='right')
        self.main=box(self)
        self.main.pack(fill='both',expand=True,padx=22,pady=(15,14))
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.update_idletasks()
        self.size_mode=self.layout_size()
        self.resize_timer=None
        self.bind('<Configure>',self.resized)
        self.goto(start_page)
        self.after(120,self.poll)

    def layout_size(self):
        height=self.winfo_height()
        return (height<800,height<900,height>915,height>935,self.winfo_width()>1450)

    def resized(self,event):
        if event.widget is not self:
            return
        if self.resize_timer:
            self.after_cancel(self.resize_timer)
        def refresh():
            self.resize_timer=None
            mode=self.layout_size()
            if mode!=self.size_mode:
                self.size_mode=mode
                if self.page in ('Results','Statistics'):
                    self.goto()
        self.resize_timer=self.after(160,refresh)

    def close(self):
        if self.worker and self.worker.is_alive():
            if not messagebox.askyesno('Replay running','Stop the replay and close BurstLab?'):
                return
            self.stop.set()
        self.destroy()

    def goto(self,page=None):
        if hasattr(self,'gallery'):
            self.gallery.chart.pause()
            del self.gallery
            self.title('BurstLab   /   Serverless scheduling')
        if page:
            if getattr(self,'page',None)=='Graphs' and not self.running:
                self.status.set('Archived study   /   9,600 policy runs')
            self.page=page
        for tab,b in self.tabs.items():
            color='#343550' if tab==self.page else PANEL
            b.configure(bg=color,fg=LILAC if tab==self.page else MUTED)
            b.bind('<Leave>',lambda e,c=color:e.widget.configure(bg=c))
        for w in self.main.winfo_children():
            w.destroy()
        self.top=box(self.main)
        self.top.pack(fill='x',pady=(0,15))
        self.titlebox=box(self.top)
        self.titlebox.pack(side='left')
        self.opts=box(self.top)
        self.opts.pack(side='right')
        self.area=box(self.main)
        self.area.pack(fill='both',expand=True)
        [self.results,self.graphs,self.docker,self.statistics,self.experiments,self.walkthrough,self.readings][PAGES.index(self.page)]()

    def heading(self,title,sub):
        label(self.titlebox,sub.upper(),9,LILAC,True,True).pack(anchor='w')
        label(self.titlebox,title,19,FG,True).pack(anchor='w')

    def choice(self,attr,title,values,width=10):
        f=box(self.opts)
        f.pack(side='left',padx=(9,0))
        label(f,title,9,MUTED).pack(anchor='w')
        c=ttk.Combobox(f,values=list(values),state='readonly',width=width,font=(FONT,10))
        c.set(getattr(self,attr))
        c.pack(pady=(3,0))
        def update(_):
            setattr(self,attr,c.get())
            if attr in ('host','source','load','timing'):
                self.window=self.seed=self.method='All'
                self.scope='Policies'
            if attr=='source':
                self.selected='reuse' if self.source!='Archive' else 'adaptive'
            if attr=='host' and self.host!='Alpine':
                self.load,self.timing='Normal','Recorded'
            if attr=='scenario':
                self.request=0
            self.goto()
        c.bind('<<ComboboxSelected>>',update)

    def filters(self):
        local={p.parent.name:p.parent for p in sorted(LOCAL.glob('*/metrics.csv'),reverse=True)}
        extra=['BurstLab study'] if (FOLLOW/'metrics.csv').exists() else []
        if local or extra:
            self.choice('source','Results source',extra+['Archive',*local],25 if self.source not in ('Archive','BurstLab study') else 12)
        if self.source=='BurstLab study':
            if not self.running:
                self.status.set('Follow-up   /   24 new minutes   /   10 seeds per policy')
            self.choice('followcase','Scenario',CASES,13)
            if self.followcase!='Recorded':
                load,timing=CASES[self.followcase]
                return FOLLOW/'stress'/f'{load}_{timing}.csv'
            return FOLLOW
        if self.source=='Archive' and not self.running:
            self.status.set('Archived study   /   9,600 policy runs')
        if self.source!='Archive':
            if not self.running:
                self.status.set('Local replay   /   '+self.source)
            return local[self.source]
        self.choice('host','Profile',HOST,9)
        if self.host=='Alpine':
            self.choice('load','Workload',['Normal','Sudden','Bursty','Overloaded'])
            self.choice('timing','Timing',['Recorded','Uniform'])
        return folder(self.host,self.load,self.timing)

    def pane(self,parent,**kwargs):
        p=box(parent,PANEL,padx=16,pady=14,highlightbackground=RULE,highlightthickness=1)
        p.pack(**kwargs)
        return p

    def split(self,weights):
        f=box(self.area)
        f.pack(fill='both',expand=True)
        f.rowconfigure(0,weight=1)
        parts=[]
        for i,w in enumerate(weights):
            f.columnconfigure(i,weight=w,uniform='part')
            p=box(f,PANEL,padx=15,pady=15,highlightbackground=RULE,highlightthickness=1)
            p.grid(row=0,column=i,sticky='nsew',padx=(0,12 if i<len(weights)-1 else 0))
            parts.append(p)
        return parts

    def table(self,parent,cols,rows,height=6,expand=True):
        frame=box(parent)
        frame.pack(fill='both',expand=expand)
        tree=ttk.Treeview(frame,show='headings',columns=list(range(len(cols))),height=height)
        for i,(name,width) in enumerate(cols):
            tree.heading(i,text=name,anchor='w' if not i else 'center')
            tree.column(i,width=width,minwidth=width,anchor='w' if not i else 'center')
        for row in rows:
            tree.insert('',tk.END,values=row)
        for orient,side,fill,cmd in [('horizontal','bottom','x',tree.xview),('vertical','right','y',tree.yview)]:
            scroll=ttk.Scrollbar(frame,orient=orient,command=cmd)
            scroll.pack(side=side,fill=fill)
            if orient=='horizontal':
                tree.configure(xscrollcommand=scroll.set)
            else:
                tree.configure(yscrollcommand=scroll.set)
        tree.pack(fill='both',expand=True)
        return tree

    def results(self):
        path=self.filters()
        df=pd.read_csv(path if path.is_file() else path/'metrics.csv')
        if self.source=='Archive' and self.host=='Alpine':
            self.choice('scope','Compare',['Policies','Ablations'])
        else:
            self.scope='Policies'
        ctx=f'{self.host}   /   {self.load}   /   {self.timing}'
        if self.source=='BurstLab study':
            ctx='BurstLab study   /   Alpine   /   '+self.followcase
        elif self.source!='Archive':
            meta=read(path/'run.json')
            ctx='Local   /   '+'   /   '.join(meta[x] for x in ('profile','load','timing'))
        self.heading('Policy comparison',ctx)
        keys=[k for i,k in enumerate(NAMES) if (i<6 if self.scope=='Policies' else i<2 or i>=6)]
        revised='reuse' in df.policy.values
        if revised:
            order=['reuse','cidre','adaptive','fixed','iluvatar','kpa','rate','reuse_fixed']
            keys=[k for k in order if k in df.policy.values]
        else:
            keys=[k for k in keys if k in df.policy.values]
        if self.selected not in keys:
            self.selected='reuse' if revised else 'adaptive'
        chosen=self.selected
        ref='adaptive' if chosen=='fixed' else 'fixed'
        if revised:
            ref='reuse' if chosen=='cidre' else 'cidre'
        field,unit=METRICS[self.metric]
        factor=1000 if unit=='ms' else 1
        dp=3 if unit=='s' else 2
        mean=df.groupby('policy').mean(numeric_only=True).loc[keys]
        values=mean[field]*factor
        paired=self.source=='Archive' and self.host=='Alpine'
        other='Uniform' if self.timing=='Recorded' else 'Recorded'
        if paired:
            alt=pd.read_csv(folder(self.host,self.load,other)/'metrics.csv').groupby('policy')[field].mean().loc[keys]*factor
        bottom=self.pane(self.area,side='bottom',fill='x',pady=(12,0))
        line=box(bottom)
        line.pack(fill='x',pady=(0,5))
        label(line,f'Run averages    /    {df.window.nunique()} windows  ×  {df.seed.nunique()} seeds',11,FG,True).pack(side='left')
        button(line,'Inspect runs   →',lambda:self.goto('Experiments')).pack(side='right')
        cols=[('Policy',127),('P95 · s',68),('P99 · s',68),('Req/s',66),('Starts',66),('Setup · ms',85),('Wait · ms',80),('CPU %',62),('RAM %',62),('Peak %',68),('Fail %',62),('SLO %',62)]
        rows=[[NAMES[k]]+[f'{mean.loc[k,m]*(1000 if u=="ms" else 1):.{3 if u=="s" else 2}f}' for m,u in list(METRICS.values())[:3]+list(METRICS.values())[5:]+list(METRICS.values())[3:5]] for k in keys]
        tree=self.table(bottom,cols,rows,min(len(rows),6 if self.winfo_height()>915 else (2 if self.winfo_height()<800 else 3)),False)
        def choose(k):
            self.selected=k
            self.goto()
        tree.bind('<Double-1>',lambda e:choose(keys[tree.index(tree.focus())]) if tree.focus() else None)
        rail,center,right=self.split([17,52,31])
        compact=self.winfo_height()<900
        for i,metric in enumerate(METRICS):
            if i in (0,5,8):
                label(rail,{0:'PERFORMANCE',5:'COLD STARTS',8:'RESOURCES'}[i],9,LILAC,True,True).pack(fill='x',pady=(1,0) if compact else (4,3))
            def change(m=metric):
                self.metric=m
                self.goto()
            b=button(rail,metric,change,metric==self.metric)
            b.configure(anchor='w',padx=6,pady=0 if compact else 6,font=(FONT,9 if compact else 10,'bold'))
            b.pack(fill='x')
        if self.winfo_height()>935:
            desc={'p95':'95th percentile of response time. Failures receive a 5 s penalty.',
                  'p99':'The 99th percentile includes a 5 s failure penalty.',
                  'slo_violation_pct':'Share exceeding one second, including timeouts.',
                  'cold_count':'Admitted starts, including unused speculative starts.',
                  'throughput':'Successful completions per second.'}
            label(rail,desc.get(field,'Each bar shows the mean over the selected paired runs.'),9,MUTED,
                  wraplength=max(112,int(self.winfo_width()*.17)-55),justify='left').pack(side='bottom',anchor='w')
        subtitle=f'{self.timing}   /   thin bars show {other.lower()} timing' if paired else ctx
        plot=Plot(center,self.metric+' · '+unit,subtitle,.23 if self.winfo_width()>1450 else .31)
        ax=plot.ax
        limit=max(values.max(),alt.max() if paired else 0,.01)
        ax.set_xlim(0,limit*1.24)
        ax.set_ylim(len(keys)-.4,-.65)
        ax.set_yticks(range(len(keys)),[NAMES[k] for k in keys])
        for i,k in enumerate(keys):
            color=LILAC if k==chosen else SKY
            v=values[k]
            plot.bars(i,v,.36,color,f'{NAMES[k]}   {v:.{dp}f} {unit}',lambda x=k:choose(x))
            ax.text(v+limit*.025,i,f'{v:.{dp}f}',color=FG,va='center',fontsize=9)
            if paired:
                plot.bars(i+.31,alt[k],.13,'#727e99',f'{other}  {alt[k]:.{dp}f} {unit}',lambda x=k:choose(x))
        ax.get_yticklabels()[keys.index(chosen)].set_color(LILAC)
        plot.show()
        label(center,'Select a bar to inspect its paired differences.',9,MUTED).pack(anchor='w')
        diffs=df.pivot_table(index='window',columns='policy',values=field)
        delta=(diffs[chosen]-diffs[ref])*factor
        u='pp' if unit=='%' else unit
        label(right,NAMES[chosen]+'   vs   '+NAMES[ref],11,FG,True).pack(anchor='w')
        label(right,(f'{delta.mean()*1000:+.2f} ms' if u=='s' else f'{delta.mean():+.{dp}f} {u}'),20,MINT if delta.mean()<0 else PEACH,True,True).pack(anchor='w')
        graph=Plot(right,'By window · '+u,'Left of zero means lower',.19)
        ax=graph.ax
        scale=max(delta.abs().max(),.001)
        ax.set_xlim(-scale*1.2,scale*1.2)
        ax.xaxis.set_major_locator(MaxNLocator(4))
        ax.axvline(0,color=MUTED,lw=1)
        step=3 if len(delta)>16 else 1
        ax.set_yticks(range(0,len(delta),step),list(delta.index)[::step])
        ax.set_ylim(len(delta)-.4,-.6)
        for i,(k,v) in enumerate(delta.items()):
            graph.bars(i,v,.44,MINT if v<0 else PEACH,f'{k}   {v:+.{dp}f} {u}')
            if v==0:
                ax.plot(0,i,'o',color=MUTED,ms=4)
        graph.show()

    def graphs(self):
        self.title('BurstLab   /   Interactive graphs')
        self.gallery=Gallery(self,ROOT/'results',(box,label,button,BG,PANEL,MUTED,MINT,LILAC,FG,SURF))

    def docker(self):
        self.heading('Docker calibration','3,240 launches   /   18 held-out trace checks')
        self.choice('image','Inspect image',['Slim','Alpine','Standard'])
        self.choice('check','Validation metric',['P95','Startup'])
        df=pd.read_csv(DATA/'model_comparison.csv')
        pane=self.pane(self.area,side='bottom',fill='x',pady=(12,0))
        self.table(pane,[('Image',170),('MB',80),('32 starts',94),('Batch error',105),('Setup error',105),('P95 MAE',97),('P95 error',97)],
            [[r.image,f'{r.bytes/1e6:.1f}',f'{r.slowdown32:.2f}×',f'{r.batch_mape:.1f}%',f'{r.start_mape:.1f}%',f'{r.p95_mae_s:.2f} s',f'{r.p95_mape:.1f}%'] for r in df.itertuples()],3)
        label(pane,'Errors are mean absolute percentages, except P95 MAE in seconds. Cached local images only.',9,MUTED).pack(anchor='w',pady=(5,0))
        left,right=self.split([56,44])
        plot=Plot(left,'Startup slowdown','Select a curve to inspect its image.  1× = isolated start.',.12)
        for i,(key,c) in enumerate(zip(['Slim','Alpine','Standard'],[PEACH,LILAC,MINT])):
            curve=pd.read_csv(DATA/HOST[key]/'curve.csv')
            line,=plot.ax.plot(curve.level,curve.fitted,'o-',ms=5,color=c,lw=3 if key==self.image else 1.4,label=key)
            def change(k=key):
                self.image=k
                self.goto()
            plot.items.append((line,key+'   /   '+f'{curve.fitted.iloc[-1]:.2f}× at 32 starts',change))
            for r in curve.itertuples():
                point,=plot.ax.plot(r.level,r.fitted,'o',color=c,ms=4)
                plot.items.append((point,f'{key}  {r.level} starts   {r.fitted:.2f}×',change))
        plot.ax.set_xlabel('Concurrent starts',color=MUTED)
        plot.ax.set_ylabel('Slowdown ratio',color=MUTED)
        plot.ax.legend(frameon=False,labelcolor=FG)
        plot.show()
        checks=pd.read_csv(DATA/HOST[self.image]/'errors.csv')
        checks=checks[checks['sample'].str.endswith('_'+self.check.lower())]
        p=Plot(right,self.image+' · '+self.check+' (s)','Cold path only   /   three development clips',.24)
        for i,r in enumerate(checks.itertuples()):
            for j,(name,val,col) in enumerate([('Docker',r.real_s,SKY),('SimPy',r.predicted_s,LILAC)]):
                mark=p.bars(i+j*.33,val,.28,col,f'{name}  {val:.3f} s')
                if i==0:
                    mark.set_label(name)
        p.ax.set_yticks(np.arange(len(checks))+.16,[f'{r.sample[:4]}  K{r.level}' for r in checks.itertuples()])
        p.ax.set_ylim(6.4,-.5)
        p.ax.legend(frameon=False,labelcolor=FG,loc='lower right',ncol=2)
        p.show()

    def reuse_statistics(self):
        self.heading('BurstLab versus CIDRE','Follow-up   /   Normal recorded arrivals   /   Alpine')
        stats=pd.read_csv(FOLLOW/'inference.csv').set_index('reference')
        r=stats.loc['cidre']
        pane=self.pane(self.area,side='bottom',fill='x',pady=(12,0))
        rows=[[NAMES[k],f'{v.relative_pct:+.2f}',f'{v.difference_s*1000:+.2f}',
               f'{v.lower95_s*1000:+.2f}',f'{v.upper95_s*1000:+.2f}',f'{v.p:.4g}']
              for k,v in stats.iterrows()]
        self.table(pane,[('Reference',145),('Change %',90),('Change ms',100),
                         ('Lower 95%',110),('Upper 95%',110),('Wilcoxon p',115)],rows,4)
        left,right=self.split([64,36])
        plot=Plot(left,'P95 by time window','Mean of ten seeds per minute   /   seconds',.13)
        data=pd.read_csv(FOLLOW/'windows.csv').pivot(index='window',columns='policy',values='p95')
        ax=plot.ax
        for k,c in [('cidre',PEACH),('reuse',MINT)]:
            ax.plot(range(len(data)),data[k],color=c,label=NAMES[k],alpha=.8)
            for i,y in enumerate(data[k]):
                pt,=ax.plot(i,y,'o',ms=5,color=c)
                plot.items.append((pt,f'{data.index[i]}   {NAMES[k]}   {y:.3f} s',None))
        ax.set_xticks(range(0,len(data),3))
        ax.legend(frameon=False,labelcolor=FG)
        plot.show()
        label(right,'P95 DIFFERENCE',10,LILAC,True,True).pack(anchor='w')
        label(right,f'{r.relative_pct:+.2f}%',24,MINT,True,True).pack(anchor='w',pady=9)
        for line in [f'95% CI   [{r.lower95_s:.3f}, {r.upper95_s:.3f}] s',
                     f'Wilcoxon   W = {r.W:g}   p = {r.p:.3g}',
                     '24 windows   /   10 seeds', '10,000 paired bootstrap draws']:
            label(right,line,10,MUTED,mono=True).pack(anchor='w',pady=4)
        label(right,'Reuse explains most of the gain. With the same reuse rule, fixed K matches BurstLab in 23 of 24 windows.',
              11,FG,wraplength=300,justify='left').pack(anchor='w',pady=10)

    def statistics(self):
        if self.source=='BurstLab study' or (self.source!='Archive' and read(LOCAL/self.source/'run.json')['profile'] in ('Reuse study','BurstLab study')):
            return self.reuse_statistics()
        self.heading('AIMD versus tuned fixed K','Archived study   /   paired P95 differences')
        df=pd.read_csv(DATA/'effects.csv')
        for key in ('small','flat_cost'):
            df=pd.concat([df,pd.read_csv(DATA/key/'inference.csv').assign(profile=key)])
        names={v:k for k,v in HOST.items()}
        rows=[[names[r.profile],r.condition,r.timing,f'{1000*r.difference_s:+.2f}',f'{1000*r.lower95_s:.2f}',f'{1000*r.upper95_s:.2f}',f'{r.p:.4f}',f'{r.rank_biserial:.3f}',f'{r.failure_delta_pp:+.3f}'] for r in df.itertuples()]
        pane=self.pane(self.area,side='bottom',fill='x',pady=(12,0))
        self.table(pane,[('Profile',96),('Load',92),('Timing',85),('Δ ms',70),('Lower 95%',90),('Upper 95%',90),('p',62),('Rank biserial',103),('Failure Δ pp',100)],rows,5 if self.winfo_height()>820 else 3)
        left,right=self.split([63,37])
        data=df[df.profile=='image1']
        r=data[(data.condition=='normal')&(data.timing=='original')].iloc[0]
        p=Plot(left,'P95 change · ms','Alpine   /   Negative differences favor AIMD.',.32)
        ax=p.ax
        ax.axvline(0,color=MUTED,lw=1)
        for i,x in enumerate(data.itertuples()):
            c=LILAC if (x.condition,x.timing)==('normal','original') else SKY
            ax.hlines(i,x.lower95_s*1000,x.upper95_s*1000,color=c,lw=2.3)
            point,=ax.plot(x.difference_s*1000,i,'o',color=c)
            p.items.append((point,f'{x.difference_s*1000:+.2f} ms   p = {x.p:.4f}',None))
        ax.set_yticks(range(len(data)),[f'{x.condition} / {x.timing}' for x in data.itertuples()])
        ax.invert_yaxis()
        p.show()
        label(right,'PRIMARY COMPARISON   /   NORMAL',10,LILAC,True,True).pack(anchor='w')
        label(right,f'{1000*r.difference_s:+.2f} ms',25,FG,True,True).pack(anchor='w',pady=6)
        for text in [f'95% CI    [{1000*r.lower95_s:.2f},  {1000*r.upper95_s:+.2f}] ms',
                     f'Wilcoxon    W = {r.W:g}    p = {r.p:.3f}',f'Rank-biserial effect    {r.rank_biserial:.3f}',
                     '8 windows   ×   10 paired seeds','10,000 paired bootstrap draws']:
            label(right,text,10,MUTED,mono=True).pack(anchor='w',pady=4)
        label(right,'No clear P95 benefit',13,PEACH,True).pack(anchor='w',pady=8)
        label(right,'The interval includes both faster and slower responses. Stress tests are exploratory.',10,FG,
              wraplength=308,justify='left').pack(anchor='w')

    def experiments(self):
        path=self.filters()
        self.heading('Experiment browser','Individual policy runs')
        df=pd.read_csv(path if path.is_file() else path/'metrics.csv')
        extra=box(self.area)
        extra.pack(fill='x',pady=(0,12))
        self.opts=extra
        for attr,col in [('method','policy'),('window','window'),('seed','seed')]:
            values=df[col].map(NAMES) if col=='policy' else df[col].astype(str)
            opts=['All']+list(values.unique())
            if getattr(self,attr) not in opts:
                setattr(self,attr,'All')
            self.choice(attr,col.title(),opts,13)
            if getattr(self,attr)!='All':
                df=df[values==getattr(self,attr)]
        button(extra,'Export CSV',lambda:self.save_csv(df),primary=True).pack(side='right')
        button(extra,'Open folder',lambda:os.startfile(path.parent if path.is_file() else path)).pack(side='right',padx=8)
        label(extra,f'{len(df):,} runs',10,MUTED).pack(side='right',padx=8)
        p=self.pane(self.area,fill='both',expand=True)
        rows=[[r.window,r.seed,NAMES[r.policy],r.setting,r.n,r.peak,f'{r.p95:.3f}',f'{r.p99:.3f}',f'{r.throughput:.2f}',r.cold_count,f'{r.failure_pct:.2f}',f'{r.queue_mean*1000:.1f}',f'{r.cpu_pct:.1f}',f'{r.memory_pct:.1f}'] for r in df.itertuples()]
        self.table(p,list(zip(['Window','Seed','Policy','Saved setting','Requests','Peak/s','P95 · s','P99 · s','Req/s','Starts','Fail %','Wait · ms','CPU %','RAM %'],[80,55,135,139,85,65,70,70,65,63,65,88,68,65])),rows)
        bottom=box(p)
        bottom.pack(fill='x')
        label(bottom,'Earlier five-seed SVGs are separate from the study above.',9,MUTED).pack(side='left')
        button(bottom,'Browse SVGs',self.open_svgs).pack(side='right')

    def open_svgs(self):
        self.graph_format='SVG'
        self.goto('Graphs')

    def save_csv(self,df):
        target=filedialog.asksaveasfilename(initialfile='BurstLab-runs.csv',defaultextension='.csv',filetypes=[('CSV','*.csv')])
        if target:
            df.to_csv(target,index=False)

    def readings(self):
        self.heading('Reading list','References from the research report')
        button(self.opts,'Open report',lambda:os.startfile(ROOT/'docs/Full-submission.pdf'),primary=True).pack()
        pane=self.pane(self.area,fill='both',expand=True)
        doc=(ROOT/'docs/Full-submission.md').read_text(encoding='utf8')
        refs=re.findall(r'^\[(\d+)\] (.*?)\[(.*?)\]\((https?://[^)]+)\)',doc,re.M)
        tree=self.table(pane,[('No.',45),('Reference',310),('Publication',570)],[[i,a.strip(),t] for i,a,t,u in refs])
        def open_ref(*_):
            if tree.focus():
                webbrowser.open(refs[tree.index(tree.focus())][3])
        tree.bind('<Double-1>',open_ref)
        tree.bind('<Return>',open_ref)
        label(pane,'Double-click a reference to open the publisher or dataset page.',10,MUTED).pack(anchor='w',pady=6)

    def walkthrough(self):
        self.heading('Cold start replay','Scripted illustration   /   milliseconds')
        self.choice('scenario','Request pattern',EXAMPLES,16)
        self.choice('speed','Speed',['0.5×','1×','2×'],6)
        rows,end=EXAMPLES[self.scenario]
        rack,chart,info=self.split([18,57,25])
        label(rack,'Workers',13,FG,True).pack(anchor='w')
        monitors={}
        for w in sorted({r[0] for r in rows}):
            c=tk.Canvas(rack,height=92,width=100,bg=PANEL,highlightthickness=0,cursor='hand2')
            c.pack(fill='x',pady=4)
            monitors[w]=c
            def cycle(e,key=w):
                ids=[i for i,r in enumerate(rows) if r[0]==key]
                inspect(ids[(ids.index(self.request)+1)%len(ids)] if self.request in ids else ids[0])
            c.bind('<Button-1>',cycle)
        counter=label(rack,'',10,MUTED,mono=True)
        counter.pack(anchor='w')
        label(chart,'Request timeline',13,FG,True).pack(anchor='w')
        leg=box(chart)
        leg.pack(fill='x',pady=9)
        phases=['Queue','Startup','Execution']
        colors=[LILAC,PEACH,SKY]
        for title,color in zip(phases,colors):
            label(leg,'■  '+title,10,color).pack(side='left',padx=(0,16))
        cv=tk.Canvas(chart,width=100,height=100,bg=PANEL,highlightthickness=0,cursor='hand2')
        cv.pack(fill='both',expand=True)
        ctrl=box(chart)
        ctrl.pack(fill='x')
        clock=tk.DoubleVar(value=0)
        playing=True
        stamp=time.monotonic()
        def toggle():
            nonlocal playing
            if clock.get()>=end:
                clock.set(0)
            playing=not playing
        def jump(t):
            nonlocal playing
            playing=False
            clock.set(t)
        play=button(ctrl,'Ⅱ  Pause',toggle,primary=True)
        play.pack(side='left')
        button(ctrl,'↺',lambda:jump(0)).pack(side='left')
        tm=label(ctrl,'',10,FG,mono=True,width=7)
        tm.pack(side='right')
        scale=tk.Scale(ctrl,variable=clock,from_=0,to=end,orient='horizontal',showvalue=False,
                       bg=PANEL,troughcolor=RULE,activebackground=LILAC,highlightthickness=0,
                       bd=0,sliderlength=16)
        scale.pack(fill='x',expand=True,side='left')
        scale.bind('<ButtonPress-1>',lambda e:jump(clock.get()))
        def inspect(i):
            self.request=i
            for child in info.winfo_children():
                child.destroy()
            w,a,b,c,d=rows[i]
            label(info,f'REQUEST   R{i+1:02d}',10,LILAC,True,True).pack(anchor='w')
            label(info,'Worker '+w,17,FG,True).pack(anchor='w',pady=10)
            label(info,'Cold start' if c>b else 'Warm reuse',11,PEACH if c>b else MINT).pack(anchor='w')
            label(info,f'{d-a} ms',23,FG,True,True).pack(anchor='w',pady=12)
            for key,val,col in zip(phases,[b-a,c-b,d-c],colors):
                line=box(info)
                line.pack(fill='x',pady=6)
                label(line,'■  '+key,10,col).pack(side='left')
                label(line,f'{val} ms',10,mono=True).pack(side='right')
            label(info,f'Arrival {a}  →  End {d} ms',10,MUTED).pack(anchor='w',pady=14)
            button(info,'Go to arrival',lambda:jump(a),active=True).pack(anchor='w')
        inspect(self.request)
        def row_height():
            return max(1,(cv.winfo_height()-38)/len(rows))
        cv.bind('<Button-1>',lambda e:inspect(max(0,min(len(rows)-1,int((e.y-30)/row_height())))))
        def tick():
            nonlocal stamp,playing
            t=time.monotonic()
            if playing:
                clock.set(min(end,clock.get()+(t-stamp)*75*float(self.speed[:-1])))
            stamp=t
            v=clock.get()
            if v>=end:
                playing=False
            play.config(text='Ⅱ  Pause' if playing else '▶  Replay' if v>=end else '▶  Play')
            tm.config(text=f'{v:.0f} ms')
            cv.delete('all')
            def x(ms):
                return 70+(cv.winfo_width()-100)*ms/end
            h=row_height()
            cv.create_rectangle(0,30+self.request*h,cv.winfo_width(),30+(self.request+1)*h,fill='#33324c',outline='')
            for step in range(5):
                xx=x(step*end/4)
                cv.create_line(xx,26,xx,cv.winfo_height(),fill=RULE)
                cv.create_text(xx,10,text=str(step*end//4),fill=MUTED,font=(MONO,10))
            for i,(w,a,b,c,d) in enumerate(rows):
                y=30+(i+.5)*h
                cv.create_text(4,y,text=f'R{i+1:02d} {w}',fill=FG,anchor='w',font=(MONO,10))
                for l,r,col in zip([a,b,c],[b,c,d],colors):
                    if min(v,r)>l:
                        cv.create_rectangle(x(l),y-9,x(min(v,r)),y+9,fill=col,outline='')
            cv.create_line(x(v),25,x(v),cv.winfo_height(),fill=FG)
            for w,m in monitors.items():
                own=[r for r in rows if r[0]==w]
                state='Offline' if v<own[0][2] else 'Idle'
                for _,a,b,c,d in own:
                    if b<=v<d:
                        state='Startup' if v<c else 'Running'
                col={'Offline':MUTED,'Idle':MINT,'Startup':PEACH,'Running':SKY}[state]
                m.delete('all')
                pixel(m,2,18,3,col,1 if state=='Running' else 2 if state=='Idle' else 0)
                m.create_text(53,28,text='Worker '+w,fill=FG,font=(FONT,10,'bold'),anchor='w')
                m.create_text(53,50,text=state,fill=col,font=(MONO,10),anchor='w')
            counter.configure(text=f'Queued    {sum(r[1]<=v<r[2] for r in rows)}\nFinished  {sum(r[-1]<=v for r in rows)}')
            cv.after(32 if playing else 100,tick)
        tick()

    def run_dialog(self):
        if self.running:
            if messagebox.askyesno('Stop replay','Stop after the current seed completes?'):
                self.stop.set()
            return
        follow=self.source=='BurstLab study' or (self.source not in ('Archive','BurstLab study') and read(LOCAL/self.source/'run.json')['profile'] in ('Reuse study','BurstLab study'))
        cache=FOLLOW_CACHE if follow else CACHE
        if not (cache/'manifest.json').exists():
            messagebox.showerror('Trace missing','Run python -m scripts.reserve_reuse' if follow else 'Run python -m scripts.prepare_study')
            return
        win=tk.Toplevel(self,bg=PANEL)
        win.transient(self)
        win.resizable(False,False)
        win.title('Run SimPy replay')
        win.geometry(f'+{self.winfo_rootx()+self.winfo_width()//2-230}+{self.winfo_rooty()+115}')
        win.grab_set()
        body=box(win,padx=24,pady=22)
        body.pack()
        label(body,'Run a new replay',17,FG,True).pack(anchor='w')
        label(body,'BurstLab study / Eight policies / 24 windows' if follow else 'Huawei R5 · Six policies · Frozen validation settings',10,MUTED).pack(pady=(5,16))
        def combo(title,values,value):
            row=box(body)
            row.pack(fill='x',pady=6)
            label(row,title).pack(side='left')
            c=ttk.Combobox(row,values=values,width=23,state='readonly',font=(FONT,10))
            c.set(value)
            c.pack(side='right')
            return c
        host=combo('Profile',list(HOST),self.host)
        load=combo('Workload',['Normal','Sudden','Bursty','Overloaded'],self.load)
        timing=combo('Timing',['Recorded','Uniform'],self.timing)
        windows=[w['name'] for w in read(DATA/'manifest.json')['windows'] if w['name'].startswith('test')]
        if follow:
            case=combo('Scenario',list(CASES),self.followcase)
            windows=[w['name'] for w in read(FOLLOW/'settings.json')['test_windows']]
            host.set('Alpine')
            host.configure(state='disabled')
        seeds=read(folder('Alpine','Normal','Recorded')/'settings.json')['seeds']
        window=combo('Test minute',['All windows',*windows],'test02' if follow else 'test2')
        seed=combo('Random seed',['All seeds',*seeds],seeds[0])
        def limit(*_):
            if follow:
                load.master.pack_forget()
                timing.master.pack_forget()
                return
            for field,value in [(load,'Normal'),(timing,'Recorded')]:
                if follow or host.get()!='Alpine':
                    field.set(value)
                    field.configure(state='disabled')
                else:
                    field.configure(state='readonly')
        host.bind('<<ComboboxSelected>>',limit)
        limit()
        label(body,'New results are stored in results/desktop.\nFull replays may take several minutes.',10,MUTED,justify='left').pack(anchor='w',pady=14)
        def start():
            path=FOLLOW if follow else folder(host.get(),load.get(),timing.get())
            ws=windows if window.current()==0 else [window.get()]
            ss=seeds if seed.current()==0 else [int(seed.get())]
            win.destroy()
            if follow:
                self.followcase=case.get()
            self.launch(path,ws,ss)
        button(body,'▶   Start simulation',start,primary=True).pack(fill='x')

    def launch(self,path,windows,seeds):
        self.running=True
        self.total=len(windows)*len(seeds)
        self.stop=mp.Event()
        self.runbtn.config(text='■   Stop replay',bg=PEACH)
        self.status.set(f'Running SimPy    0 / {self.total} paired batches')
        self.worker=mp.Process(target=execute,args=(path,windows,seeds,self.events,self.stop,self.followcase),daemon=True)
        self.worker.start()

    def poll(self):
        while not self.events.empty():
            kind,value=self.events.get()
            if kind=='step':
                self.status.set(f'Running SimPy    {value} / {self.total} paired batches')
                continue
            self.running=False
            self.runbtn.configure(text='▶   Run replay',bg=MINT)
            if kind=='done':
                self.source=value.name
                self.graph_format='Local'
                self.last_graph=(value/'run.json').relative_to(ROOT/'results')
                self.scope='Policies'
                self.metric='P95 latency'
                self.selected='reuse'
                self.window=self.seed=self.method='All'
                self.status.set('Saved    /    results/desktop/'+value.name)
                self.goto('Results')
            elif kind=='cancel':
                self.status.set('Replay cancelled. Incomplete runs are excluded.')
            else:
                self.status.set('Replay stopped')
                messagebox.showerror('Simulation error',value)
        if self.running and self.worker.exitcode is not None and self.events.empty():
            self.running=False
            self.runbtn.config(text='▶   Run replay',bg=MINT)
            self.status.set('Replay ended unexpectedly. Check the Python installation.')
        self.after(120,self.poll)


EXAMPLES = {
    'Traffic burst':([('A',0,0,86,150),('B',12,12,110,185),('C',25,25,126,200),('D',39,39,132,220),
                      ('A',70,150,150,211),('B',96,185,185,251),('C',134,200,200,278),('D',168,220,220,306),
                      ('A',216,216,216,289),('B',267,267,267,349)],400),
    'Warm reuse':([('A',0,0,88,145),('A',160,160,160,217),('A',239,239,239,296),
                   ('A',322,322,322,379),('A',410,410,410,467),('A',510,510,510,567)],600),
    'Queue buildup':([('A',0,0,60,148),('B',10,10,80,172),('A',20,148,148,235),
                      ('B',34,172,172,262),('A',51,235,235,318),('B',58,262,262,353),
                      ('A',68,318,318,405),('B',84,353,353,444)],500)
}

if __name__=='__main__':
    mp.freeze_support()
    import sys
    Desktop('Graphs' if '--graphs' in sys.argv else 'Results').mainloop()

