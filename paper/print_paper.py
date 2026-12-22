"""Small print stylesheet for this paper's constrained Markdown format."""
from html import escape
import re
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfgen.canvas import Canvas
from reportlab.platypus import Paragraph

from build import NAVY, INK, MUTED, TEAL, LINE, PALE, WHITE, W, H

PW, PH = A4
LEFT = (PW-W)/2
BASE = PH-75


def inline(s):
    s = escape(s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<b>\1</b>', s)
    return re.sub(r'\[([^\]]+)\]\((https://[^)]+)\)',
                  lambda m: f'<a color="{TEAL}" href="{m[2]}"><u>{m[1]}</u></a>', s)


def label(c,x,y,txt,size=9,color=INK,font='Helvetica',anchor='start'):
    c.setFillColor(HexColor(color))
    c.setFont(font,size)
    {'start':c.drawString,'middle':c.drawCentredString,'end':c.drawRightString}[anchor](x,y,txt)


def rule(c,x1,y1,x2,y2,color=LINE,width=.65,dash=False):
    c.setLineWidth(width)
    c.setStrokeColor(HexColor(color))
    c.setDash([3,3] if dash else [])
    c.line(x1,y1,x2,y2)
    c.setDash([])


def draw_figure(c,top,drawing):
    for kind,*p in drawing:
        if kind=='text':
            x,y,t,align,col,bold,size=p
            label(c,x+LEFT,top-y,t,size,col,'Helvetica-Bold' if bold else 'Helvetica',align)
        if kind=='line':
            x1,y1,x2,y2,col,w,dash=p
            rule(c,LEFT+x1,top-y1,LEFT+x2,top-y2,col,w,dash)
        if kind=='dot':
            x,y,col,solid=p
            c.setFillColor(HexColor(col if solid else WHITE))
            c.setStrokeColor(HexColor(col))
            c.setLineWidth(1.25)
            c.circle(x+LEFT,top-y,2.85,stroke=1,fill=1)


def table(c,s,y):
    raw = [[t.strip() for t in line.strip('|').split('|')] for line in s.splitlines()]
    rows = [raw[0],*raw[2:]]
    ncols = len(rows[0])
    widths = [W-180,90,90] if ncols==3 else [W-316,76,76,76,88]
    y -= 3
    for i, row in enumerate(rows):
        if i==0 or i%2==1:
            c.setFillColor(HexColor(NAVY if not i else PALE))
            c.rect(LEFT,y-21,W,21,stroke=0,fill=1)
        x=LEFT
        for j,(width,value) in enumerate(zip(widths,row,strict=True)):
            bold = not i or j==ncols-1
            color = WHITE if not i else TEAL if bold else INK
            font = 'Helvetica-Bold' if bold else 'Helvetica'
            size = 9.0 if not i else 9.5
            assert c.stringWidth(value,font,size) < width-14,(value,width)
            label(c,x+8 if not j else x+width-8,y-14,value,size,color,font,'start' if not j else 'end')
            x+=width
        y-=21
    rule(c,LEFT,y,LEFT+W,y)
    return y-7


def render(text,drawing,path):
    c = Canvas(str(path),pagesize=A4,invariant=1,pageCompression=1)
    c.setTitle('Four Python requests on one Apple M4')
    c.setAuthor('danlex')
    c.setSubject('CPU-only Qwen3 inference, 100 paired Python prompts')
    c.setCreator('ReportLab')
    pages=text.split('<!-- page -->')
    sections=['Overview','Design','Throughput','Latency and resources','Live streams and tests','Discussion']
    for i,part in enumerate(pages,1):
        c.bookmarkPage('page'+str(i))
        c.addOutlineEntry(sections[i-1],'page'+str(i))
        label(c,LEFT,PH-40,'LOCAL INFERENCE     /     SYSTEMS MEASUREMENT',8.2,TEAL,'Helvetica-Bold')
        label(c,PW-LEFT,PH-40,sections[i-1].upper(),8.2,MUTED,'Helvetica-Bold','end')
        rule(c,LEFT,PH-51,PW-LEFT,PH-51)
        rule(c,LEFT,50,PW-LEFT,50)
        label(c,LEFT,32,'DANLEX     /     WORKING PAPER 01     /     DECEMBER 2026',8,MUTED,'Helvetica-Bold')
        label(c,PW-LEFT,32,f'{i:02}   /   {len(pages):02}',8.5,TEAL,'Helvetica-Bold','end')
        c.linkURL('https://github.com/danlex/qwen-m4-python-benchmark',(LEFT,26,LEFT+278,44))
        y=BASE
        for b in part.strip().split('\n\n'):
            b=b.strip()
            if b.startswith('|'):
                y=table(c,b,y)
                continue
            if b.startswith('!['):
                draw_figure(c,y-3,drawing)
                y-=H+12
                continue
            font,size,lead,color,before,after='Times-Roman',12.15,16.3,INK,0,10
            if b.startswith('# '):
                b=b[2:]
                font,size,lead,color,after='Helvetica-Bold',26,31,NAVY,7
            elif b.startswith('## '):
                b=b[3:]
                if b=='Abstract':
                    font,size,lead,color,before,after='Helvetica-Bold',13,17,TEAL,8,6
                else:
                    font,size,lead,color,after='Helvetica-Bold',19,24,NAVY,12
            elif b.startswith('### '):
                b=b[4:]
                font,size,lead,color,before,after='Helvetica-Bold',12.3,15.4,TEAL,3,5
            elif b.startswith('**Throughput'):
                font,size,lead,color,after='Helvetica',14.3,19,TEAL,9
            elif b.startswith('danlex '):
                font,size,lead,color,after='Helvetica',9.4,12.5,MUTED,11
            elif b.startswith('[1]') or re.match(r'^\[\d+\] ',b):
                font,size,lead,color,after='Helvetica',9.2,12.5,INK,4
            elif b.startswith('*') and b.endswith('*') and not b.startswith('**'):
                b=b[1:-1]
                font,size,lead,color,after='Helvetica',9.25,12.5,MUTED,11
            paragraph = Paragraph(inline(b),ParagraphStyle('text',fontName=font,fontSize=size,
                leading=lead,textColor=HexColor(color),splitLongWords=False))
            _,height=paragraph.wrap(W,PH)
            y-=height+before
            paragraph.drawOn(c,LEFT,y)
            y-=after
        print('Page',i,'bottom margin',round(y+after,1))
        if y+after<58:
            raise ValueError(f'Page {i} extends into the footer')
        c.showPage()
    c.save()
