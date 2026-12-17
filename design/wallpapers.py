#!/usr/bin/env python3
"""Draft wallpapers for Lethe. Writes out/<name>.svg (desktop), <name>-boot.svg and sheet.svg."""
import math, os, random

def wordmark(cx, y, h, color, opacity=0.9):
    """LETHE as thin geometric strokes, so no font is needed."""
    w, gap = h * 0.62, h * 0.95
    x = cx - (5 * w + 4 * gap) / 2
    E = lambda x: f"M{x+w} {y}H{x}V{y+h}H{x+w}M{x} {y+h/2}H{x+w*0.82}"
    d = (f"M{x} {y}V{y+h}H{x+w}" + E(x + (w+gap)) +
         f"M{x+2*(w+gap)} {y}h{w}M{x+2*(w+gap)+w/2} {y}v{h}" +
         f"M{x+3*(w+gap)} {y}v{h}M{x+3*(w+gap)+w} {y}v{h}M{x+3*(w+gap)} {y+h/2}h{w}" + E(x + 4*(w+gap)))
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-opacity="{opacity}" stroke-width="{max(1.2, h*0.055):.1f}" stroke-linecap="round" stroke-linejoin="round"/>'

def grad(i, stops, x2=0, y2=1):
    s = "".join(f'<stop offset="{o}" stop-color="{c}" stop-opacity="{a}"/>' for o, c, a in stops)
    return f'<linearGradient id="{i}" x1="0" y1="0" x2="{x2}" y2="{y2}">{s}</linearGradient>'

# 1. Moonwater: a pale moon and its broken reflection.
def moonwater(p, W, H, horizon):
    r = random.Random(7); mx, mr = W * 0.5, H * 0.13; my = horizon - mr * 1.45
    out = [f'<defs>{grad(p+"sky", [(0,"#05070f",1),(1,"#1d2b4a",1)])}{grad(p+"sea", [(0,"#15213b",1),(1,"#03050b",1)])}'
           f'{grad(p+"moon", [(0,"#f6f1e4",1),(1,"#b9c4da",1)])}'
           f'<radialGradient id="{p}halo"><stop offset="0" stop-color="#cdd8f0" stop-opacity="0.45"/><stop offset="1" stop-color="#cdd8f0" stop-opacity="0"/></radialGradient></defs>',
           f'<rect width="{W}" height="{horizon}" fill="url(#{p}sky)"/>']
    for _ in range(170):
        out.append(f'<circle cx="{r.uniform(0,W):.0f}" cy="{r.uniform(0,horizon*0.85):.0f}" r="{r.choice([.6,.8,1,1.6])*H/1200:.1f}" fill="#dfe6f5" opacity="{r.uniform(.15,.8):.2f}"/>')
    out += [f'<circle cx="{mx}" cy="{my}" r="{mr*2.8}" fill="url(#{p}halo)"/>', f'<circle cx="{mx}" cy="{my}" r="{mr}" fill="url(#{p}moon)"/>',
            f'<rect y="{horizon}" width="{W}" height="{H-horizon}" fill="url(#{p}sea)"/>']
    y, k = horizon + H * 0.006, 0
    while y < H:
        t = (y - horizon) / (H - horizon)
        for _ in range(2 + int(t * 5)):
            ln = mr * r.uniform(.15, 1.5 - t) ; x = mx + r.gauss(0, mr * (0.35 + t * 0.9))
            out.append(f'<path d="M{x-ln/2:.0f} {y:.0f}h{ln:.0f}" stroke="#e8e6da" stroke-width="{H*(0.0018+t*0.003):.1f}" stroke-linecap="round" opacity="{max(0,(1-t)*r.uniform(.25,.9)):.2f}"/>')
        for _ in range(9):
            out.append(f'<path d="M{r.uniform(0,W):.0f} {y+r.uniform(-4,4):.0f}h{r.uniform(20,140)*W/1920:.0f}" stroke="#7f95c4" stroke-width="{H*.0012:.1f}" stroke-linecap="round" opacity="{r.uniform(.05,.2):.2f}"/>')
        k += 1; y += H * (0.011 + t * 0.022)
    return "".join(out)

