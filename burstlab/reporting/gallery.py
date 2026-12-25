"""Native graph explorer. The file index identifies runs, never supplies chart pixels."""
from pathlib import Path
import tkinter as tk
from zipfile import ZipFile
from tkinter import ttk

from .live_chart import LiveChart
from .series import TITLES, options, local_files

FEATURED = Path("demo/bursty/original/controller.png")
KINDS = {"Controller":"controller", "Latency":"latency", "Throughput":"tradeoff"}
GROUPS = {
    "demo": "Synthetic demo", "comparison": "Five-seed archive",
    "huawei_calibrated_120s": "Huawei pilot · 120 s", "huawei_check": "Huawei check",
    "final": "Final calibration", "docker_wide": "Docker measurements",
}
IMAGES = {"image0": "Slim", "image1": "Alpine", "image2": "Standard"}



def discover(root):
    paths = [f.relative_to(root) for f in root.rglob("*")
             if f.is_file() and f.suffix.lower() in (".svg",".png")
             and f.stem in (*TITLES,"overview")]
    paths.extend(f.relative_to(root) for f in (root/"desktop").glob("*/run.json")
                 if (f.parent/"metrics.csv").exists() and local_files(f.parent))
    return sorted(paths, key=lambda p:(p!=FEATURED,p.name!="run.json",
                                      p.suffix!=".svg",p.as_posix()))


def description(path):
    if path.name=="run.json":
        return "Local replay",path.parent.name[:19].replace("_","  ")
    title=TITLES.get(path.stem,"Policy comparison")
    parts=path.parent.parts
    if not parts:
        return title,"Results"
    return title, "  /  ".join([GROUPS.get(parts[0],parts[0]),
                                 *(IMAGES.get(i,i.title()) for i in parts[1:])])


