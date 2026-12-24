"""Render the project report on Windows with ReportLab and Calibri installed."""
import re
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (SimpleDocTemplate, PageBreak, Paragraph, Table,
                                TableStyle, Spacer, Image, KeepTogether)

W,H = A4
navy = colors.HexColor("#132D46")
teal = colors.HexColor("#006D68")
pale = colors.HexColor("#EDF6F6")
for name,file in [("Body","calibri"),("Bold","calibrib")]:
    pdfmetrics.registerFont(TTFont(name, f"C:/Windows/Fonts/{file}.ttf"))
pdfmetrics.registerFontFamily("Body",normal="Body",bold="Bold",italic="Body",boldItalic="Bold")


def style(name,font,size,height,color=navy,**args):
    return ParagraphStyle(name,fontName=font,fontSize=size,leading=height,textColor=color,**args)


title = style("title","Bold",25,28,spaceAfter=12)
h2 = style("h2","Bold",19,22,spaceAfter=10,spaceBefore=5,keepWithNext=True)
h3 = style("h3","Bold",13,15,teal,spaceBefore=6,spaceAfter=5,keepWithNext=True)
body = style("body","Body",11,14,spaceAfter=8)
foot = style("foot","Body",10,12.5,spaceAfter=9)
cell = style("cell","Body",10,12)
white = style("white","Bold",10,12,colors.white)


def frame(c,doc):
    c.saveState()
    c.setFillColor(teal)
    c.setFont("Bold",10)
    c.drawString(48,H-37,"BURSTLAB    /    SERVERLESS SCHEDULING")
    c.drawRightString(W-48,H-37,"BACSE204     •     24 DEC 2026")
    c.setStrokeColor(teal)
    c.line(48,H-45,W-48,H-45)
    c.line(48,42,W-48,42)
    c.setFont("Body",9)
    c.drawString(48,28,"Cloud and distributed systems     /     Sparsh Agarwal and Raunak")
    c.drawRightString(W-48,28,f"Research report     •     {doc.page:02d}")
    c.restoreState()


def rich(line):
    value = re.sub(r"\*\*(.*?)\*\*",r"<b>\1</b>",escape(line))
    return re.sub(r"\[([^]]+)\]\((https?://[^ ]+?)\)(?=[ .,]|$)",
                  r'<a href="\2" color="#006D68"><u>\1</u></a>',value)


def make_table(rows):
    n=len(rows[0])
    fractions={2:[.27,.73],3:[.32,.34,.34],4:[.25]*4,5:[.2]*5,
               6:[.18,.17,.15,.14,.16,.20],7:[.16,.16,.12,.12,.13,.18,.13]}[n]
    if rows[0][0]=="Trace audit":
        fractions=[.49,.51]
    if rows[0][0]=="Image":
        fractions=[.20,.09,.09,.16,.16,.14,.16]
    if rows[0][0]=="Method" and n==7:
        fractions=[.14,.19,.10,.14,.11,.15,.17]
    data=[[Paragraph(rich(t),cell if i else white) for t in row] for i,row in enumerate(rows)]
    tab=Table(data,colWidths=[x*(W-108) for x in fractions],repeatRows=1)
    tab.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),navy),
        ("ROWBACKGROUNDS",(0,1),(-1,-1),[pale,colors.white]),("VALIGN",(0,0),(-1,-1),"MIDDLE"),
        ("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5),
        ("LINEBELOW",(0,-1),(-1,-1),.6,teal)]))
    return [tab,Spacer(1,10)]


def render():
    path=Path("docs/Full-submission.md")
    flow=[]
    refs=False
    for block in path.read_text(encoding="utf8").strip().split("\n\n"):
        s=block.strip()
        if not s:
            continue
        if s=="<!-- page -->":
            flow.append(PageBreak())
        elif s.startswith("|"):
            rows=[[x.strip() for x in l.strip("|").split("|")] for l in s.splitlines()]
            flow.extend(make_table(rows[:1]+rows[2:]))
        elif s.startswith("!["):
            file=s.split("](")[1].rstrip(")")
            flow.append(Image(str(path.parent/file),width=480,height=213))
        elif s.startswith("#"):
            label=s.lstrip("# ")
            refs=label.startswith("References")
            flow.append(Paragraph(rich(label),{1:title,2:h2,3:h3}[len(s)-len(s.lstrip("#"))]))
        else:
            flow.append(Paragraph(rich(s),foot if refs else body))
    doc=SimpleDocTemplate(str(path.with_suffix(".pdf")),pagesize=A4,leftMargin=48,rightMargin=48,
        topMargin=55,bottomMargin=50,title="Adaptive limits on concurrent cold starts in bursty serverless workloads",
        author="Sparsh Agarwal and Raunak")
    doc.build(flow,onFirstPage=frame,onLaterPages=frame)


if __name__=="__main__":
    render()
