"""Figures from saved measurements only."""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path("docs/evidence/wide")
INK = "#16354B"
TEAL = "#007A75"
ORANGE = "#AC4D1A"


def canvas():
    fig,ax=plt.subplots(figsize=(9,4),layout="constrained")
    ax.grid(axis="y",alpha=.25)
    ax.spines[["top","right","left"]].set_visible(False)
    ax.tick_params(length=0,pad=6,colors=INK)
    return fig,ax


def curves():
    fig,ax=canvas()
    for i,(label,color) in enumerate(zip(["Slim","Alpine","Standard"],[ORANGE,TEAL,INK])):
        folder=ROOT/f"image{i}"
        stats=pd.read_csv(folder/"curve.csv")
        size=json.loads((folder/"host.json").read_text())["bytes"]/1e6
        ax.plot(stats.level,stats.fitted,color=color,label=f"{label} ({size:.0f} MB)",lw=2)
        ax.scatter(stats.level,stats.ratio,color=color,edgecolor="white",linewidth=.6,s=40,zorder=4)
    ax.set(xticks=[1,4,8,12,16,24,32],xlabel="Concurrent Docker launches",
           ylabel="Slowdown relative to isolated median")
    ax.legend(frameon=False)
    fig.savefig(ROOT/"curves.png",dpi=200)
    plt.close(fig)


def effects():
    data=pd.read_csv(ROOT/"inference.csv")
    fig,ax=canvas()
    ax.axvline(0,color=INK,lw=1,alpha=.6)
    for i,timing in enumerate(["original","uniform"]):
        x=data[data.timing==timing].set_index("condition").loc[["normal","sudden","bursty","overloaded"]]
        y=np.arange(4)[::-1] + (.12 if not i else -.12)
        c=[TEAL,ORANGE][i]
        ax.hlines(y,1000*x.lower95_s,1000*x.upper95_s,color=c,lw=2)
        ax.scatter(1000*x.difference_s,y,label=["Recorded timing","Uniform timing"][i],
                   color=c,s=48,edgecolor="white",zorder=4)
    ax.set(yticks=np.arange(4),yticklabels=["Overload","Bursty","Sudden","Normal"],
           xlabel="AIMD minus fixed P95 (ms)     •     Negative values favour AIMD",ylim=(-.55,3.65))
    ax.legend(frameon=False,ncol=2,loc="lower center",bbox_to_anchor=(.5,1))
    fig.savefig(ROOT/"effects.png",dpi=200)
    plt.close(fig)


if __name__=="__main__":
    curves()
    effects()