class Gallery:
    def __init__(self, app, root, theme):
        self.app, self.root = app, root
        box, label, button, bg, panel, muted, mint, lilac, text, surface = theme
        self.section = "Controller"
        self.file = getattr(app,"last_graph",FEATURED)
        self.filtered = []
        app.heading("Interactive graphs", "RESULTS   /   REPLAY DATA")
        self.kind = tk.StringVar(value=getattr(app,"graph_format","All"))
        self.query = tk.StringVar()
        self.count = label(app.opts,"",10,muted,mono=True)
        self.count.pack(side="left",padx=15)
        self.buttons = {}
        for k in ("All","SVG","PNG","Local"):
            b=button(app.opts,k,lambda v=k:self.filter(v))
            b.pack(side="left",padx=2)
            self.buttons[k]=b
        button(app.opts,"↻  Refresh",self.scan).pack(side="left",padx=10)
        self.palette = bg, panel, muted, mint, lilac, text, surface
        left = app.pane(app.area,side="left",fill="y",padx=(0,12))
        left.configure(width=max(286,min(364,app.winfo_width()//4)))
        left.pack_propagate(False)
        label(left,"Find a graph",11,text,True).pack(anchor="w")
        entry = tk.Entry(left,textvariable=self.query,relief="flat",bg=surface,fg=text,
                         insertbackground=mint,font=("Segoe UI",11))
        entry.pack(fill="x",ipady=6,pady=(8,3))
        entry.bind("<Escape>",lambda e:self.query.set(""))
        label(left,"Search by name, workload or folder",9,muted).pack(anchor="w",pady=(0,10))
        self.listing=tk.Canvas(left,bg=panel,highlightthickness=0,width=1,takefocus=1)
        scroll=ttk.Scrollbar(left,orient="vertical",command=self.listing.yview)
        self.listing.configure(yscrollcommand=scroll.set,yscrollincrement=22)
        scroll.pack(side="right",fill="y")
        self.listing.pack(fill="both",expand=True)
        self.listing.bind("<Configure>",lambda e:self.draw_list())
        self.listing.bind("<MouseWheel>",lambda e:self.listing.yview_scroll(-3 if e.delta>0 else 3,"units"))
        self.listing.bind("<Button-1>",self.clicked)
        self.listing.configure(cursor="hand2")
        right=app.pane(app.area,fill="both",expand=True)
        row=box(right)
        row.pack(fill="x")
        self.name=label(row,"",14,text,True)
        self.name.pack(side="left")
        self.position=label(row,"",10,lilac,mono=True)
        self.position.pack(side="left",padx=10)

        button(row,"Next  →",lambda:self.move(1)).pack(side="right")
        button(row,"←  Prev",lambda:self.move(-1)).pack(side="right")
        self.seed=ttk.Combobox(row,state="readonly",width=19)
        self.seed.bind("<<ComboboxSelected>>",lambda e:self.redraw())
        meta=box(right)
        meta.pack(fill="x",pady=(4,8))
        self.caption=label(meta,"",10,mint)
        self.caption.pack(side="left")
        self.cut=ttk.Combobox(meta,state="readonly",values=list(KINDS),width=15)
        self.cut.bind("<<ComboboxSelected>>",self.focus_section)
        self.chart=LiveChart(right,theme)
        for widget in (self.listing,self.chart.widget):
            for key in ("Left","Up","Right","Down"):
                widget.bind("<"+key+">",lambda e:self.move(1 if e.keysym in ("Right","Down") else -1))
        self.query.trace_add("write",lambda *_:self.filter(self.kind.get()))
        self.scan()
        self.chart.widget.focus_set()

    def scan(self):
        self.files=discover(self.root)
        self.filter(self.kind.get())

    def filter(self,kind):
        self.kind.set(kind)
        self.app.graph_format=kind
        bg,panel,muted,mint,lilac,text,surface=self.palette
        for name,b in self.buttons.items():
            active=name==kind
            color=surface if active else bg
            b.configure(bg=color,fg=mint if active else muted)
            b.bind("<Leave>",lambda e,c=color:e.widget.configure(bg=c))
        words=self.query.get().casefold().split()
        self.filtered=[p for p in self.files if (kind=="All" or (kind=="Local" and p.name=="run.json") or p.suffix.lower()=="."+kind.lower())
                       and all(w in " ".join([p.as_posix(),*description(p)[:2]]).casefold() for w in words)]
        self.count.configure(text=f"{len(self.filtered)} of {len(self.files)} sources")
        self.select(self.filtered.index(self.file) if self.file in self.filtered else 0)

    def draw_list(self):
        c=self.listing
        c.delete("all")
        _,panel,muted,mint,lilac,text,surface=self.palette
        width=c.winfo_width()
        c.configure(scrollregion=(0,0,width,66*len(self.filtered)))
        for i,path in enumerate(self.filtered):
            title,group=description(path)
            y=66*i
            if path==self.file:
                c.create_rectangle(0,y,width,y+63,fill=surface,outline="")
                c.create_rectangle(0,y,3,y+63,fill=lilac,outline="")
            c.create_text(12,y+17,text=title,fill=text,font=("Segoe UI",10,"bold"),anchor="w")
            c.create_text(width-8,y+17,text="RUN" if path.name=="run.json" else path.suffix[1:].upper(),fill=mint if path.suffix.lower()==".svg" else lilac,font=("Consolas",9),anchor="e")
            c.create_text(12,y+32,text=group,fill=muted,font=("Segoe UI",9),anchor="nw",width=max(100,width-14))
        if self.filtered:
            y=66*self.filtered.index(self.file)
            if y<c.canvasy(0) or y+65>c.canvasy(c.winfo_height()):
                c.yview_moveto(max(0,y-c.winfo_height()//2)/(66*len(self.filtered)))

    def clicked(self,event):
        self.listing.focus_set()
        index=int(self.listing.canvasy(event.y)//66)
        if 0<=index<len(self.filtered):
            self.select(index)

    def move(self,step):
        if self.filtered:
            self.select((self.filtered.index(self.file)+step)%len(self.filtered))


    def focus_section(self,event):
        self.section=self.cut.get()
        self.redraw()

    def select(self,index):
        self.cut.pack_forget()
        self.seed.pack_forget()
        if not self.filtered:
            self.name.configure(text="No matching runs")
            self.caption.configure(text="Clear the search or choose All.")
            self.position.configure(text="")
            self.chart.clear()
        else:
            self.file=self.app.last_graph=self.filtered[index]
            self.path=self.root/self.file
            self.choices=options(self.path)
            self.revised=False
            if self.file.stem in ("overview","run"):
                types=list(KINDS)
                if self.file.name=="run.json" and self.choices:
                    with ZipFile(next(iter(self.choices.values()))) as z:
                        self.revised="reuse_start_k.npy" in z.namelist()
                        if "start_k.npy" not in z.namelist():
                            types.remove("Controller")
                self.cut.configure(values=types)
                if self.section not in types:
                    self.section=types[0]
                self.cut.set(self.section)
                self.cut.pack(side="right")
            if self.choices:
                prior=self.seed.get()
                self.seed.configure(values=list(self.choices))
                self.seed.set(prior if prior in self.choices else next(iter(self.choices)))
            self.position.configure(text=f"{index+1:02d} / {len(self.filtered):02d}")
            self.redraw()
        self.draw_list()

    def redraw(self):
        kind=KINDS[self.section] if self.file.stem in ("overview","run") else self.file.stem
        self.name.configure(text=TITLES[kind])
        group=description(self.file)[1]
        if self.revised and kind=="controller":
            group+="  /  BurstLab"
        self.caption.configure(text=group)
        self.seed.pack_forget()
        if kind not in ("curve","tradeoff") and self.choices:
            self.seed.pack(side="right",padx=6)
            group+="   /   "+self.seed.get()
        elif kind=="tradeoff":
            self.caption.configure(text=group+"   /   All seeds")
        try:
            self.chart.load(self.path,kind,self.choices.get(self.seed.get()),group)
            if self.file.name=="run.json" and "Controller" not in self.cut.cget("values"):
                self.caption.configure(text="Earlier replay · K was not recorded")
        except (ValueError,OSError,KeyError,IndexError) as exc:
            self.chart.clear("Missing replay measurements.\n"+str(exc))
        if not self.app.running:
            self.app.status.set("Source    /    "+self.file.parent.as_posix())


