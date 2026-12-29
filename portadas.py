"""Master Clip - portadas: disenos con un fotograma del propio clip (o una foto tuya)."""
import os
import re
import subprocess

import cv2
import numpy as np

import engine
from engine import hex_rgb

A, P, B, F, M = "Archivo Black", "Poppins ExtraBold", "Bebas Neue", "Abril Fatface", "Permanent Marker"
DESIGNS = {   # nombre, letra, mayusculas, color texto, color destacado
    "caja": ("Caja final", P, True, "#FFFFFF", "#FF5A1F"),
    "palabra": ("Palabra en color", P, False, "#FFFFFF", "#FF5A1F"),
    "titular": ("Titular", "Anton", True, "#FFFFFF", "#FFE500"),
    "lineas": ("Una caja por línea", A, True, "#111111", "#FFE500"),
    "bloque": ("Bloque de color", A, True, "#FFFFFF", "#C4001A"),
    "revista": ("Revista", F, False, "#FFFFFF", "#FFD75E"),
    "cita": ("Cita", F, False, "#FFFFFF", "#FF5A1F"),
    "papel": ("Papel recortado", F, True, "#161310", "#EFE7D6"),
    "marcador": ("Marcador", M, False, "#111111", "#FFE500"),
    "contorno": ("Contorno", A, True, "#FFFFFF", "#C8FF3D"),
    "neon": ("Neón", "Righteous", False, "#FFFFFF", "#FF4FD8"),
    "comic": ("Cómic", "Bangers", True, "#FFE500", "#E4006D"),
    "sello": ("Sello", "Special Elite", True, "#FF3B3B", "#FF3B3B"),
    "marco": ("Marco", B, True, "#FFFFFF", "#C8FF3D"),
    "noticia": ("Última hora", "Russo One", True, "#FFFFFF", "#C4001A"),
    "minimal": ("Minimal", "Poppins SemiBold", False, "#FFFFFF", "#FFFFFF"),
}
LABELS = {"noticia": "ÚLTIMA HORA"}
KEYS = ("design", "text", "size", "dark", "color", "accent", "font", "lines", "y", "frame", "image")


def _font(font, px):
    from PIL import ImageFont
    import estilos
    return ImageFont.truetype(os.path.join(engine.FONTS_DIR, estilos.FONT_FILES.get(
        font, "Poppins-ExtraBold.ttf")), max(8, int(px)))


def _split(words, n):
    """Reparte las palabras en n lineas lo mas parejas posible."""
    n = min(n, len(words))
    best, best_v = None, 1e9

    def rec(i, k, rows):
        nonlocal best, best_v
        if k == 1:
            rows = rows + [" ".join(words[i:])]
            v = max(len(r) for r in rows)
            if v < best_v:
                best, best_v = rows, v
            return
        for j in range(i + 1, len(words) - k + 2):
            rec(j, k - 1, rows + [" ".join(words[i:j])])
    rec(0, n, [])
    return best or [" ".join(words)]


def _lines(text, n):
    if "\n" in text:
        return [x.strip() for x in text.split("\n") if x.strip()][:5]
    words = text.split()[:14]
    if not words:
        return []
    return _split(words, n or (1 if len(text) <= 9 else 2 if len(text) <= 26 else 3
                               if len(text) <= 48 else 4))


def short_text(clip):
    t = re.sub(r"[.…]+$", "", (clip.get("hook") or clip.get("title") or "").strip())
    return " ".join(t.split()[:8])


