"""Titulos en pantalla: disenos y animaciones de entrada."""
import functools
import io
import math
import os
import random
import re

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import engine

# font, size: letra y tamano (parte del ancho). box: fondo. ink: color de letra ("brand" = marca,
# "auto" = negro o blanco segun el fondo). El resto son adornos que dibuja _draw.
P, K = "Poppins-ExtraBold.ttf", (11, 12, 15)
SPECS = {
    "noticia": dict(name="Noticia", font="Anton-Regular.ttf", size=.066, upper=1, box="recta",
                    fill="#FFFFFF", ink="#0B0C0F", tag="NOTICIA", tag_fill="#D90429", anim="barrido"),
    "urgente": dict(name="Urgente", font="ArchivoBlack-Regular.ttf", size=.054, upper=1, box="franja",
                    fill="#D90429", ink="#FFFFFF", tag="URGENTE", tag_fill="#FFE500", anim="golpe"),
    "ultima": dict(name="Última hora", font="BebasNeue-Regular.ttf", size=.078, upper=1, box="recta",
                   fill="#0B0C0F", ink="#FFFFFF", tag="ÚLTIMA HORA", tag_fill="brand", anim="izquierda"),
    "dato": dict(name="Dato", font=P, size=.05, box="redonda", fill="#0B0C0F", ink="#FFFFFF",
                 tag="DATO", tag_fill="brand", anim="subir"),
    "barra": dict(name="Barra lateral", font="Poppins-SemiBold.ttf", size=.052, box="barra",
                  fill="#0B0C0F", ink="#FFFFFF", left=1, anim="izquierda"),
    "pregunta": dict(name="Pregunta", font=P, size=.05, box="redonda", fill="#FFFFFF", ink="#0B0C0F",
                     badge="?", anim="salto"),
    "cita": dict(name="Cita", font="DMSerifDisplay-Italic.ttf", size=.062, box="redonda",
                 fill="#FFFFFF", ink="#0B0C0F", badge="“", anim="aparecer"),
    "globo": dict(name="Globo de cómic", font="LuckiestGuy-Regular.ttf", size=.058, upper=1,
                  box="globo", fill="#FFFFFF", ink="#0B0C0F", anim="salto"),
    "comic": dict(name="Cómic", font="Bangers-Regular.ttf", size=.088, upper=1, ink="#FFE500",
                  stroke="#0B0C0F", sw=.1, offset="#D90429", tilt=3, anim="golpe"),
    "retro3d": dict(name="Retro 3D", font="TitanOne-Regular.ttf", size=.07, ink="#FFFFFF",
                    extrude="brand", stroke="#0B0C0F", sw=.05, anim="salto"),
    "neon_rosa": dict(name="Neón rosa", font="Righteous-Regular.ttf", size=.07, ink="#FFFFFF",
                      glow="#FF2D9B", anim="parpadeo"),
    "neon_marca": dict(name="Neón de tu marca", font="Righteous-Regular.ttf", size=.07,
                       ink="#FFFFFF", glow="brand", anim="parpadeo"),
    "cine": dict(name="Cine", font="BebasNeue-Regular.ttf", size=.075, upper=1, ink="#FFFFFF",
                 rules="#FFFFFF", shadow=1, anim="aparecer"),
    "elegante": dict(name="Elegante", font="AbrilFatface-Regular.ttf", size=.06, box="marco",
                     fill="#0B0C0F", ink="#F5E9C8", anim="aparecer"),
    "maquina": dict(name="Máquina de escribir", font="SpecialElite-Regular.ttf", size=.054,
                    box="recta", fill="#F3EBD6", ink="#241F1A", anim="barrido"),
    "pixel": dict(name="Videojuego", font="PressStart2P-Regular.ttf", size=.036, upper=1,
                  box="pixel", fill="#0B0C0F", ink="brand", lh=1.7, anim="golpe"),
    "degradado": dict(name="Caja degradada", font=P, size=.052, box="redonda", grad=("#7B2FF7", "#F107A3"),
                      fill="#7B2FF7", ink="#FFFFFF", anim="subir"),
    "atardecer": dict(name="Letras degradadas", font="Anton-Regular.ttf", size=.08, upper=1,
                      ink="#FFFFFF", ink_grad=("#FFE93B", "#FF5A1F"), stroke="#0B0C0F", sw=.09, anim="golpe"),
    "contorno": dict(name="Solo contorno", font="ArchivoBlack-Regular.ttf", size=.068, upper=1,
                     hollow="brand", sw=.085, shadow=1, anim="barrido"),
    "dos_colores": dict(name="Dos colores", font="Anton-Regular.ttf", size=.08, upper=1, ink="#FFFFFF",
                        accent="brand", stroke="#0B0C0F", sw=.09, anim="salto"),
    "palabra": dict(name="Palabra marcada", font=P, size=.058, ink="#FFFFFF", mark="brand",
                    stroke="#0B0C0F", sw=.07, anim="subir"),
    "precaucion": dict(name="Cinta de precaución", font="BlackOpsOne-Regular.ttf", size=.056, upper=1,
                       box="cinta", fill="#FFD400", ink="#0B0C0F", tilt=2, anim="izquierda"),
    "papel": dict(name="Papel roto", font="SpecialElite-Regular.ttf", size=.056, box="papel",
                  fill="#FBFAF5", ink="#1A1A1A", tilt=-1.5, anim="caer"),
    "subrayado": dict(name="Subrayado", font=P, size=.06, ink="#FFFFFF", under="brand", shadow=1,
                      anim="barrido"),
    "bloques": dict(name="Bloques", font="ArchivoBlack-Regular.ttf", size=.056, upper=1, blocks=1,
                    ink="auto", left=1, tilt=2, anim="izquierda"),
    "pegatina": dict(name="Pegatina", font="TitanOne-Regular.ttf", size=.068, ink="brand",
                     stroke="#FFFFFF", sw=.2, inner=.07, shadow=1, tilt=2, anim="salto"),
    "cristal": dict(name="Cristal", font="Poppins-SemiBold.ttf", size=.05, box="cristal",
                    fill="#0B0C0F", ink="#FFFFFF", anim="aparecer"),
    "manuscrito": dict(name="Manuscrito", font="Pacifico-Regular.ttf", size=.068, ink="#FFFFFF",
                       shadow=1, stroke="#0B0C0F", sw=.05, lh=1.5, anim="barrido"),
}
ANIMS = {"auto": "La del diseño", "ninguna": "Sin animación", "aparecer": "Aparecer suave",
         "subir": "Subir", "caer": "Caer", "izquierda": "Entrar de lado", "salto": "Salto",
         "golpe": "Golpe", "barrido": "Descubrirse", "parpadeo": "Parpadeo de neón"}
