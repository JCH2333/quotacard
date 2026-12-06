# -*- coding: utf-8 -*-
"""品牌 logo 渲染：正确实现 even-odd 填充（空心区域保持镂空）。"""
import os, re, sys, math
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
os.chdir(os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageChops

SS = 4

def tokenize(d):
    return re.findall(r'[MmLlHhVvCcSsQqTtAaZz]|-?\d*\.?\d+(?:[eE][-+]?\d+)?', d)

def path_to_subpaths(d, steps=16):
    """一条 <path> 的 d → 若干闭合子路径（每个是点列表）。"""
    toks = tokenize(d); i = 0
    subs = []; cur = []
    x = y = sx = sy = 0.0
    cmd = None; last = None
    def num():
        nonlocal i
        v = float(toks[i]); i += 1; return v
    while i < len(toks):
        t = toks[i]
        if re.match(r'[A-Za-z]', t):
            cmd = t; i += 1
            if cmd in 'Zz':
                if len(cur) >= 3:
                    subs.append(cur)
                cur = []
                x, y = sx, sy; last = None
                continue
        if cmd is None:
            i += 1; continue
        try:
            if cmd in 'Mm':
                nx, ny = num(), num()
                if cmd == 'm': nx += x; ny += y
                if len(cur) >= 3: subs.append(cur)
                x, y = nx, ny; sx, sy = nx, ny
                cur = [(x, y)]
                cmd = 'L' if cmd == 'M' else 'l'
            elif cmd in 'Ll':
                nx, ny = num(), num()
                if cmd == 'l': nx += x; ny += y
                x, y = nx, ny; cur.append((x, y)); last = None
            elif cmd in 'Hh':
                nx = num()
                if cmd == 'h': nx += x
                x = nx; cur.append((x, y)); last = None
            elif cmd in 'Vv':
                ny = num()
                if cmd == 'v': ny += y
                y = ny; cur.append((x, y)); last = None
            elif cmd in 'Cc':
                x1,y1 = num(),num(); x2,y2 = num(),num(); x3,y3 = num(),num()
                if cmd=='c': x1+=x;y1+=y;x2+=x;y2+=y;x3+=x;y3+=y
                p0=(x,y)
                for k in range(1,steps+1):
                    t2=k/steps; u=1-t2
                    cur.append((u*u*u*p0[0]+3*u*u*t2*x1+3*u*t2*t2*x2+t2*t2*t2*x3,
                                u*u*u*p0[1]+3*u*u*t2*y1+3*u*t2*t2*y2+t2*t2*t2*y3))
                last=(x2,y2); x,y=x3,y3
            elif cmd in 'Ss':
                x2,y2 = num(),num(); x3,y3 = num(),num()
                if cmd=='s': x2+=x;y2+=y;x3+=x;y3+=y
                x1,y1 = (2*x-last[0], 2*y-last[1]) if last else (x,y)
                p0=(x,y)
                for k in range(1,steps+1):
                    t2=k/steps; u=1-t2
                    cur.append((u*u*u*p0[0]+3*u*u*t2*x1+3*u*t2*t2*x2+t2*t2*t2*x3,
                                u*u*u*p0[1]+3*u*u*t2*y1+3*u*t2*t2*y2+t2*t2*t2*y3))
                last=(x2,y2); x,y=x3,y3
            elif cmd in 'Qq':
                x1,y1 = num(),num(); x2,y2 = num(),num()
                if cmd=='q': x1+=x;y1+=y;x2+=x;y2+=y
                p0=(x,y)
                for k in range(1,steps+1):
                    t2=k/steps; u=1-t2
                    cur.append((u*u*p0[0]+2*u*t2*x1+t2*t2*x2, u*u*p0[1]+2*u*t2*y1+t2*t2*y2))
                last=(x1,y1); x,y=x2,y2
            elif cmd in 'Tt':
                x2,y2 = num(),num()
                if cmd=='t': x2+=x;y2+=y
                x1,y1 = (2*x-last[0], 2*y-last[1]) if last else (x,y)
                p0=(x,y)
                for k in range(1,steps+1):
                    t2=k/steps; u=1-t2
                    cur.append((u*u*p0[0]+2*u*t2*x1+t2*t2*x2, u*u*p0[1]+2*u*t2*y1+t2*t2*y2))
                last=(x1,y1); x,y=x2,y2
            elif cmd in 'Aa':
                rx,ry,rot,laf,sf,ex,ey = num(),num(),num(),num(),num(),num(),num()
                if cmd=='a': ex+=x; ey+=y
                phi = math.radians(rot); rx,ry = abs(rx),abs(ry)
                if rx==0 or ry==0:
                    cur.append((ex,ey)); x,y=ex,ey; last=None; continue
                cxp=(x-ex)/2; cyp=(y-ey)/2
                cp,sp = math.cos(phi), math.sin(phi)
                x1p =  cp*cxp + sp*cyp
                y1p = -sp*cxp + cp*cyp
                lam = x1p*x1p/(rx*rx) + y1p*y1p/(ry*ry)
                if lam > 1:
                    s2 = math.sqrt(lam); rx*=s2; ry*=s2
                numv = rx*rx*ry*ry - rx*rx*y1p*y1p - ry*ry*x1p*x1p
                den = rx*rx*y1p*y1p + ry*ry*x1p*x1p
                cc = math.sqrt(max(0, numv/den)) if den else 0
                if laf == sf: cc = -cc
                cxp2 = cc*rx*y1p/ry; cyp2 = -cc*ry*x1p/rx
                ccx = cp*cxp2 - sp*cyp2 + (x+ex)/2
                ccy = sp*cxp2 + cp*cyp2 + (y+ey)/2
                def ang(ux,uy,vx,vy):
                    dd = (ux*vx+uy*vy)/(math.hypot(ux,uy)*math.hypot(vx,vy) or 1)
                    dd = max(-1,min(1,dd)); a2 = math.acos(dd)
                    return -a2 if ux*vy-uy*vx < 0 else a2
                t1 = ang(1,0,(x1p-cxp2)/rx,(y1p-cyp2)/ry)
                dt = ang((x1p-cxp2)/rx,(y1p-cyp2)/ry,(-x1p-cxp2)/rx,(-y1p-cyp2)/ry)
                if not sf and dt > 0: dt -= 2*math.pi
                elif sf and dt < 0: dt += 2*math.pi
                for k in range(1,steps*2+1):
                    tt = t1 + dt*k/(steps*2)
                    cur.append((ccx + rx*math.cos(tt)*cp - ry*math.sin(tt)*sp,
                                ccy + rx*math.cos(tt)*sp + ry*math.sin(tt)*cp))
                x,y = ex,ey; last=None
            else:
                i += 1
        except (IndexError, ValueError):
            break
    if len(cur) >= 3: subs.append(cur)
    return subs


def svg_paths(txt):
    """返回 [(d, fill), ...]"""
    out = []
    for m in re.finditer(r'<path\b([^>]*)/?>', txt):
        attrs = m.group(1)
        dm = re.search(r'\sd="([^"]+)"', attrs)
        if not dm: continue
        fm = re.search(r'fill="([^"]+)"', attrs)
        out.append((dm.group(1), fm.group(1) if fm else 'currentColor'))
    return out


def raster_path(subs, S, vp, extra_rot=0.0, pivot=None):
    """一条 path 的 even-odd 掩码（1 位）。"""
    vb_w, vb_h, vb_x, vb_y = vp
    sc = min(S/vb_w, S/vb_h)
    ox = (S - vb_w*sc)/2 - vb_x*sc
    oy = (S - vb_h*sc)/2 - vb_y*sc
    mask = Image.new('1', (S,S), 0)
    for sub in subs:
        pts = []
        for px, py in sub:
            if extra_rot:
                a = math.radians(extra_rot)
                dx, dy = px-pivot[0], py-pivot[1]
                px = pivot[0] + dx*math.cos(a) - dy*math.sin(a)
                py = pivot[1] + dx*math.sin(a) + dy*math.cos(a)
            pts.append((px*sc+ox, py*sc+oy))
        if len(pts) < 3: continue
        m = Image.new('1', (S,S), 0)
        ImageDraw.Draw(m).polygon(pts, fill=1)
        mask = ImageChops.logical_xor(mask, m)   # even-odd
    return mask


def render(subsets, vp, size, color, rotations=None):
    """subsets: [(subs, extra_rot, pivot)]，各自 even-odd 后 OR 起来。"""
    S = size * SS
    acc = Image.new('1', (S,S), 0)
    for subs, rot, piv in subsets:
        acc = ImageChops.logical_or(acc, raster_path(subs, S, vp, rot, piv))
    rgba = Image.new('RGBA', (S,S), color)
    rgba.putalpha(acc.convert('L').point(lambda v: 255 if v else 0))
    return rgba.resize((size,size), Image.LANCZOS)


OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out_logos')
os.makedirs(OUT, exist_ok=True)

# ── GPT：Wikipedia ChatGPT logo，1 条 path 六个 60° 旋转 ──
txt = open('ChatGPT_logo.svg', encoding='utf-8').read()
inner = re.search(r'<path id="a" d="([^"]+)"', txt).group(1)
gpt_subs = path_to_subpaths(inner)
print('GPT 子路径 %d 个' % len(gpt_subs))
gpt_uses = [(gpt_subs, a, (1203,1203)) for a in (0,60,120,180,240,300)]
VP_GPT = (2406,2406,0,0)

# ── 其他：simpleicons 24x24 ──
def si(fn):
    t = open(fn, encoding='utf-8').read()
    ps = svg_paths(t)
    subs = []
    for d, _ in ps:
        subs.extend(path_to_subpaths(d))
    return subs
VP_24 = (24,24,0,0)
claude = si('anthropic.svg')
gemini = si('googlegemini.svg')
deepseek = si('deepseek.svg')
print('Claude %d / Gemini %d / DeepSeek %d 子路径' % (len(claude), len(gemini), len(deepseek)))

VARIANTS = {
  'gpt':      (gpt_uses, VP_GPT),
  'claude':   ([(claude, 0, None)], VP_24),
  'gemini':   ([(gemini, 0, None)], VP_24),
  'deepseek': ([(deepseek, 0, None)], VP_24),
}
COLORS = {
  'dark':  (24, 26, 32, 255),      # 深色墨：画在浅底上
  'white': (255, 255, 255, 255),   # 白色：画在深底/彩色底上
  'claude':(217, 119, 87, 255),    # Anthropic 橙
}

for name, (subs, vp) in VARIANTS.items():
    for cname, color in COLORS.items():
        img = render(subs, vp, 384, color)
        img.save(os.path.join(OUT, '%s_%s.png' % (name, cname)))
    print('%-9s -> %s' % (name, ', '.join(COLORS)))

# ── 通用图标：抽象额度条，用于没有品牌的订阅 ──
def make_generic(color, path):
    S = 384
    im = Image.new('RGBA', (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    m = S * 0.14
    d.ellipse([m, m, S - m, S - m], outline=color, width=int(S * 0.075))
    bw = int(S * 0.10)
    for i, h in enumerate([0.30, 0.46, 0.62]):
        x = S * 0.32 + i * S * 0.135
        top = S * 0.5 - S * h / 2
        d.rounded_rectangle([x, top, x + bw, S * 0.5 + S * h / 2], radius=bw // 2, fill=color)
    im.save(path)

make_generic((24, 26, 32, 255), os.path.join(OUT, 'generic.png'))
make_generic((255, 255, 255, 255), os.path.join(OUT, 'generic_w.png'))
print('generic -> dark, white')

# 预览：深色与浅色各一排
names = ['gpt','claude','gemini','deepseek']
S = 200
sheet = Image.new('RGB', (S*len(names), S*2), (30,32,38))
for r, cname in enumerate(['dark','white']):
    for c, n in enumerate(names):
        im = Image.open(os.path.join(OUT, '%s_%s.png' % (n, cname))).convert('RGBA').resize((S-24,S-24), Image.LANCZOS)
        bg = (245,245,247) if cname == 'dark' else (24,26,32)
        tile = Image.new('RGB', (S,S), bg)
        tile.paste(im, (12,12), im)
        sheet.paste(tile, (c*S, r*S))
sheet.save(os.path.join(OUT, 'sheet2.png'))
print('\n预览: sheet2.png')