# -*- coding: utf-8 -*-
import os, sys, shutil
sys.stdout.reconfigure(encoding='utf-8', errors='replace')
from PIL import Image

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'out_logos')
DST = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))), 'android', 'res')
DENS = {'mdpi':1, 'hdpi':1.5, 'xhdpi':2, 'xxhdpi':3, 'xxxhdpi':4}
BASE = 96

MAP = {
    'logo_gpt':         'gpt_dark.png',
    'logo_gpt_w':       'gpt_white.png',
    'logo_claude':      'claude_claude.png',
    'logo_claude_w':    'claude_white.png',
    'logo_gemini':      'gemini_white.png',    # 深底用
    'logo_gemini_dark': 'gemini_dark.png',     # 浅底用
    'logo_gemini_w':    'gemini_white.png',
    'logo_deepseek':    'deepseek_dark.png',
    'logo_deepseek_w':  'deepseek_white.png',
    'logo_generic':     'generic.png',
    'logo_generic_w':   'generic_w.png',
}

# 清理旧的 logo_* 资源
for d in DENS:
    p = os.path.join(DST, 'drawable-' + d)
    if os.path.isdir(p):
        for f in os.listdir(p):
            if f.startswith('logo_'):
                os.remove(os.path.join(p, f))

for name, fn in MAP.items():
    src = os.path.join(SRC, fn)
    if not os.path.isfile(src):
        print('缺源文件:', src); continue
    im = Image.open(src).convert('RGBA')
    for dens, k in DENS.items():
        d = os.path.join(DST, 'drawable-' + dens)
        os.makedirs(d, exist_ok=True)
        px = int(BASE * k)
        im.resize((px, px), Image.LANCZOS).save(os.path.join(d, name + '.png'))
    print('%-20s <- %s' % (name, fn))

print('\n落地检查:')
for dens in DENS:
    p = os.path.join(DST, 'drawable-' + dens)
    fs = [f for f in os.listdir(p) if f.startswith('logo_')] if os.path.isdir(p) else []
    print('  drawable-%-8s %d' % (dens, len(fs)))