FPS, STEPS = 30, 12


def names():
    return {**engine.TITLE_STYLES, **{k: v["name"] for k, v in SPECS.items()}}


@functools.lru_cache(maxsize=128)
def _font(name, px):
    return ImageFont.truetype(os.path.join(engine.FONTS_DIR, name), px)


def clean(text):
    """Las letras de los titulos no traen emojis: saldrian como cuadritos."""
    return " ".join("".join(c for c in str(text) if ord(c) < 0x2190 and ord(c) != 0x200d).split())


def _rgb(c, brand):
    return engine.hex_rgb(brand if c == "brand" else c)


def _on(c):
    return K if .299 * c[0] + .587 * c[1] + .114 * c[2] > 125 else (255, 255, 255)


def _wrap(text, font, max_w):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if cur and font.getlength(t) > max_w:
            lines.append(cur)
            cur = w
        else:
            cur = t
    return lines + ([cur] if cur else [])


def _grad(size, c1, c2, diag=False):
    w, h = size
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    f = (x / max(1, w) if diag else y / max(1, h))[..., None]
    a = np.array(c1, np.float32) * (1 - f) + np.array(c2, np.float32) * f
    return Image.fromarray(np.dstack([a, np.full((h, w), 255)]).astype(np.uint8), "RGBA")


def options(s):
    """Letra, tamano y colores que eligio el usuario (vacio = los del diseno)."""
    import estilos
    ok = lambda c: c if re.fullmatch(r"#[0-9a-fA-F]{6}", str(c or "")) else ""
    try:
        size = max(.5, min(1.8, float(s.get("title_size") or 1)))
    except (TypeError, ValueError):
        size = 1.0
    return {"font": estilos.FONT_FILES.get(s.get("title_font") or "", ""), "size": size,
            "ink": ok(s.get("title_ink")), "box": ok(s.get("title_box"))}