# 2. Far shore: misty ridges and the river running between them.
def farshore(p, W, H, horizon):
    r = random.Random(3)
    out = [f'<defs>{grad(p+"sky", [(0,"#2a2f55",1),(.55,"#8a6d8f",1),(1,"#f0b59a",1)])}{grad(p+"river", [(0,"#f3c3a5",1),(.35,"#8d7798",1),(1,"#252a4c",1)])}'
           f'{grad(p+"mist", [(0,"#f0c4b4",0),(.6,"#f0c4b4",.28),(1,"#f0c4b4",0)])}</defs>',
           f'<rect width="{W}" height="{H}" fill="url(#{p}sky)"/>', f'<circle cx="{W*.5}" cy="{horizon-H*.14}" r="{H*.065}" fill="#ffe3c4"/>']
    for i, col in enumerate(["#9a7896", "#6f5d86", "#4c466f", "#323459"]):
        base = horizon - H * 0.10 + i * H * 0.045; ph = [r.uniform(0, 6.28) for _ in range(3)]
        pts = []
        for j in range(0, 101):
            x = W * j / 100; u = j / 100
            dip = min(1, abs(u - .5) * 2.6)
            y = base - H * (0.13 - i*0.012) * dip * (0.65 + 0.25*math.sin(u*9+ph[0]) + 0.14*math.sin(u*23+ph[1]) + 0.05*math.sin(u*61+ph[2]))
            pts.append(f"{x:.0f} {y:.0f}")
        out.append(f'<path d="M0 {H}L{"L".join(pts)}L{W} {H}Z" fill="{col}"/>')
        out.append(f'<rect y="{base-H*.07}" width="{W}" height="{H*.09}" fill="url(#{p}mist)"/>')
    # Valley floor, fading from the last ridge into the foreground.
    out.append(f'<defs>{grad(p+"floor", [(0,"#323459",0),(.18,"#3d3a62",1),(1,"#1f2142",1)])}</defs><rect y="{horizon-H*.02}" width="{W}" height="{H}" fill="url(#{p}floor)"/>')
    h = horizon + H * 0.04
    out.append(f'<path d="M{W*.492} {h}C{W*.53} {h+H*.07} {W*.40} {h+H*.13} {W*.43} {h+H*.2}S{W*.56} {H*.93} {W*.30} {H}H{W*.74}C{W*.70} {H*.9} {W*.48} {h+H*.24} {W*.52} {h+H*.16}S{W*.54} {h+H*.04} {W*.508} {h}Z" fill="url(#{p}river)"/>')
    out.append(f'<path d="M0 {H}V{H*.80}C{W*.14} {H*.77} {W*.24} {H*.90} {W*.40} {H}ZM{W} {H}V{H*.78}C{W*.86} {H*.76} {W*.76} {H*.90} {W*.66} {H}Z" fill="#1b1d38"/>')
    return "".join(out)

# 3. Forgetting: a ring that breaks into dust.
def dissolve(p, W, H, horizon):
    r = random.Random(11); cx, cy, R = W * 0.5, horizon - H * 0.13, H * 0.23
    out = [f'<rect width="{W}" height="{H}" fill="#0c0c0e"/>']
    for _ in range(5200):
        a = r.uniform(-math.pi, math.pi)
        loss = max(0.0, math.cos(a + 0.6)) ** 1.6          # the right upper side comes apart
        drift = r.random() ** 2 * loss
        rad = R + r.gauss(0, R * 0.018) + drift * R * 1.5
        x = cx + rad * math.cos(a) + drift * R * 1.3 + r.gauss(0, R * .03) * loss
        y = cy + rad * math.sin(a) - drift * R * 0.55 + r.gauss(0, R * .03) * loss
        size = H * 0.0026 * (1 - drift * 0.75) * r.uniform(.4, 1.3)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{size:.2f}" fill="{"#e9e2d0" if r.random()>.06 else "#d98a5f"}" opacity="{(1-drift*.85)*r.uniform(.45,1):.2f}"/>')
    return "".join(out)