def draw(bg, c, W, H):
    """bg: imagen BGR ya encuadrada a W x H. Devuelve la portada (BGR)."""
    from PIL import Image, ImageDraw, ImageFilter
    key = c.get("design") if c.get("design") in DESIGNS else "caja"
    _, font, upper, col0, acc0 = DESIGNS[key]
    font = c.get("font") or font
    col, acc = hex_rgb(c.get("color") or col0), hex_rgb(c.get("accent") or acc0)
    dark = float(c.get("dark") if c.get("dark") is not None else 0.5)
    text = (c.get("text") or "").strip()
    text = text.upper() if upper else text
    lines = _lines(text, int(c.get("lines") or 0))
    img = Image.fromarray(cv2.cvtColor(bg, cv2.COLOR_BGR2RGB)).convert("RGBA")
    if not lines:
        return bg
    k = max(0.4, min(2.0, float(c.get("size") or 1)))
    ref = min(W, H)
    px, max_w = ref * 0.19 * k, W * 0.86
    f = _font(font, px)
    widest = max(f.getlength(x) for x in lines)
    if widest > max_w:
        px *= max_w / widest
        f = _font(font, px)
    asc, desc = f.getmetrics()
    lh = px * (1.02 if key in ("titular", "marco", "comic") else 1.16)
    pad = px * 0.28
    if key in ("lineas", "papel", "marcador"):
        lh = px * 1.36
    th = lh * len(lines)
    y0 = H * float(c.get("y") or 0.64) - th / 2
    y0 = max(pad, min(H - th - pad * 1.5, y0))

    # oscurecer detras del texto
    if dark > 0:
        yy = np.arange(H, dtype=np.float32)
        d = np.abs(yy - (y0 + th / 2)) / (th * 0.6 + H * 0.16)
        a = np.clip(1.25 - d, 0, 1) * dark * 235
        sh = np.zeros((H, W, 4), np.uint8)
        sh[..., 3] = a.astype(np.uint8)[:, None]
        img.alpha_composite(Image.fromarray(sh))
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    widths = [f.getlength(x) for x in lines]

    def put(x, y, t, fill, **kw):   # y = parte de arriba de la linea; centra por mayusculas
        d.text((x, y + lh / 2), t, font=f, fill=fill, anchor="lm", **kw)

    def shadow(blur=0.10, alpha=200):
        s = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        sd = ImageDraw.Draw(s)
        for i, x in enumerate(lines):
            sd.text(((W - widths[i]) / 2, y0 + i * lh + lh / 2 + px * 0.05), x, font=f,
                    fill=(0, 0, 0, alpha), anchor="lm")
        return s.filter(ImageFilter.GaussianBlur(px * blur))

    longest = max(re.findall(r"[^\s]+", text), key=len)
    if key in ("caja", "bloque", "noticia"):
        w = max(widths) + pad * 2.2
        x0 = (W - w) / 2
        if key == "bloque":
            d.rectangle([0, y0 - pad * 1.4, W, H if y0 > H * 0.45 else y0 + th + pad * 1.4],
                        fill=acc + (255,))
        else:
            d.rounded_rectangle([x0, y0 - pad * 0.7, x0 + w, y0 + th + pad * 0.7],
                                radius=px * (0.16 if key == "caja" else 0.02), fill=acc + (255,))
        if key == "noticia":
            fl = _font("Russo One", px * 0.42)
            t = LABELS["noticia"]
            lw = fl.getlength(t) + px * 0.5
            d.rectangle([x0, y0 - pad * 0.7 - px * 0.66, x0 + lw, y0 - pad * 0.7],
                        fill=(255, 255, 255, 255))
            d.text((x0 + px * 0.25, y0 - pad * 0.7 - px * 0.33), t, font=fl, fill=acc + (255,),
                   anchor="lm")
        for i, x in enumerate(lines):
            put((W - widths[i]) / 2, y0 + i * lh, x, col + (255,))
    elif key in ("lineas", "papel", "marcador"):
        rng = np.random.default_rng(len(text))
        for i, x in enumerate(lines):
            w, h = widths[i] + pad * 1.6, px * 1.22
            t = Image.new("RGBA", (int(w + px), int(h + px)), (0, 0, 0, 0))
            td = ImageDraw.Draw(t)
            ox, oy = px / 2, px / 2
            j = 0 if key == "lineas" else px * 0.06
            n = max(6, int(w // 40))
            pts = [(ox + w * q / n, oy + rng.uniform(0, j)) for q in range(n + 1)]
            pts += [(ox + w - w * q / n, oy + h - rng.uniform(0, j)) for q in range(n + 1)]
            if key == "papel":
                td.polygon([(a + px * .05, b + px * .07) for a, b in pts], fill=(0, 0, 0, 120))
            td.polygon(pts, fill=(acc if key != "papel" or i % 2 == 0 else (255, 255, 255)) + (255,))
            td.text((ox + w / 2, oy + h / 2), x, font=f, fill=col + (255,), anchor="mm")
            if key != "lineas":
                t = t.rotate(float(rng.uniform(-3.2, 3.2)), resample=Image.BICUBIC, expand=True)
            lay.alpha_composite(t, (max(0, int((W - t.width) / 2)),
                                    max(0, int(y0 + i * lh + lh / 2 - t.height / 2))))
    elif key == "sello":
        w, h = max(widths) + pad * 3, th + pad * 2
        t = Image.new("RGBA", (int(w + px), int(h + px)), (0, 0, 0, 0))
        td = ImageDraw.Draw(t)
        td.rounded_rectangle([px / 2, px / 2, px / 2 + w, px / 2 + h], radius=px * 0.2,
                             outline=acc + (255,), width=max(4, int(px * 0.09)),
                             fill=(255, 255, 255, 225))
        for i, x in enumerate(lines):
            td.text((t.width / 2, px / 2 + pad + i * lh + lh / 2), x, font=f, fill=col + (255,),
                    anchor="mm")
        t = t.rotate(6, resample=Image.BICUBIC, expand=True)
        if t.width > W:
            t = t.resize((W, int(t.height * W / t.width)), Image.LANCZOS)
        lay.alpha_composite(t, (int((W - t.width) / 2), max(0, int(y0 + th / 2 - t.height / 2))))
    else:
        if key == "neon":
            g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            gd = ImageDraw.Draw(g)
            for i, x in enumerate(lines):
                gd.text(((W - widths[i]) / 2, y0 + i * lh + lh / 2), x, font=f, fill=acc + (255,),
                        anchor="lm", stroke_width=int(px * 0.07), stroke_fill=acc + (255,))
            for b in (0.16, 0.05):
                lay.alpha_composite(g.filter(ImageFilter.GaussianBlur(px * b)))
        elif key not in ("comic", "contorno"):
            lay.alpha_composite(shadow())
        d = ImageDraw.Draw(lay)
        if key == "marco":
            m = int(ref * 0.045)
            d.rectangle([m, m, W - m, H - m], outline=acc + (255,), width=max(5, int(ref * 0.012)))
        if key == "revista":
            d.rectangle([W / 2 - px * 0.7, y0 - pad, W / 2 + px * 0.7, y0 - pad + px * 0.06],
                        fill=acc + (255,))
        if key == "cita":
            fq = _font(F, px * 2.4)
            b = d.textbbox((0, 0), "“", font=fq)
            d.text((W / 2 - (b[0] + b[2]) / 2, y0 + px * 0.12 - b[3]), "“", font=fq,
                   fill=acc + (255,))
        last = len(lines) - 1
        for i, x in enumerate(lines):
            x0, y = (W - widths[i]) / 2, y0 + i * lh
            if key == "palabra":
                for wd in x.split():
                    put(x0, y, wd, (acc if wd == longest else col) + (255,))
                    x0 += f.getlength(wd + " ")
            elif key == "comic":
                put(x0 + px * .06, y + px * .08, x, acc + (255,), stroke_width=int(px * .08),
                    stroke_fill=acc + (255,))
                put(x0, y, x, col + (255,), stroke_width=int(px * 0.07),
                    stroke_fill=(15, 15, 15, 255))
            elif key == "contorno":
                solid = i == last
                if solid:
                    put(x0, y, x, acc + (255,), stroke_width=max(3, int(px * 0.035)),
                        stroke_fill=(15, 15, 15, 255))
                else:   # solo el borde: letra ensanchada menos la letra
                    big, inner = Image.new("L", (W, H), 0), Image.new("L", (W, H), 0)
                    ImageDraw.Draw(big).text((x0, y + lh / 2), x, font=f, fill=255, anchor="lm",
                                             stroke_width=max(4, int(px * 0.045)))
                    ImageDraw.Draw(inner).text((x0, y + lh / 2), x, font=f, fill=255, anchor="lm")
                    edge = np.clip(np.array(big, int) - np.array(inner, int), 0, 255)
                    lay.paste(Image.new("RGBA", (W, H), col + (255,)), (0, 0),
                              Image.fromarray(edge.astype(np.uint8)))
            else:
                hot = key == "titular" and i == last and last > 0
                put(x0, y, x, (acc if hot else col) + (255,))
    img.alpha_composite(lay)
    return cv2.cvtColor(np.array(img.convert("RGB")), cv2.COLOR_RGB2BGR)


# ============================================================== fondo
def grab(src, t):
    r = subprocess.run([engine.FFMPEG, "-v", "error", "-ss", f"{max(0, t):.2f}", "-i", src,
                        "-frames:v", "1", "-f", "image2", "-c:v", "png", "-"],
                       capture_output=True, creationflags=engine.NO_WINDOW)
    return cv2.imdecode(np.frombuffer(r.stdout, np.uint8), cv2.IMREAD_COLOR) if r.stdout else None


def frame_to(fr, W, H):
    """Encuadra el fotograma en la cara principal."""
    h, w = fr.shape[:2]
    rows = np.where(cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY).max(axis=1) > 28)[0]
    if len(rows) and rows[-1] - rows[0] > h * 0.3:   # quitar franjas negras
        fr = fr[rows[0]:rows[-1] + 1]
        h = fr.shape[0]
    if w / h <= W / H + 0.02:
        import reacciones
        return reacciones._cover(fr, W, H)
    sc = 640 / w
    faces = engine.detect_faces(cv2.resize(fr, (640, max(2, int(h * sc)))))
    cx = w / 2
    if len(faces):
        b = max(faces, key=lambda q: q[2] * q[3])
        cx = (b[0] + b[2] / 2) / sc
    return engine.compose_frame(fr, "crop", cx, w, h, W, H)


def times(clip, n=6):
    segs = clip.get("segments") or [[clip["start"], clip["end"]]]
    tot = sum(b - a for a, b in segs)
    out = []
    for i in range(n):
        x = tot * (i + 0.5) / n
        for a, b in segs:
            if x <= b - a:
                out.append(round(a + x, 2))
                break
            x -= b - a
    return out


def best_time(src, clip):
    """El fotograma mas nitido con la cara mas grande."""
    best, sc = None, -1.0
    for t in times(clip, 7):
        fr = grab(src, t)
        if fr is None:
            continue
        s = cv2.resize(fr, (640, int(fr.shape[0] * 640 / fr.shape[1])))
        faces = engine.detect_faces(s)
        area = max((f[2] * f[3] for f in faces), default=0) / (640 * 360)
        v = (0.2 + area * 6) * float(np.log1p(cv2.Laplacian(s, cv2.CV_64F).var()))
        if v > sc:
            best, sc = t, v
    return best if best is not None else (clip["start"] + clip["end"]) / 2


def settings(clip, s):
    c = {"design": s.get("cover_design") or "caja", "text": short_text(clip), "size": 1,
         "dark": 0.5, "color": s.get("cover_color") or "", "accent": s.get("cover_accent") or "",
         "font": s.get("cover_font") or "", "lines": 0, "y": 0.64, "frame": None, "image": ""}
    c.update({k: v for k, v in (clip.get("cover") or {}).items() if k in KEYS and v is not None})
    return c


_BG = {}


def background(src, clip, c, folder, W, H):
    if c.get("image"):
        p = os.path.join(folder, os.path.basename(c["image"]))
        if os.path.exists(p):
            im = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
            if im is not None:
                return frame_to(im, W, H)
    t = c.get("frame")
    if t is None:
        t = best_time(src, clip)
        c["frame"] = t
    key = (src, t, W, H)
    if key not in _BG:
        fr = grab(src, float(t))
        if fr is None:
            raise RuntimeError("No pude leer ese momento del video.")
        if len(_BG) > 12:
            _BG.clear()
        _BG[key] = frame_to(fr, W, H)
    return _BG[key].copy()


def render(src, clip, s, folder, c=None, scale=1.0):
    W, H = engine.ASPECTS.get(s["aspect"], engine.ASPECTS["9:16"])
    c = c or settings(clip, s)
    img = draw(background(src, clip, c, folder, W, H), c, W, H)
    lp = engine.logo_path()
    if s.get("logo_on") and lp:
        logo = engine.render_logo(lp, W, s)
        m = int(W * 0.05)
        engine.blend(img, logo, W - logo.shape[1] - m if s.get("logo_pos", "tr").endswith("r")
                     else m, int(H * 0.14) if H > W * 1.5 else m, float(s.get("logo_alpha") or 1))
    if scale != 1:
        img = cv2.resize(img, (int(W * scale), int(H * scale)), interpolation=cv2.INTER_AREA)
    return img, c


def save(img, path, q=92):
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, q])
    buf.tofile(path)


def make(src, clip, s, folder):
    """Guarda <clip>_portada.jpg y devuelve (archivo, ajustes, imagen)."""
    img, c = render(src, clip, s, folder)
    c = c if clip.get("cover") else None   # automatica: que siga al titulo si cambia
    name = f"{clip['name']}_portada.jpg"
    save(img, os.path.join(folder, name))
    return name, c, img
