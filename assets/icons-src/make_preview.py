# -*- coding: utf-8 -*-
import os, sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from PIL import Image, ImageDraw, ImageFont

OUT = r'F:\我的世界动画\AI项目\DSH插件\quotacard\docs\preview.png'
LOGO = r'F:\android-build\out_logos'

W, H = 1080, 1180
img = Image.new('RGB', (W, H), (13,15,19))
d = ImageDraw.Draw(img)
for i in range(H):
    t = i/H
    d.line([(0,i),(W,i)], fill=(int(13+10*t), int(15+8*t), int(19+14*t)))

def font(sz, bold=False):
    for c in (r'C:\Windows\Fonts\msyhbd.ttc' if bold else r'C:\Windows\Fonts\msyh.ttc',):
        if os.path.isfile(c):
            try: return ImageFont.truetype(c, sz)
            except Exception: pass
    return ImageFont.load_default()

THEMES = {
  'light':  dict(top=(255,255,255), bot=(242,244,248), title=(20,22,26), sub=(56,60,68), dim=(112,118,130), bar=(20,22,26), track=(30,34,42,40), ink='dark'),
  'claude': dict(top=(42,31,26),   bot=(14,11,10),    title=(245,234,227), sub=(217,119,87), dim=(158,106,86), bar=(217,119,87), track=(80,50,40), ink='white'),
  'aurora': dict(top=(76,110,245), bot=(240,86,200),  title=(255,255,255), sub=(238,242,255), dim=(226,232,255), bar=(255,255,255), track=(255,255,255), ink='white'),
  'green':  dict(top=(47,181,116), bot=(23,128,79),   title=(11,46,30), sub=(18,66,45), dim=(28,88,60), bar=(11,46,30), track=(8,52,34), ink='dark'),
}
TRACK_ALPHA = {'light': 46, 'claude': 110, 'aurora': 110, 'green': 90}

CARDS = [
  ('GPT',    'gpt',      'light',  [('每周限额 · 所有模型', '周五 19:06 · 4d9h', 68)]),
  ('Claude', 'claude',   'claude', [('5 小时限额', '11:30 · 1h28m', 52), ('每周 · 所有模型', '周三 23:00 · 3d13h', 47)]),
  ('Gemini', 'gemini',   'aurora', [('5 小时限额', '04:29 · 已重置', 11), ('每周 · 所有模型', '周二 17:16 · 2d7h', 47)]),
  ('OpenDesign', 'deepseek', 'green', [('5 小时限额', '14:13 · 4h30m', 9), ('每周 · 所有模型', '周三 21:13 · 3d11h', 33)]),
]

M, GAP = 56, 22
CW = W - M*2
PAD = 40                    # 卡片内边距
BAR_H = 10
y = 56

for title, logoname, theme, rows in CARDS:
    th = THEMES[theme]
    ch = 148 if len(rows) == 1 else 206

    # 卡片背景
    card = Image.new('RGB', (CW, ch), th['bot'])
    cd = ImageDraw.Draw(card)
    for i in range(ch):
        t = i/ch
        cd.line([(0,i),(CW,i)], fill=tuple(int(th['top'][k]*(1-t)+th['bot'][k]*t) for k in range(3)))
    lp = os.path.join(LOGO, '%s_%s.png' % (logoname, th['ink']))
    if os.path.isfile(lp):
        lg = Image.open(lp).convert('RGBA').resize((210,210), Image.LANCZOS)
        lg.putalpha(lg.split()[3].point(lambda v: int(v*0.12)))
        card.paste(lg, (10, ch-206), lg)
    mask = Image.new('L', (CW,ch), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0,0,CW-1,ch-1], radius=36, fill=255)
    img.paste(card, (M,y), mask)
    d = ImageDraw.Draw(img)

    f_title, f_note, f_lab, f_reset, f_pct = font(36,True), font(23), font(27), font(23), font(31,True)
    ix = M + PAD
    if os.path.isfile(lp):
        ic = Image.open(lp).convert('RGBA').resize((32,32), Image.LANCZOS)
        img.paste(ic, (ix, y+30), ic); ix += 46
    d.text((ix, y+28), title, font=f_title, fill=th['title'])
    nw = d.textlength('刚刚更新', font=f_note)
    d.text((M+CW-PAD-nw, y+38), '刚刚更新', font=f_note, fill=th['dim'])

    # 进度条可用宽度 = 卡片内宽（左右各留 PAD）
    BY0, BY1 = M+PAD, M+CW-PAD
    BW = BY1 - BY0

    ry = y + 86
    for lab, reset, pct in rows:
        d.text((M+PAD, ry), lab, font=f_lab, fill=th['sub'])
        ptw = d.textlength('%d%%' % pct, font=f_pct)
        d.text((BY1-ptw, ry-3), '%d%%' % pct, font=f_pct, fill=th['title'])
        rw = d.textlength(reset, font=f_reset)
        d.text((BY1-ptw-14-rw, ry+3), reset, font=f_reset, fill=th['dim'])
        by = ry + 40
        # 轨道
        tr = th['track'] + (TRACK_ALPHA[theme],) if len(th['track']) == 3 else th['track']
        d.rounded_rectangle([BY0, by, BY1, by+BAR_H], radius=BAR_H//2, fill=tr)
        if pct > 0:
            d.rounded_rectangle([BY0, by, BY0+max(BAR_H,int(BW*pct/100)), by+BAR_H], radius=BAR_H//2, fill=th['bar'])
        ry += 74
    y += ch + GAP

img = img.crop((0, 0, W, y - GAP + 56))
img.save(OUT)
print('saved', OUT, img.size)