# 4. Current: flowing lines, like ink pulled along by a river.
def current(p, W, H, horizon):
    out = [f'<defs>{grad(p+"bg", [(0,"#031a1f",1),(1,"#020a10",1)], 1, 1)}{grad(p+"ln", [(0,"#1b6f78",0),(.35,"#4fd0c4",1),(.7,"#c7f0d8",1),(1,"#d8b46a",0)], 1, 0)}</defs>',
           f'<rect width="{W}" height="{H}" fill="url(#{p}bg)"/>']
    for i in range(70):
        t = i / 69; pts = []
        for j in range(0, 121):
            u = j / 120
            y = (horizon - H*.12) + (t - .5) * H * (0.16 + 0.34 * (u - .42) ** 2 * 3) \
                + H * 0.13 * math.sin(u * 5.2 + t * 1.7) + H * 0.045 * math.sin(u * 11 - t * 4.1)
            pts.append(f"{u*W:.0f} {y:.1f}")
        out.append(f'<path d="M{"L".join(pts)}" fill="none" stroke="url(#{p}ln)" stroke-width="{H*.0012:.2f}" opacity="{0.18+0.62*math.sin(math.pi*t)**2:.2f}"/>')
    return "".join(out)

DESIGNS = [("1-moonwater", moonwater, "#eef0f6", 0.62), ("2-far-shore", farshore, "#fdeee2", 0.50),
           ("3-forgetting", dissolve, "#e9e2d0", 0.64), ("4-current", current, "#d9f4e8", 0.60)]

def svg(W, H, body):
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">{body}</svg>'

def desktop(name, fn, ink, hz, p):
    W, H = 1920, 1200
    wy = {"1-moonwater": H*.15, "2-far-shore": H*.17, "3-forgetting": H*.76, "4-current": H*.80}[name]
    return fn(p, W, H, H * hz) + wordmark(W/2, wy, H*.034, ink)

def boot(name, fn, ink, hz, p):
    W, H = 800, 600
    horizon = {"1-moonwater": H*.50, "2-far-shore": H*.36, "3-forgetting": H*.40, "4-current": H*.45}[name]
    wy = {"1-moonwater": H*.07, "2-far-shore": H*.07, "3-forgetting": H*.56, "4-current": H*.56}[name]
    return fn(p, W, H, horizon) + wordmark(W/2, wy, H*.045, ink)

os.makedirs("out", exist_ok=True)
sheet, y = [], 0
for n, (name, fn, ink, hz) in enumerate(DESIGNS):
    d, b = desktop(name, fn, ink, hz, f"d{n}"), boot(name, fn, ink, hz, f"b{n}")
    open(f"out/{name}.svg", "w").write(svg(1920, 1200, d))
    open(f"out/{name}-boot.svg", "w").write(svg(800, 600, b))
    menu = "".join(f'<text x="400" y="{440+i*28}" text-anchor="middle" font-family="DejaVu Sans Mono" font-size="15" fill="{ink}" opacity="{1 if i==0 else .6}">{t}</text>'
                   for i, t in enumerate(["Lethe", "Lethe (safe graphics)", "Lethe - admin (sudo)", "Utilities..."]))
    pill = f'<rect x="320" y="423" width="160" height="25" rx="12" fill="{ink}" opacity="0.18"/>'
    panel = '<rect width="1920" height="44" fill="#05070c" opacity="0.72"/><text x="20" y="29" font-family="DejaVu Sans" font-size="19" fill="#dfe6f0">Lethe</text><circle cx="1690" cy="22" r="8" fill="#3fbf5f"/><text x="1706" y="29" font-family="DejaVu Sans" font-size="19" fill="#dfe6f0">Tor</text><text x="1776" y="29" font-family="DejaVu Sans" font-size="19" fill="#dfe6f0">01:40</text>'
    dock = '<rect x="800" y="1102" width="320" height="86" rx="22" fill="#05070c" opacity="0.6"/>' + "".join(f'<circle cx="{848+i*75}" cy="1145" r="28" fill="{c}"/>' for i, c in enumerate(["#7d3fc0","#8a8f98","#5aa83c","#474b52"]))
    sheet.append(f'<text x="24" y="{y+44}" font-family="DejaVu Sans" font-size="30" fill="#ffffff">{name[0]}. {name[2:].replace("-", " ").title()}</text>'
                 f'<svg x="24" y="{y+64}" width="960" height="600" viewBox="0 0 1920 1200">{d}{panel}{dock}</svg>'
                 f'<svg x="1008" y="{y+64}" width="800" height="600" viewBox="0 0 800 600">{b}{pill}{menu}</svg>')
    y += 690
open("out/sheet.svg", "w").write(svg(1832, y, f'<rect width="1832" height="{y}" fill="#2b2d31"/>' + "".join(sheet)))