def _custom(sp, o):
    sp = dict(sp)
    if o.get("font"):
        sp["font"] = o["font"]
    if o.get("box"):
        b = o["box"]
        hit = [k for k in ("glow", "extrude", "hollow", "accent", "mark", "under", "offset", "rules")
               if sp.get(k)]
        if sp.get("box") or sp.get("blocks"):
            sp.update(fill=b, blocks_fill=b)
            sp.pop("grad", None)
            if sp.get("ink") != "auto":
                sp["ink"] = "#0B0C0F" if _on(engine.hex_rgb(b)) == K else "#FFFFFF"
        elif sp.get("ink_grad"):
            sp["ink_grad"] = tuple("#%02x%02x%02x" % tuple(int(v + (255 - v) * k) for v in engine.hex_rgb(b))
                                   for k in (.55, 0))
        elif hit:
            sp.update({k: b for k in hit})
        else:
            sp["stroke"] = b
    if o.get("ink"):
        sp.pop("ink_grad", None)
        sp.update(ink=o["ink"], ink_own=o["ink"])
        if sp.get("hollow") and not o.get("box"):
            sp["hollow"] = o["ink"]
    return sp


def render(text, OW, brand, sid, o=None):
    """Titulo del diseno `sid` como RGBA (numpy)."""
    o = o or {}
    sp = _custom(SPECS[sid], o)
    text = clean(text) or " "
    text = text.upper() if sp.get("upper") else text
    size, max_w = int(OW * sp["size"] * o.get("size", 1)), OW * (.70 if sp.get("badge") else .80)
    while True:
        f = _font(sp["font"], size)
        lines = _wrap(text, f, max_w)
        if (len(lines) <= (3 if o.get("size", 1) <= 1 else 4) and max(f.getlength(l) for l in lines) <= max_w) or size < OW * .03:
            break
        size = int(size * .93)
    lines = lines[:5]
    u = size
    lh = int(u * sp.get("lh", 1.42 if sp.get("blocks") else 1.2))
    wd = [f.getlength(l) for l in lines]
    tw, th = int(max(wd)), lh * len(lines)
    px, py = int(u * .6), int(u * .38)
    m = int(u * 1.1)                      # aire para sombras, brillos y etiquetas
    bw = OW if sp.get("box") in ("franja", "cinta") else tw + 2 * px
    lead = int(u * .35) if sp.get("box") == "barra" else 0
    bw += lead if bw != OW else 0
    band = int(u * .42) if sp.get("box") == "cinta" else 0
    bh = th + 2 * py + 2 * band
    W, H = bw + 2 * m, bh + 2 * m
    x0, y0, x1, y1 = m, m, m + bw, m + bh
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill = _rgb(sp.get("fill", "#0B0C0F"), brand)
    asc, desc = f.getmetrics()
    dy = (lh - (asc + desc)) / 2
    pos = [(x0 + px + lead if sp.get("left") else (W - w) / 2, y0 + py + band + i * lh + dy)
           for i, w in enumerate(wd)]
    _box(img, d, sp, fill, brand, (x0, y0, x1, y1), u, band)
    ink = _rgb(sp.get("ink", "#FFFFFF"), brand) if sp.get("ink") != "auto" else None
    sw = max(1, int(u * sp.get("sw", 0))) if sp.get("sw") else 0

    def put(target, dx=0, dy_=0, col=(255, 255, 255), width=0, scol=None):
        q = ImageDraw.Draw(target)
        for l, (x, y) in zip(lines, pos):
            q.text((x + dx, y + dy_), l, font=f, fill=tuple(col) + (255,), stroke_width=width,
                   stroke_fill=tuple(scol or col) + (255,))

    if sp.get("shadow"):
        s = Image.new("RGBA", img.size, (0, 0, 0, 0))
        put(s, 0, u * .06, (0, 0, 0), sw + max(1, int(u * .03)))
        s = s.filter(ImageFilter.GaussianBlur(u * .1))
        img = Image.alpha_composite(Image.alpha_composite(img, s), s)
    if sp.get("glow"):
        g = _rgb(sp["glow"], brand)
        for r, k in ((.42, 2), (.16, 2)):
            s = Image.new("RGBA", img.size, tuple(g) + (0,))
            put(s, 0, 0, g, max(1, int(u * .07)))
            s = s.filter(ImageFilter.GaussianBlur(u * r))
            for _ in range(k):
                img = Image.alpha_composite(img, s)
        put(img, 0, 0, g, max(1, int(u * .035)))
    if sp.get("offset"):
        put(img, u * .07, u * .08, _rgb(sp["offset"], brand), sw)
    if sp.get("extrude"):
        n, c = max(3, int(u * .16)), _rgb(sp["extrude"], brand)
        put(img, n, n, K, sw + max(1, int(u * .03)))
        for i in range(n, 0, -1):
            put(img, i, i, [int(v * .72) for v in c] if i > 2 else c, sw)
    d = ImageDraw.Draw(img)
    if sp.get("under"):
        c, rng = _rgb(sp["under"], brand), random.Random(3)
        for (x, y), w in zip(pos, wd):
            yy = y + asc + u * .1
            top = [(x - u * .1 + (w + u * .2) * i / 12, yy - u * .1 + rng.uniform(-.03, .03) * u)
                   for i in range(13)]
            bot = [(a, b + u * .16 + rng.uniform(-.03, .03) * u) for a, b in reversed(top)]
            d.polygon(top + bot, fill=c + (255,))
    if sp.get("rules"):
        c = _rgb(sp["rules"], brand) + (255,)
        for yy in (y0 + py * .3, y1 - py * .3):
            d.line([(x0 + bw * .12, yy), (x1 - bw * .12, yy)], fill=c, width=max(2, int(u * .035)))
    if sp.get("blocks"):
        for i, ((x, y), w) in enumerate(zip(pos, wd)):
            c = _rgb(sp.get("blocks_fill", "brand"), brand)
            c = c if i % 2 == 0 else _on(c)
            yy = y0 + py + i * lh
            d.rectangle([x - u * .35, yy, x + w + u * .35, yy + lh - 1], fill=tuple(c) + (255,))
            own = _rgb(sp["ink_own"], brand) if sp.get("ink_own") and i % 2 == 0 else _on(c)
            d.text((x, y), lines[i], font=f, fill=tuple(own) + (255,))
    elif sp.get("hollow"):
        s, h = Image.new("L", img.size, 0), Image.new("L", img.size, 0)
        for l, p_ in zip(lines, pos):
            ImageDraw.Draw(s).text(p_, l, font=f, fill=255, stroke_width=sw, stroke_fill=255)
            ImageDraw.Draw(h).text(p_, l, font=f, fill=255)
        c = Image.new("RGBA", img.size, _rgb(sp["hollow"], brand) + (255,))
        img.paste(c, (0, 0), ImageChops.subtract(s, h))
        img.putalpha(ImageChops.subtract(img.getchannel("A"), h.point(lambda v: int(v * .55))))
    elif sp.get("accent") or sp.get("mark"):
        key = max(text.split(), key=lambda w: len(engine.bare(w)))
        done, ac = False, _rgb(sp.get("accent") or sp["mark"], brand)
        for l, (x, y) in zip(lines, pos):
            for w in l.split():
                hit = w == key and not done
                wl = f.getlength(w)
                if hit and sp.get("mark"):
                    d.rounded_rectangle([x - u * .14, y + (asc + desc) * .06, x + wl + u * .14,
                                         y + (asc + desc) * .96], radius=u * .16, fill=ac + (255,))
                    d.text((x, y), w, font=f, fill=tuple(_on(ac)) + (255,))
                else:
                    d.text((x, y), w, font=f, fill=(ac if hit else ink) + (255,), stroke_width=sw,
                           stroke_fill=K + (255,))
                done = done or hit
                x += f.getlength(w + " ")
    else:
        put(img, 0, 0, ink, sw, _rgb(sp["stroke"], brand) if sp.get("stroke") else None)
        if sp.get("inner"):
            put(img, 0, 0, ink, max(1, int(u * sp["inner"])), K)
        if sp.get("ink_grad"):
            h = Image.new("L", img.size, 0)
            for i, (l, p_) in enumerate(zip(lines, pos)):
                lm = Image.new("L", img.size, 0)
                ImageDraw.Draw(lm).text(p_, l, font=f, fill=255)
                h = ImageChops.lighter(h, lm)
                g = Image.new("RGBA", img.size, (0, 0, 0, 0))
                g.paste(_grad((W, lh), *[_rgb(c, brand) for c in sp["ink_grad"]]),
                        (0, int(y0 + py + i * lh)))
                img.paste(g, (0, 0), lm)
    d = ImageDraw.Draw(img)
    if sp.get("tag"):
        tf, c = _font("ArchivoBlack-Regular.ttf", int(u * .42)), _rgb(sp["tag_fill"], brand)
        w = tf.getlength(sp["tag"])
        tx = x0 + (px if bw == OW else 0)
        ty = y0 - u * .62
        d.rectangle([tx, ty, tx + w + u * .5, ty + u * .68], fill=c + (255,))
        d.text((tx + u * .25, ty + u * .34), sp["tag"], font=tf, fill=tuple(_on(c)) + (255,), anchor="lm")
    if sp.get("badge"):
        r, c = u * .62, _rgb("brand", brand)
        cx, cy = x0 + r * .35, y0 + r * .1
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=c + (255,), outline=(255, 255, 255, 255),
                  width=max(2, int(u * .06)))
        q = sp["badge"]
        bf = _font("AbrilFatface-Regular.ttf" if q == "“" else P, int(u * (1.5 if q == "“" else .85)))
        b = d.textbbox((0, 0), q, font=bf)
        d.text((cx - (b[0] + b[2]) / 2, cy - (b[1] + b[3]) / 2), q, font=bf, fill=tuple(_on(c)) + (255,))
    if sp.get("tilt"):
        img = img.rotate(sp["tilt"], resample=Image.BICUBIC, expand=True)
    box = img.getbbox() or (0, 0, 1, 1)
    if bw == OW:                          # las franjas van de borde a borde
        c = img.size[0] // 2
        box = (c - OW // 2, box[1], c - OW // 2 + OW, box[3])
    img = img.crop(box)
    if img.width > OW:
        img = img.resize((OW, max(1, img.height * OW // img.width)), Image.LANCZOS)
    return np.array(img)


def _box(img, d, sp, fill, brand, r, u, band):
    kind, (x0, y0, x1, y1) = sp.get("box"), r
    c = fill + (248,)
    if sp.get("grad"):
        mk = Image.new("L", img.size, 0)
        ImageDraw.Draw(mk).rounded_rectangle(r, radius=u * .45, fill=255)
        g = Image.new("RGBA", img.size, (0, 0, 0, 0))
        g.paste(_grad((x1 - x0, y1 - y0), *[_rgb(v, brand) for v in sp["grad"]], diag=True), (x0, y0))
        img.paste(g, (0, 0), mk)
    elif kind in ("recta", "franja"):
        d.rectangle(r, fill=c)
    elif kind == "redonda":
        d.rounded_rectangle(r, radius=u * .45, fill=c)
    elif kind == "barra":
        d.rectangle(r, fill=fill + (225,))
        d.rectangle([x0, y0, x0 + u * .24, y1], fill=_rgb("brand", brand) + (255,))
    elif kind == "marco":
        d.rectangle(r, fill=fill + (215,))
        g = u * .16
        d.rectangle([x0 + g, y0 + g, x1 - g, y1 - g], outline=(245, 233, 200, 255), width=max(1, int(u * .035)))
    elif kind == "cristal":
        d.rounded_rectangle(r, radius=u * .5, fill=fill + (130,), outline=(255, 255, 255, 170),
                            width=max(1, int(u * .035)))
    elif kind == "pixel":
        g = max(3, int(u * .22))
        b = _rgb("brand", brand) + (255,)
        d.rectangle([x0 + g, y0, x1 - g, y1], fill=b)
        d.rectangle([x0, y0 + g, x1, y1 - g], fill=b)
        d.rectangle([x0 + g, y0 + g, x1 - g, y1 - g], fill=c)
    elif kind == "globo":
        o, w = K + (255,), max(3, int(u * .09))
        t = [(x0 + (x1 - x0) * .22, y1 - w), (x0 + (x1 - x0) * .22 + u * .75, y1 - w), (x0 + (x1 - x0) * .16, y1 + u * .6)]
        d.rounded_rectangle(r, radius=u * .8, fill=c, outline=o, width=w)
        d.polygon(t, fill=c)
        d.line([t[0], t[2], t[1]], fill=o, width=w, joint="curve")
    elif kind == "cinta":
        d.rectangle(r, fill=fill + (255,))
        for a, b in ((y0, y0 + band * .8), (y1 - band * .8, y1)):
            h = b - a
            x = x0 - h
            while x < x1:
                d.polygon([(x, b), (x + h, a), (x + 2 * h, a), (x + h, b)], fill=K + (255,))
                x += 2 * h
        img.paste((0, 0, 0, 0), (x1, 0, img.width, img.height))
        img.paste((0, 0, 0, 0), (0, 0, x0, img.height))
    elif kind == "papel":
        rng, n = random.Random(7), 34
        j = lambda: rng.uniform(-.09, .09) * u
        top = [(x0 + (x1 - x0) * i / n, y0 + j()) for i in range(n + 1)]
        bot = [(x0 + (x1 - x0) * i / n, y1 + j()) for i in range(n, -1, -1)]
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).polygon([(a, b + u * .1) for a, b in top + bot], fill=(0, 0, 0, 150))
        img.paste(Image.alpha_composite(img, sh.filter(ImageFilter.GaussianBlur(u * .1))), (0, 0))
        d.polygon(top + bot, fill=fill + (255,))


def anim_of(sid, anim):
    if anim in (None, "", "auto"):
        return SPECS.get(sid, {}).get("anim", "ninguna")
    return anim if anim in ANIMS else "ninguna"


def layers(img, x, y, OW, OH, anim, t_end):
    """El titulo como capas (rgba, x, y, desde, hasta): unas pocas con la entrada y la final."""
    if anim == "ninguna":
        return [(img, x, y, 0, t_end)]
    h, w = img.shape[:2]
    out = []

    def add(i, a, px, py):
        # se recorta aqui: la entrada puede empezar fuera de la pantalla
        px, py = int(px), int(py)
        cx0, cy0, cx1, cy1 = max(0, -px), max(0, -py), min(a.shape[1], OW - px), min(a.shape[0], OH - py)
        if cx1 - cx0 > 1 and cy1 - cy0 > 1:
            out.append((np.ascontiguousarray(a[cy0:cy1, cx0:cx1]), px + cx0, py + cy0,
                        max(0, (i - .5) / FPS), (i + .5) / FPS))

    def alpha(k):
        a = img.copy()
        a[..., 3] = (a[..., 3] * max(0, min(1, k))).astype(np.uint8)
        return a

    for i in range(STEPS):
        k = (i + 1) / (STEPS + 1)
        e = 1 - (1 - k) ** 3
        if anim == "aparecer":
            add(i, alpha(k), x, y)
        elif anim == "subir":
            add(i, alpha(k * 1.6), x, y + (1 - e) * OH * .07)
        elif anim == "caer":
            add(i, img, x, y - (1 - e) * (y + h))
        elif anim == "izquierda":
            add(i, img, x - (1 - e) * (x + w), y)
        elif anim == "barrido":
            add(i, img[:, :max(2, int(w * e))], x, y)
        elif anim == "parpadeo":
            add(i, alpha((.15, .9, .2, .1, 1, .35, .8, .25, 1, .6, 1, 1)[i]), x, y)
        else:
            z = (1 + .9 * (1 - e)) if anim == "golpe" else \
                1 + (2.7 * (k - 1) ** 3 + 1.7 * (k - 1) ** 2)
            z = max(.05, z)
            s = Image.fromarray(img).resize((max(2, int(w * z)), max(2, int(h * z))), Image.BILINEAR)
            a = np.array(s)
            if anim == "golpe":
                a[..., 3] = (a[..., 3] * min(1, k * 2)).astype(np.uint8)
            add(i, a, x + (w - a.shape[1]) / 2, y + (h - a.shape[0]) / 2)
    out.append((img, x, y, (STEPS - .5) / FPS, t_end))
    return out


def preview(sid, text, brand, o=None, W=420, H=200):
    """Muestra para la galeria, sobre un fondo parecido a un video."""
    bg = _grad((W, H), (58, 66, 96), (24, 27, 40)).convert("RGBA")
    img = Image.fromarray(engine.render_title(text, 660, brand, sid, o))
    k = min(W * (1 if img.width >= 660 else .9) / img.width, H * .84 / img.height)
    img = img.resize((max(1, int(img.width * k)), max(1, int(img.height * k))), Image.LANCZOS)
    bg.alpha_composite(img, ((W - img.width) // 2, (H - img.height) // 2))
    b = io.BytesIO()
    bg.convert("RGB").save(b, "JPEG", quality=88)
    b.seek(0)
    return b
