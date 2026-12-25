"""Native Matplotlib plots for the desktop Graphs workspace."""
import time
import tkinter as tk
from tkinter import filedialog, messagebox

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator, PercentFormatter
from matplotlib.patches import Rectangle

from .series import COLORS, TITLES, load_series

LABELS = {
    "controller": ("Seconds since first request", "P95 by arrival second (s)"),
    "latency": ("Response time (s)", "Cumulative share of requests"),
    "tradeoff": ("Successful requests / s", "Failures (%)"),
    "curve": ("Concurrent starts", "Slowdown vs isolated start (×)"),
}


class LiveChart:
    def __init__(self, parent, theme):
        self.box,label,button,bg,self.panel,self.muted,mint,lilac,self.text,self.surface=theme
        self.button=button
        self.frame = self.box(parent)
        self.frame.pack(fill="both", expand=True)
        self.controls = self.box(self.frame)
        self.controls.pack(side="bottom",fill="x",pady=(8,0))
        self.play=button(self.controls,"Ⅱ   Pause",self.toggle,active=True)
        self.play.pack(side="left")
        button(self.controls,"↺",self.restart).pack(side="left")
        self.slider = tk.Scale(self.controls, from_=0,to=1000,showvalue=False,orient="horizontal",
                               bg=self.panel, troughcolor=self.surface,activebackground=mint,
                               highlightthickness=0,bd=0,sliderlength=15,width=10)
        self.slider.pack(side="left",fill="x",expand=True,padx=8)
        self.slider.bind("<ButtonPress-1>",self.scrub)
        self.slider.bind("<B1-Motion>",self.scrub)
        self.elapsed=label(self.controls,"",10,mint,mono=True,width=9)
        self.elapsed.pack(side="left")
        button(self.controls,"Reset zoom",self.reset).pack(side="left")
        for ext in ("SVG","PNG"):
            button(self.controls,ext,lambda x=ext:self.save(x)).pack(side="left")
        self.hint=label(self.frame,"",9,self.muted)
        self.hint.pack(side="bottom",fill="x",pady=(4,0))
        self.readout=label(self.frame,"",10,self.text,mono=True)
        self.readout.pack(side="bottom",fill="x",pady=(4,0))
        self.legend=self.box(self.frame)
        self.legend.pack(fill="x")
        self.fig=Figure(figsize=(4,3),dpi=100,facecolor=self.panel)
        self.canvas=FigureCanvasTkAgg(self.fig,self.frame)
        self.widget=self.canvas.get_tk_widget()
        self.widget.configure(bg=self.panel,highlightthickness=0,cursor="crosshair")
        self.widget.pack(fill="both",expand=True)
        self.timer=None
        self.data=[]
        self.ax=None
        self.at=1
        for name,fn in (("button_press_event",self.down),("button_release_event",self.up),
                        ("motion_notify_event",self.motion),("scroll_event",self.wheel),
                        ("figure_leave_event",self.leave)):
            self.canvas.mpl_connect(name,fn)
        self.widget.bind("<space>",lambda e:self.toggle())
        self.widget.bind("<Escape>",lambda e:self.reset())

    def clear(self,msg=""):
        self.pause()
        self.ax=None
        self.fig.clear()
        self.data=[]
        for w in self.legend.winfo_children():
            w.destroy()
        self.readout.configure(text="")
        self.hint.configure(text="")
        self.controls.pack_forget()
        if msg:
            self.fig.text(.5,.5,msg,ha="center",va="center",color=self.muted,wrap=True)
        self.canvas.draw_idle()

    def load(self,path,kind,choice,context):
        self.clear()
        self.data=load_series(path,kind,choice)
        self.kind=kind
        self.title=TITLES[kind]
        self.context=context
        self.ax=ax=self.fig.add_subplot(facecolor=self.panel)
        self.fig.subplots_adjust(left=.109,right=.91 if kind=="controller" else .97,bottom=.165,top=.93)
        second=ax.twinx() if kind=="controller" else None
        for a in [ax]+([second] if second else []):
            a.tick_params(colors=self.muted,labelsize=10,length=0,pad=8)
            for spine in a.spines.values():
                spine.set_visible(False)
            a.yaxis.set_major_locator(MaxNLocator(7,integer=a is second))
        ax.set_xlabel(LABELS[kind][0],color=self.muted,labelpad=9)
        ax.set_ylabel(LABELS[kind][1],color=COLORS[0] if second else self.muted,labelpad=8)
        ax.xaxis.set_major_locator(MaxNLocator(9,integer=kind=="curve"))
        if second:
            second.set_ylabel("K after startup", color=COLORS[3],labelpad=10)
            second.tick_params(colors=COLORS[3])
            ax.tick_params(axis="y",colors=COLORS[0])
        ax.grid(color="#343e54",alpha=.65,lw=.7)
        ax.set_axisbelow(True)
        self.lines=[]
        for i,s in enumerate(self.data):
            a=second if s.right else ax
            dots=s.style=="dots"
            mark,=a.plot(s.x,s.y,marker="o" if dots else None,ms=9 if kind=="tradeoff" else 6,
                         linestyle="none" if dots else "-",color=s.color,lw=1.9,
                         drawstyle="steps-post" if s.style=="step" else "default",
                         label=s.name,zorder=4 if dots else 2)
            self.lines.append(mark)
            b=self.button(self.legend,"●  "+s.name,lambda j=i:self.visibility(j))
            b.configure(padx=7,pady=4,font=("Segoe UI",9,"bold"),fg=s.color)
            b.grid(row=i//4,column=i%4,sticky="w")
        if kind=="latency":
            ax.set_ylim(-.025,1.04)
            ax.yaxis.set_major_formatter(PercentFormatter(1))
        if kind=="tradeoff":
            ax.margins(x=.13,y=.17)
            ax.ticklabel_format(useOffset=False,axis="both")
        if second:
            second.margins(y=.09)
        self.full=ax.get_xlim()
        ax.set_xlim(self.full)
        for a in self.fig.axes:
            a.set_ylim(a.get_ylim())
        self.start=min(s.x.min() for s in self.data if len(s.x))
        self.end=max(s.x.max() for s in self.data if len(s.x))
        self.cursor=ax.axvline(self.start,color="#c6cce2",lw=1,ls="--",visible=False)
        self.selection=Rectangle((0,0),0,1,transform=ax.get_xaxis_transform(),fc=COLORS[1],alpha=.2,visible=False)
        ax.add_patch(self.selection)
        self.bubble=ax.annotate("",(0,0),xytext=(12,14),textcoords="offset points",
                                fontsize=10,color="#101522",zorder=15,visible=False,
                                bbox=dict(boxstyle="round,pad=.5",fc="#eef1fa",ec="none"))
        self.drag=None
        self.pin=False
        self.hint.configure(text="Hover to inspect   ·   Click to pin   ·   Drag across a range to zoom   ·   Scroll to zoom   ·   Click a legend name to hide it")
        self.controls.pack(side="bottom",before=self.hint,fill="x",pady=(8,0))
        self.restart()

    def visibility(self,i):
        line=self.lines[i]
        if line.get_visible() and sum(a.get_visible() for a in self.lines)==1:
            return
        line.set_visible(not line.get_visible())
        self.legend.winfo_children()[i].configure(fg=self.data[i].color if line.get_visible() else "#727b91")
        self.pin=False
        self.cursor.set_visible(False)
        self.bubble.set_visible(False)
        self.readout.configure(text="")
        self.canvas.draw_idle()

    def pause(self):
        if self.timer is not None:
            self.widget.after_cancel(self.timer)
            self.timer=None
        self.play.configure(text="▶   Replay" if self.at>=1 else "▶   Play")

    def restart(self):
        self.pause()
        self.at=0
        self.reset()
        self.toggle()

    def toggle(self):
        if self.ax is None:
            return
        if self.timer is not None:
            self.pause()
            return
        if self.at>=1:
            self.reset()
            self.at=0
        self.play.configure(text="Ⅱ   Pause")
        self.epoch=time.perf_counter()-self.at*2.6
        self.tick()

    def tick(self):
        self.timer=None
        self.draw_fraction(min(1,(time.perf_counter()-self.epoch)/2.6), immediate=True)
        if self.at<1:
            self.timer=self.widget.after(28,self.tick)
        else:
            self.pause()

    def scrub(self,event):
        self.pause()
        self.draw_fraction(max(0,min(1,event.x/max(1,self.slider.winfo_width()))))
        self.pause()
        return "break"

    def draw_fraction(self,t,immediate=False):
        self.at=t
        if self.cursor.get_visible():
            self.reset_cursor()
        self.slider.set(round(t*1000))
        self.limit=self.start+(self.end-self.start)*t if t<1 else self.end
        self.elapsed.configure(text=f"{self.limit:.1f} s" if self.kind=="controller" else f"{t:.0%}")
        for i,(s,line) in enumerate(zip(self.data,self.lines)):
            if self.kind=="tradeoff":
                n=int((i+1)/len(self.data)<=t)
            else:
                n=np.searchsorted(s.x,self.limit,side="right")
            xx,yy=s.x[:n],s.y[:n]
            if 0<n<len(s.x) and s.style!="dots":
                v=s.y[n-1] if s.style=="step" else np.interp(self.limit,s.x,s.y)
                xx,yy=np.append(xx,self.limit),np.append(yy,v)
            line.set_data(xx,yy)
        if immediate:
            self.canvas.draw()
        else:
            self.canvas.draw_idle()

    def reset(self):
        if self.ax is None:
            return
        self.pin=False
        self.drag=None
        self.selection.set_visible(False)
        self.cursor.set_visible(False)
        self.bubble.set_visible(False)
        self.readout.configure(text="")
        self.ax.set_xlim(self.full)
        self.canvas.draw_idle()

    def wheel(self,e):
        if self.ax is None or not e.inaxes:
            return
        lo,hi=self.ax.get_xlim()
        scale=.78 if e.step>0 else 1/.78
        if hi-lo<(self.full[1]-self.full[0])/300 and scale<1:
            return
        self.ax.set_xlim(max(self.full[0],e.xdata+(lo-e.xdata)*scale),
                         min(self.full[1],e.xdata+(hi-e.xdata)*scale))
        self.canvas.draw_idle()

    def down(self,e):
        if self.ax is None or not e.inaxes:
            return
        self.widget.focus_set()
        if e.dblclick or e.button==3:
            self.reset()
        elif e.button==1:
            self.drag=(e.x,e.xdata)

    def up(self,e):
        if self.ax is None or self.drag is None:
            return
        px,x=self.drag
        self.drag=None
        self.selection.set_visible(False)
        if e.inaxes and abs(e.x-px)>6:
            self.ax.set_xlim(sorted((x,e.xdata)))
            self.pin=False
            self.cursor.set_visible(False)
            self.bubble.set_visible(False)
            self.readout.configure(text="")
        elif e.inaxes:
            self.pin=not self.pin
            self.inspect(e)
        self.canvas.draw_idle()

    def leave(self,e):
        if self.ax is not None and not self.pin:
            self.cursor.set_visible(False)
            self.bubble.set_visible(False)
            self.readout.configure(text="")
            self.canvas.draw_idle()

    def motion(self,e):
        if self.ax is None or not e.inaxes:
            return
        if self.drag is not None:
            self.selection.set_x(self.drag[1])
            self.selection.set_width(e.xdata-self.drag[1])
            self.selection.set_visible(True)
            self.canvas.draw_idle()
        elif not self.pin:
            self.inspect(e)

    def inspect(self,e):
        x=e.xdata
        pieces=[]
        if self.kind=="tradeoff":
            distances=[]
            for s,line in zip(self.data,self.lines):
                if line.get_visible() and len(line.get_xdata()):
                    xy=self.ax.transData.transform((s.x[0],s.y[0]))
                    distances.append((np.linalg.norm(xy-[e.x,e.y]),s))
            if distances:
                s=min(distances,key=lambda d:d[0])[1]
                x=s.x[0]
                pieces=[s.name,f"{x:.5f} req/s",f"{s.y[0]:.3f}% failures"]
        elif self.kind=="controller":
            x=max(0,round(x, 10))
            if self.lines[0].get_visible():
                dots=self.data[0]
                points=self.ax.transData.transform(np.column_stack([dots.x,dots.y]))
                dist=np.hypot(points[:,0]-e.x,points[:,1]-e.y)
                if dist.min()<10:
                    x=dots.x[dist.argmin()]
            pieces=[f"{x:.2f} s"]
            for s,line in zip(self.data,self.lines):
                if not line.get_visible():
                    continue
                if s.right:
                    j=s.x.searchsorted(min(x,self.limit),side="right")-1
                    pieces.append(f"K = {s.y[j]:g} since {s.x[j]:.3f} s" if j>=0 else "No startup yet")
                else:
                    j=s.x.searchsorted(int(x))
                    pieces.append(f"P95 [{int(x)} s]  {s.y[j]:.4f} s" if j<len(s.x) and s.x[j]==int(x) else "No arrivals in this second")
        elif self.kind=="curve":
            x=self.data[0].x[np.argmin(abs(self.data[0].x-x))]
            pieces=[f"{x:g} starts"]+[f"{s.name} {np.interp(x,s.x,s.y):.3f}×" for s,l in zip(self.data,self.lines) if l.get_visible()]
        else:
            pieces=[f"{x:.3f} s"]
            for s,line in zip(self.data,self.lines):
                if line.get_visible():
                    j=max(0,s.x.searchsorted(x,side="right")-1)
                    pieces.append(f"{s.name} {s.y[j]:.1%}")
        if self.at<1 and x>self.limit and self.kind!="tradeoff":
            pieces=["Still drawing. Scrub forward to inspect this range."]
        self.cursor.set_xdata([x,x])
        self.cursor.set_visible(True)
        self.bubble.xy=(x,self.ax.transData.inverted().transform((e.x,e.y))[1])
        right=e.x>self.ax.bbox.x0+self.ax.bbox.width/2
        above=e.y<self.ax.bbox.y0+self.ax.bbox.height/2
        self.bubble.set_ha("right" if right else "left")
        self.bubble.set_va("bottom" if above else "top")
        self.bubble.set_position((-12 if right else 12,12 if above else -12))
        self.bubble.set_text("\n".join(pieces))
        self.bubble.set_visible(True)
        self.readout.configure(text=("Pinned   " if self.pin else "")+"   ·   ".join(pieces))
        self.canvas.draw_idle()

    def save(self,ext):
        if self.ax is None:
            return
        path=filedialog.asksaveasfilename(initialfile=f"BurstLab-{self.kind}.{ext.lower()}",
            defaultextension="."+ext.lower(),filetypes=[(ext,"*."+ext.lower())])
        if not path:
            return
        self.pause()
        self.draw_fraction(1)
        self.reset_cursor()
        title=self.ax.set_title(self.title+"   /   "+self.context,color=self.text,pad=18,fontsize=11)
        legend=self.fig.legend(handles=[a for a in self.lines if a.get_visible()],loc="lower center",
                               bbox_to_anchor=(.5,-.09),ncol=3,labelcolor=self.text,frameon=False)
        try:
            self.fig.savefig(path,dpi=180,bbox_inches="tight")
        except OSError as exc:
            messagebox.showerror("Export chart",str(exc))
        finally:
            title.set_text("")
            legend.remove()
            self.canvas.draw_idle()

    def reset_cursor(self):
        self.pin=False
        self.cursor.set_visible(False)
        self.bubble.set_visible(False)
        self.readout.configure(text="")

