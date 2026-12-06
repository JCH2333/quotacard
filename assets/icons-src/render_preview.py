# -*- coding: utf-8 -*-
"""本机渲染 QuotaCard 预览，验证视觉效果后再推手机。"""
import os, sys, json, subprocess
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from PIL import Image, ImageDraw, ImageFont

ROOT = r'F:\我的世界动画\AI项目\DSH插件\quotacard'
LOGO = os.path.join(ROOT, 'assets', 'icons-src', 'out_logos')
OUT = os.path.join(ROOT, 'docs', 'preview.png')

# 取真实数据
sys.path.insert(0, os.path.join(ROOT, 'collector'))
import collect
cfg, _ = collect.load_config(os.path.join(ROOT, 'config.json'))
snap = collect.build(cfg)
by_id = {p['id']: p for p in snap['providers']}

def font(sz, bold=False):
    c = r'C:\Windows\Fonts\msyhbd.ttc' if bold else r'C:\Windows\Fonts\msyh.ttc'
    return ImageFont.truetype(c, sz) if os.path.isfile(c) else ImageFont.load_default()

# 主题：与 Theme.java / card_*.xml 完全一致
TH = {
 'light':    dict(top=(255,255,255), bot=(242,244,248), title=(20,22,26),  sub=(56,60,68),  dim=(112,118,130), bar=(20,22,26),  track=(30,34,42),  ta=46,  ink='dark'),
 'claude':   dict(top=(42,31,26),   bot=(14,11,10),    title=(245,234,227),sub=(217,119,87),dim=(158,106,86), bar=(217,119,87), track=(80,50,40),  ta=110, ink='white'),
 'aurora':   dict(top=(76,110,245), bot=(240,86,200),  title=(255,255,255),sub=(238,242,255),dim=(226,232,255),bar=(255,255,255),track=(255,255,255),ta=110, ink='white'),
 'deepblue': dict(top=(77,107,254), bot=(32,44,122),   title=(255,255,255),sub=(230,236,255),dim=(200,212,255),bar=(255,255,255),track=(255,255,255),ta=64,  ink='white'),
}

def fmt_rem(sec):
    if sec is None: return '—'
    if sec <= 0: return '已重置'
    d, r = divmod(int(sec), 86400); h, r = divmod(r, 3600); m = r // 60
    if d: return '%dd%dh' % (d, h)
    if h: return '%dh%dm' % (h, m)
    return '%dm' % max(1, m)

def clock(sec):
    import time
    return time.strftime('%H:%M', time.localtime(sec))

CARDS = []
for c in cfg['cards']:
    p = by_id.get(c['id'])
    if not p: continue
    CARDS.append((c, p))

W, M, GAP, PAD = 1080, 56, 22, 40
rows_tmp = []
for c, p in CARDS:
    ws = p.get('windows') or []
    want_five = c.get('showFiveHour', True)
    five = next((w for w in ws if 'five' in (w.get('key') or '') or '5' in (w.get('label') or '')), None)
    seven = next((w for w in ws if 'seven' in (w.get('key') or '') or '7' in (w.get('label') or '')), None)
    if want_five:
        rows = [r for r in (five, seven) if r]
    else:
        rows = [r for r in (seven or five,) if r]
    rows_tmp.append((c, p, rows))

CW = W - M*2
heights = [148 if len(r) <= 1 else 206 for _, _, r in rows_tmp]
H = 56 + sum(heights) + GAP*(len(heights)-1) + 56

img = Image.new('RGB', (W, H), (13,15,19))
d = ImageDraw.Draw(img)
for i in range(H):
    t = i/H
    d.line([(0,i),(W,i)], fill=(int(13+10*t), int(15+8*t), int(19+14*t)))

y = 56
for (c, p, rows), ch in zip(rows_tmp, heights):
    th = TH.get(c.get('theme'), TH['light'])

    card = Image.new('RGB', (CW, ch), th['bot'])
    cd = ImageDraw.Draw(card)
    for i in range(ch):
        t = i/ch
        cd.line([(0,i),(CW,i)], fill=tuple(int(th['top'][k]*(1-t)+th['bot'][k]*t) for k in range(3)))
    lp = os.path.join(LOGO, '%s_%s.png' % (c.get('logo','generic'), th['ink']))
    if os.path.isfile(lp):
        lg = Image.open(lp).convert('RGBA').resize((200,200), Image.LANCZOS)
        lg.putalpha(lg.split()[3].point(lambda v: int(v*0.13)))
        card.paste(lg, (10, ch-196), lg)
    mask = Image.new('L', (CW,ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0,0,CW-1,ch-1], radius=36, fill=255)
    img.paste(card, (M,y), mask)
    d = ImageDraw.Draw(img)

    f_title, f_lab, f_reset, f_pct = font(36,True), font(27), font(23), font(31,True)
    ix = M + PAD
    if os.path.isfile(lp):
        ic = Image.open(lp).convert('RGBA').resize((32,32), Image.LANCZOS)
        img.paste(ic, (ix, y+30), ic); ix += 46
    d.text((ix, y+28), c['title'], font=f_title, fill=th['title'])

    BY0, BY1 = M+PAD, M+CW-PAD
    BW = BY1 - BY0
    ry = y + 86
    for w in rows:
        lab = '5 小时限额' if '5' in (w.get('label') or '') else ('每周限额' if len(rows)==1 else '每周')
        d.text((M+PAD, ry), lab, font=f_lab, fill=th['sub'])
        pct = w.get('used_percent') or 0
        ptw = d.textlength('%d%%' % round(pct), font=f_pct)
        d.text((BY1-ptw, ry-3), '%d%%' % round(pct), font=f_pct, fill=th['title'])
        reset = w.get('resets_at')
        rem = (reset - snap['generated_at']) if reset else None
        rs = ('%s · %s' % (clock(reset), fmt_rem(rem))) if reset else ''
        rw = d.textlength(rs, font=f_reset)
        d.text((BY1-ptw-14-rw, ry+3), rs, font=f_reset, fill=th['dim'])
        by = ry + 40
        d.rounded_rectangle([BY0, by, BY1, by+10], radius=5, fill=th['track']+(th['ta'],))
        if pct > 0:
            end = min(BY1, BY0 + max(10, int(BW * pct / 100)))
            d.rounded_rectangle([BY0, by, end, by+10], radius=5, fill=th['bar'])
        ry += 74
    y += ch + GAP

img.save(OUT)
print('预览已生成:', OUT, img.size)
print()
for c, p, rows in rows_tmp:
    print('%-12s theme=%-9s %d 行' % (c['id'], c.get('theme'), len(rows)))