"""Объёмная хмаринка: палитры, геометрия, рисование и значок для трея."""

TRANS = "#010203"           # цвет, который Windows делает прозрачным
RED = "#e0524d"
GREEN = "#3fbf7f"
BG = "#1e2227"

PAL = {
    # свет есть: светлая «солнечная» хмаринка
    "on": dict(shade="#8fb0e0", mid="#bfd6f5", light="#f2f8ff", gloss="#ffffff",
               text="#1f3b63", sub="#3d5f8f", bar_edge="#6f8fc4"),
    # света нет: тёмная «грозовая» хмаринка
    "off": dict(shade="#2a3040", mid="#454f66", light="#657190", gloss="#8e9bba",
                text="#ffffff", sub="#d3dbeb", bar_edge="#1d2230"),
}

# Круги хмаринки в полотне 400x300
CIRCLES = [(80, 210, 48), (140, 210, 48), (200, 210, 48), (260, 210, 48),
           (320, 210, 48), (125, 150, 52), (200, 115, 68), (275, 150, 52)]
RECT = (80, 160, 320, 258)
# (изменение радиуса, сдвиг x, сдвиг y, цвет): тёмный край -> середина -> светлый
# центр, сдвинутый вверх-влево, даёт эффект «надутого» объёма
LAYERS = [(0, 0, 0, "shade"), (-6, -4, -6, "mid"), (-16, -9, -13, "light")]
GLOSS = [(158, 62, 206, 74), (92, 128, 112, 138)]   # блики


def cloud_shapes(pal, s=1.0):
    """Фигуры хмаринки: ('oval'|'rect', (x0, y0, x1, y1), цвет)."""
    out = []
    for dr, dx, dy, key in LAYERS:
        col = pal[key]
        for cx, cy, r in CIRCLES:
            rr = r + dr
            out.append(("oval", (cx + dx - rr, cy + dy - rr,
                                 cx + dx + rr, cy + dy + rr), col))
        x0, y0, x1, y1 = RECT
        out.append(("rect", (x0 - dr + dx, y0 - dr + dy,
                             x1 + dr + dx, y1 + dr + dy), col))
    for box in GLOSS:
        out.append(("oval", box, pal["gloss"]))
    return [(k, tuple(v * s for v in box), c) for k, box, c in out]


def accent_shapes(kind, s=1.0):
    """Солнце (свет есть) или молния (нет) — рисуется ПОД хмаринкой."""
    out = []
    if kind == "on":
        for r, col in ((46, "#fff1b0"), (36, "#ffe27a"), (28, "#ffc83d")):
            out.append(("oval", (335 - r, 62 - r, 335 + r, 62 + r), col))
    else:
        pts = [(330, 14), (298, 72), (322, 72), (306, 120),
               (354, 54), (328, 54), (346, 14)]
        out.append(("poly", tuple(v for p in pts for v in p), "#ffd84a"))
    return [(k, tuple(v * s for v in box), c) for k, box, c in out]


def draw_cloud(canvas, kind, s=1.0):
    """Рисует хмаринку на tk.Canvas (kind: 'on' или 'off')."""
    canvas.delete("all")
    for shape, box, col in accent_shapes(kind, s) + cloud_shapes(PAL[kind], s):
        if shape == "oval":
            canvas.create_oval(*box, fill=col, outline="")
        elif shape == "rect":
            canvas.create_rectangle(*box, fill=col, outline="")
        else:
            canvas.create_polygon(*box, fill=col, outline="#e0a800", width=2)


def draw_bar(canvas, intervals, now_m, s, pal):
    """Мини-шкала суток внутри хмаринки."""
    x0, x1, y0, y1 = 115 * s, 285 * s, 226 * s, 238 * s
    w = x1 - x0
    px = lambda m: x0 + m / 1440 * w
    canvas.create_rectangle(x0, y0, x1, y1, fill=GREEN, outline=pal["bar_edge"])
    for f, t in intervals:
        canvas.create_rectangle(px(f), y0, px(t), y1, fill=RED, outline="")
    if now_m is not None:
        canvas.create_line(px(now_m), y0 - 3 * s, px(now_m), y1 + 3 * s,
                           fill=pal["text"], width=max(1, int(2 * s)))


def make_tray_icon(off):
    """Значок для трея: мини-хмаринка + красная/зелёная точка (нужен Pillow)."""
    from PIL import Image, ImageDraw
    pal = PAL["off" if off else "on"]
    size, k = 64, 4
    big = size * k
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = big / 380
    xo, yo = big / 2 - 200 * s, big / 2 - 152.5 * s
    for shape, (x0, y0, x1, y1), col in cloud_shapes(pal, s):
        box = (x0 + xo, y0 + yo, x1 + xo, y1 + yo)
        if shape == "oval":
            d.ellipse(box, fill=col)
        else:
            d.rectangle(box, fill=col)
    r, cx, cy = big * 0.19, big * 0.78, big * 0.78
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=RED if off else GREEN,
              outline="white", width=k * 2)
    return img.resize((size, size), Image.LANCZOS)
