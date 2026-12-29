"""Master Clip - estilos de subtitulos animados (ASS) y estilos propios del usuario.

Cada estilo es un diccionario. `mode` dice como se marca la palabra que se esta diciendo:
  color / soft / box / pop / neon   los de siempre
  kara      las palabras ya dichas quedan pintadas
  reveal    las palabras aparecen al decirse
  ghost     las demas palabras quedan medio transparentes
  under     subraya la palabra
  plain     sin marcar
  papel / marca / cinetico / grad   palabras colocadas una a una (con figuras detras)
"""
import os
import random
import re

import engine
from engine import ass_color, ass_time, bare, chunk_words


def _s(name, font, size, mode, per=3, upper=True, outline=6, shadow=2, **k):
    return {"name": name, "font": font, "size": size, "mode": mode, "per": per,
            "upper": upper, "outline": outline, "shadow": shadow, **k}


STYLES = {
    "clasico": _s("Clásico", "Archivo Black", 0.074, "color", outline=7, shadow=3),
    "caja": _s("Caja", "Archivo Black", 0.072, "marca", outline=5, shadow=0, ink="#0B0C0F",
               angle=0),
    "pop": _s("Pop (palabra a palabra)", "Anton", 0.11, "pop", per=1, outline=8, shadow=4),
    "minimal": _s("Minimal", "Poppins SemiBold", 0.056, "soft", per=5, upper=False, outline=3),
    "neon": _s("Neón", "Anton", 0.088, "neon", outline=4, shadow=0),
    # --- palabras colocadas
    "cinetico": _s("Cinético", "Anton", 0.10, "cinetico", per=4, outline=3, shadow=3,
                   hl="#FF7A1A"),
    "cinetico_serif": _s("Cinético editorial", "Abril Fatface", 0.09, "cinetico", per=4,
                         upper=False, outline=2, shadow=3, hl="#FFD75E"),
    "dos_lineas": _s("Dos líneas", "Bebas Neue", 0.10, "cinetico", per=5, outline=5, shadow=2),
    "marcador": _s("Marcador a mano", "Permanent Marker", 0.075, "marca", upper=False, outline=4,
                   shadow=3, hl="#FF6A3D", ink="#111111", angle=2),
    "resaltador": _s("Resaltador", "Poppins ExtraBold", 0.066, "marca", upper=False, outline=4,
                     shadow=3, hl="#FFE500", ink="#111111", angle=-2),
    "etiqueta_viva": _s("Etiqueta viva", "Titan One", 0.07, "marca", upper=False, outline=4,
                        shadow=3, hl="#FF3DA5", ink="#FFFFFF", angle=3),
    "papel": _s("Papel recortado", "Abril Fatface", 0.076, "papel", outline=0, shadow=0,
                hl="#FF6A3D", paper="#EFE7D6", ink="#161310"),
    "revista": _s("Recortes de revista", "Alfa Slab One", 0.066, "papel", outline=0, shadow=0,
                  hl="#FFD400", paper="#FFFFFF", ink="#111111"),
    "degradado": _s("Degradado vivo", "Poppins ExtraBold", 0.074, "grad", upper=False, outline=4,
                    shadow=2, grad=("#FF7AC8", "#8A3DFF")),
    "cromo": _s("Cromo", "Archivo Black", 0.076, "grad", outline=5, shadow=5,
                grad=("#FFFFFF", "#7C8AA0"), allgrad=True),
    "oro": _s("Oro", "Abril Fatface", 0.080, "grad", upper=False, outline=4, shadow=4,
              grad=("#FFF3B0", "#C98A12"), allgrad=True),
    "fuego": _s("Fuego", "Anton", 0.092, "grad", outline=6, shadow=3,
                grad=("#FFE94A", "#FF2E12")),
    "hielo": _s("Hielo", "Russo One", 0.074, "grad", outline=5, shadow=2,
                grad=("#FFFFFF", "#2FB8FF")),
    # --- una palabra
    "desliza": _s("Una palabra deslizando", "Bebas Neue", 0.125, "pop", per=1, anim="slide",
                  hl="#FFFFFF"),
    "grito": _s("Grito", "Bangers", 0.15, "pop", per=1, outline=9, shadow=5, anim="shake",
                hl="#FFE500"),
    "rebote": _s("Rebote", "Titan One", 0.105, "pop", per=1, upper=False, anim="bounce",
                 outline=8, hl="#FFFFFF"),
    "zoom": _s("Zoom de palabra", "Anton", 0.12, "pop", per=1, anim="zoom", hl="#C8FF3D"),
    # --- activa con otra letra
    "cursiva": _s("Cursiva elegante", "Poppins SemiBold", 0.060, "color", upper=False, per=4,
                  outline=3, hlfont="DM Serif Display", hlitalic=True, hl="#FFFFFF", hlscale=125),
    "neon_firma": _s("Neón encendido", "Poppins ExtraBold", 0.064, "neon", outline=3, shadow=0,
                     hlfont="Pacifico", hl="#FF4FD8", hlscale=115, keepcase=True),
    "romance": _s("Romance", "Lobster", 0.078, "color", upper=False, outline=4, hl="#FF9EC4"),
    # --- pintando mientras se dice
    "karaoke": _s("Karaoke grande", "Bebas Neue", 0.105, "kara", per=4, outline=6),
    "dos_tonos": _s("Dos tonos", "Archivo Black", 0.070, "kara", per=4, hl="#FFC400"),
    "fantasma": _s("Fantasma", "Poppins ExtraBold", 0.066, "ghost", upper=False, per=4,
                   outline=3, hl="#FFFFFF"),
    "subrayado": _s("Subrayado", "Poppins ExtraBold", 0.064, "under", upper=False, per=4,
                    outline=4),
    "maquina": _s("Máquina de escribir", "Special Elite", 0.064, "reveal", upper=False, per=5,
                  outline=4, shadow=0),
    "terminal": _s("Terminal", "Press Start 2P", 0.040, "reveal", upper=False, per=4, outline=4,
                   shadow=0, base="#3DFF8A", hl="#3DFF8A"),
    # --- linea con fondo
    "etiquetas": _s("Etiquetas", "Poppins ExtraBold", 0.058, "color", upper=False, per=4,
                    back="#FFFFFF", base="#111111", hl="#FF5A1F", noscale=True),
    "cine": _s("Cine discreto", "Poppins SemiBold", 0.046, "plain", upper=False, per=7,
               back="#000000"),
    "noticias": _s("Noticias", "Russo One", 0.054, "color", per=5, back="#0A3D91",
                   hl="#FFD400", noscale=True),
    "urgente": _s("Urgente", "Anton", 0.066, "color", per=4, back="#C4001A", hl="#FFE500",
                  noscale=True),
    "quisqueya": _s("Quisqueya", "Archivo Black", 0.062, "color", per=3, back="#002D62",
                    hl="#FF4B5C", noscale=True),
    "pizarra": _s("Pizarra", "Permanent Marker", 0.062, "color", upper=False, per=4,
                  back="#1D3B2F", hl="#FFF2A8", noscale=True),
    # --- brillo y contorno
    "brillo": _s("Brillo suave", "Poppins ExtraBold", 0.068, "color", upper=False, outline=6,
                 shadow=0, ocolor="#FF4FA0", blur=7, hl="#FFFFFF"),
    "aura": _s("Aura azul", "Righteous", 0.074, "color", upper=False, outline=6, shadow=0,
               ocolor="#2F7BFF", blur=8, hl="#9BE8FF"),
    "contorno": _s("Solo contorno", "Archivo Black", 0.078, "hollow", outline=4, shadow=0,
                   ocolor="#FFFFFF", hl="#FFFFFF"),
    "sombra_dura": _s("Sombra dura", "Luckiest Guy", 0.082, "color", outline=5, shadow=9,
                      hl="#FFE500", scolor="#E4006D"),
    "retro": _s("Retro", "Righteous", 0.076, "color", upper=False, outline=4, shadow=7,
                base="#FFF1D0", hl="#FF8A3D", scolor="#0E7C7B"),
    # --- con caracter
    "comic": _s("Cómic", "Bangers", 0.095, "color", outline=8, shadow=5, angle=-2,
                hl="#FFE500"),
    "titular": _s("Titular", "Bebas Neue", 0.098, "color", per=4, outline=3, shadow=3,
                  hl="#FF5A1F"),
    "deportes": _s("Deportes", "Poppins Black", 0.074, "color", italic=True, outline=6,
                   shadow=4, angle=3, hl="#C8FF3D"),
    "militar": _s("Militar", "Black Ops One", 0.072, "color", outline=5, hl="#B6D94C"),
    "grafiti": _s("Grafiti", "Permanent Marker", 0.082, "color", outline=6, shadow=3,
                  hl="#00E5FF"),
    "caramelo": _s("Caramelo", "Titan One", 0.076, "color", upper=False, outline=8, shadow=0,
                   ocolor="#FFFFFF", base="#FF4F9A", hl="#7A3DFF"),
    "pesado": _s("Peso pesado", "Bowlby One", 0.070, "color", outline=7, shadow=4,
                 hl="#FF3B3B"),
    "elegante": _s("Elegante", "Abril Fatface", 0.070, "soft", upper=False, per=4, outline=2,
                   shadow=3, hl="#FFD75E"),
}

FONT_FILES = {
    "Archivo Black": "ArchivoBlack-Regular.ttf", "Anton": "Anton-Regular.ttf",
    "Poppins SemiBold": "Poppins-SemiBold.ttf", "Poppins ExtraBold": "Poppins-ExtraBold.ttf",
    "Poppins Black": "Poppins-BlackItalic.ttf", "Bebas Neue": "BebasNeue-Regular.ttf",
    "Bangers": "Bangers-Regular.ttf", "Pacifico": "Pacifico-Regular.ttf",
    "Permanent Marker": "PermanentMarker-Regular.ttf", "Titan One": "TitanOne-Regular.ttf",
    "Luckiest Guy": "LuckiestGuy-Regular.ttf", "Lobster": "Lobster-Regular.ttf",
    "Abril Fatface": "AbrilFatface-Regular.ttf", "DM Serif Display": "DMSerifDisplay-Italic.ttf",
    "Alfa Slab One": "AlfaSlabOne-Regular.ttf", "Righteous": "Righteous-Regular.ttf",
    "Russo One": "RussoOne-Regular.ttf", "Black Ops One": "BlackOpsOne-Regular.ttf",
    "Press Start 2P": "PressStart2P-Regular.ttf", "Special Elite": "SpecialElite-Regular.ttf",
    "Bowlby One": "BowlbyOne-Regular.ttf",
}
DEFAULT_HL = engine.DEFAULTS["color"].lower()


# ============================================================== estilos propios
def my_styles():
    ms = engine.load_brand().get("my_styles") or {}
    return {k: v for k, v in ms.items() if v.get("base_style") in STYLES}


def all_names():
    out = {k: "★ " + v["name"] for k, v in my_styles().items()}
    out.update({k: v["name"] for k, v in STYLES.items()})
    return out


def save_mine(name, s):
    """Guarda el estilo actual (con letra, tamano, colores) con un nombre."""
    base = s.get("style")
    mine = my_styles()
    if base in mine:
        base = mine[base]["base_style"]
    if base not in STYLES:
        base = "clasico"
    sid = "mio_" + (re.sub(r"[^a-z0-9]+", "_", engine.norm(name)).strip("_")[:30] or "estilo")
    b = engine.load_brand()
    b.setdefault("my_styles", {})[sid] = {
        "name": name.strip()[:40], "base_style": base,
        **{k: s[k] for k in ("color", "kw_color", "upper", "cap_font", "cap_size", "cap_y")
           if k in s}}
    engine.save_brand(b)
    return sid


def delete_mine(sid):
    b = engine.load_brand()
    (b.get("my_styles") or {}).pop(sid, None)
    if b.get("style") == sid:
        b["style"] = "clasico"
    engine.save_brand(b)


def resolve(s):
    """(estilo final, ajustes) aplicando estilo propio y cambios de letra/tamano."""
    s = dict(s)
    mine = my_styles().get(s.get("style"))
    if mine:
        for k, v in mine.items():
            if k in ("cap_font", "cap_size", "cap_y"):
                if not s.get(k) or (k == "cap_size" and float(s[k]) == 1):
                    s[k] = v
            elif k not in ("name", "base_style"):
                s[k] = v
        s["style"] = mine["base_style"]
    st = dict(STYLES.get(s.get("style"), STYLES["clasico"]))
    if s.get("cap_font") in FONT_FILES:
        st["font"] = s["cap_font"]
        st.pop("italic", None)
    st["size"] *= max(0.4, min(2.0, float(s.get("cap_size") or 1)))
    if st["font"] == "Poppins Black":
        st["italic"] = True
    return st, s


# ============================================================== medidas
_PIL = {}


def _em_ratio(path):
    """em / altura de linea, con las mismas medidas (OS/2 win) que usa libass."""
    import struct
    with open(path, "rb") as f:
        d = f.read()
    tabs = {}
    for i in range(struct.unpack(">H", d[4:6])[0]):
        tag, _, off, _ = struct.unpack(">4sIII", d[12 + 16 * i:28 + 16 * i])
        tabs[tag] = off
    em = struct.unpack(">H", d[tabs[b"head"] + 18:tabs[b"head"] + 20])[0]
    up, down = struct.unpack(">HH", d[tabs[b"OS/2"] + 74:tabs[b"OS/2"] + 78])
    return em / max(1, up + down)


def _pil(font, size):
    """Fuente PIL con el mismo tamano visual que usa libass (altura de linea, no em)."""
    from PIL import ImageFont
    key = (font, int(size))
    if key not in _PIL:
        path = os.path.join(engine.FONTS_DIR, FONT_FILES.get(font, "ArchivoBlack-Regular.ttf"))
        _PIL[key] = ImageFont.truetype(path, max(6, int(size * _em_ratio(path))))
    return _PIL[key]


def _width(text, font, size):
    return _pil(font, size).getlength(text)


def _rect(w, h, jag=0, rng=None):
    """Figura ASS (rectangulo, con borde irregular si jag>0)."""
    w, h = int(w), int(h)
    if not jag:
        return f"m 0 0 l {w} 0 {w} {h} 0 {h}"
    pts = []
    n = max(4, w // 26)
    for i in range(n + 1):
        pts.append((w * i / n, rng.uniform(0, jag)))
    for i in range(n + 1):
        pts.append((w - w * i / n, h - rng.uniform(0, jag)))
    return "m " + f"{pts[0][0]:.0f} {pts[0][1]:.0f} l " + " ".join(
        f"{x:.0f} {y:.0f}" for x, y in pts[1:])


def _mix(c1, c2, f):
    a, b = engine.hex_rgb(c1), engine.hex_rgb(c2)
    return "#%02X%02X%02X" % tuple(int(round(x + (y - x) * f)) for x, y in zip(a, b))


# ============================================================== escritura del .ass
def write_ass(path, words, s, keywords, OW, OH, base=None):
    st, s = resolve(s)
    user_hl = str(s.get("color") or DEFAULT_HL)
    hl_hex = st["hl"] if st.get("hl") and user_hl.lower() == DEFAULT_HL else user_hl
    hl, kw = ass_color(hl_hex), ass_color(s.get("kw_color", "#3DFF8A"))
    upper = bool(s.get("upper", st["upper"])) and st["upper"]
    size = int((base or (OW if OH >= OW else OH * 0.9)) * st["size"])
    cap_y = float(s.get("cap_y") or 0)
    mv = int(OH * (1 - cap_y) - size * 0.6) if cap_y else engine.caption_y(OW, OH)
    mv = max(10, min(OH - size * 2, mv))
    base_c = ass_color(st.get("base", "#FFFFFF"))
    ocol = ass_color(st.get("ocolor", "#000000"))
    scol = ass_color(st["scolor"]) if st.get("scolor") else "&H96000000"
    if st["mode"] == "neon":
        ocol = hl
    border, outline, shadow = 1, st["outline"], st["shadow"]
    if st.get("back"):
        border, outline, shadow = 3, max(8, int(size * 0.18)), 0
        ocol = ass_color(st["back"])
    # el grosor esta pensado para 1080 px de ancho
    k_out = (base or min(OW, OH)) / 1080
    if border == 1:
        outline, shadow = round(outline * k_out, 1), round(shadow * k_out, 1)
    ital = -1 if st.get("italic") else 0
    fmt = ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
           "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
           "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding")
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {OW}", f"PlayResY: {OH}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]", fmt,
        f"Style: Cap,{st['font']},{size},{base_c},{base_c},{ocol},{scol},0,{ital},0,0,"
        f"100,100,1,{st.get('angle', 0) if st['mode'] not in ('marca', 'papel') else 0},"
        f"{border},{outline},{shadow},2,60,60,{mv},1",
        f"Style: Fig,{st['font']},{size},{base_c},{base_c},&H00000000,&H78000000,0,0,0,0,"
        "100,100,0,0,1,0,0,5,0,0,0,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    kwset = set(keywords or [])

    def clean(t):
        t = t.replace("{", "(").replace("}", ")").replace("\\", "")
        return t.upper() if upper else t

    def ev(layer, a, b, text, style="Cap"):
        if b > a:
            lines.append(f"Dialogue: {layer},{ass_time(a)},{ass_time(b)},{style},,0,0,0,,{text}")

    chunks = chunk_words(words, st["per"])
    for ci, ch in enumerate(chunks):
        nxt = chunks[ci + 1][0]["s"] if ci + 1 < len(chunks) else ch[-1]["e"] + 0.4
        end = nxt if nxt - ch[-1]["e"] < 1.0 else ch[-1]["e"] + 0.3
        if st["mode"] in ("papel", "marca", "cinetico", "grad"):
            _placed(ev, ch, end, st, s, clean, kwset, hl_hex, kw, size, mv, OW, OH, ci)
        else:
            _inline(ev, ch, end, st, clean, kwset, hl, kw, base_c, size, mv, OW, OH)
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write("\n".join(lines) + "\n")


def _inline(ev, ch, end, st, clean, kwset, hl, kw, base_c, size, mv, OW, OH):
    mode = st["mode"]
    scale = st.get("hlscale", 100 if st.get("noscale") or st.get("back") else 112)
    for k, w in enumerate(ch):
        t0 = ch[0]["s"] if k == 0 else w["s"]
        t1 = ch[k + 1]["s"] if k + 1 < len(ch) else end
        if t1 <= t0:
            continue
        parts = []
        for j, x in enumerate(ch):
            t = clean(x["w"])
            is_kw = bare(x["w"]) in kwset
            if j == k:
                fn = ""
                if st.get("hlfont"):
                    fn = f"\\fn{st['hlfont']}" + ("\\i1" if st.get("hlitalic") else "")
                    if st.get("keepcase"):
                        t = x["w"].replace("{", "").replace("}", "").replace("\\", "").lower()
                if mode == "box":
                    parts.append(f"{{\\3c{hl}&\\bord16\\c&H00000000&}}{t}{{\\r}}")
                elif mode in ("soft", "plain", "kara", "reveal"):
                    c = base_c if mode == "plain" else hl
                    parts.append(f"{{\\c{c}&}}{t}{{\\r}}")
                elif mode == "ghost":
                    parts.append(f"{{\\c{hl}&}}{t}{{\\r}}")
                elif mode == "under":
                    parts.append(f"{{\\c{hl}&\\u1}}{t}{{\\r}}")
                elif mode == "hollow":
                    parts.append(f"{{\\c{hl}&\\1a&H00&}}{t}{{\\r}}")
                elif mode == "neon":
                    parts.append(f"{{{fn}\\c&HFFFFFF&\\bord{size * 0.075:.1f}\\blur{size * 0.06:.1f}"
                                 f"\\fscx{scale}\\fscy{scale}}}{t}{{\\r}}")
                elif mode == "pop":
                    c = kw if is_kw else hl
                    an = st.get("anim", "pop")
                    fx = {"pop": "\\fscx75\\fscy75\\t(0,110,\\fscx105\\fscy105)"
                                 "\\t(110,180,\\fscx100\\fscy100)",
                          "zoom": "\\fscx170\\fscy170\\alpha&H80&\\t(0,140,\\fscx100\\fscy100"
                                  "\\alpha&H00&)",
                          "bounce": "\\fscx60\\fscy130\\t(0,90,\\fscx115\\fscy85)"
                                    "\\t(90,170,\\fscx95\\fscy106)\\t(170,240,\\fscx100\\fscy100)",
                          "shake": "\\frz-6\\t(0,45,\\frz5)\\t(45,90,\\frz-4)\\t(90,135,\\frz3)"
                                   "\\t(135,180,\\frz0)",
                          "slide": ""}[an]
                    parts.append(f"{{\\c{c}&{fx}}}{t}{{\\r}}")
                else:
                    parts.append(f"{{{fn}\\c{hl}&\\fscx{scale}\\fscy{scale}}}{t}{{\\r}}")
            elif mode == "kara" and j < k:
                parts.append(f"{{\\c{hl}&}}{t}{{\\r}}")
            elif mode == "reveal" and j > k:
                parts.append(f"{{\\alpha&HFF&}}{t}{{\\r}}")
            elif mode == "ghost":
                parts.append(f"{{\\alpha&H90&}}{t}{{\\r}}")
            elif mode == "neon":
                parts.append(f"{{\\1a&H50&\\3a&H60&}}{t}{{\\r}}")
            elif mode == "hollow":
                parts.append(f"{{\\1a&HFF&}}{t}{{\\r}}")
            elif is_kw and mode in ("color", "box") and not st.get("back"):
                parts.append(f"{{\\c{kw}&}}{t}{{\\r}}")
            else:
                parts.append(t)
        blur = st.get("blur", 4 if mode == "neon" else 0)
        pre = f"\\blur{blur}" if blur else ""
        if blur:   # {\r} borra el desenfoque: repetirlo
            parts = [p.replace("{\\r}", f"{{\\r\\blur{blur}}}") for p in parts]
        if k == 0 and mode in ("color", "box", "hollow", "under") and not st.get("back"):
            pre += "\\fscx85\\fscy85\\t(0,90,\\fscx100\\fscy100)"
        if st.get("anim") == "slide":
            y = OH - mv
            pre += f"\\move({OW // 2 + OW // 5},{y},{OW // 2},{y},0,130)\\fad(80,0)"
        ev(0, t0, t1, (f"{{{pre}}}" if pre else "") + " ".join(parts))


def _placed(ev, ch, end, st, s, clean, kwset, hl_hex, kw, size, mv, OW, OH, ci):
    """Coloca cada palabra por separado (centros x, y)."""
    mode = st["mode"]
    rng = random.Random(f"{ci}{ch[0]['w']}")
    max_w = OW * 0.86
    hl = ass_color(hl_hex)
    items = [{"t": clean(w["w"]), "w": w, "kw": bare(w["w"]) in kwset, "fs": size} for w in ch]
    big = None
    if mode == "cinetico":
        big = max(range(len(items)), key=lambda i: (items[i]["kw"] * 5 + len(items[i]["t"])))
        for i, it in enumerate(items):
            it["fs"] = size * (1.55 if i == big else 0.82)
    pad = size * (0.30 if mode == "papel" else 0.16 if mode == "marca" else 0)
    gap = size * (0.14 if mode == "papel" else 0.20)
    for it in items:
        it["font"] = st["font"]
        if mode == "papel" and rng.random() < 0.45:
            it["font"] = rng.choice(["Alfa Slab One", "Bebas Neue", "Anton"])
        it["tw"] = _width(it["t"], it["font"], it["fs"])
        if it["tw"] + 2 * pad > max_w:
            it["fs"] *= (max_w - 2 * pad) / it["tw"]
            it["tw"] = max_w - 2 * pad
        it["bw"] = it["tw"] + 2 * pad
    # lineas
    rows, cur, cw = [], [], 0
    for i, it in enumerate(items):
        solo = mode == "cinetico" and (i == big or i - 1 == big)
        if cur and (cw + gap + it["bw"] > max_w or solo):
            rows.append(cur)
            cur, cw = [], 0
        cw += (gap if cur else 0) + it["bw"]
        cur.append(it)
    rows.append(cur)
    lead = 1.18 if mode == "papel" else 0.86 if mode == "cinetico" else 1.05
    hs = [max(it["fs"] for it in r) * lead for r in rows]
    y = OH - mv - sum(hs)
    y = max(size * 0.5, y)
    for r, h in zip(rows, hs):
        x = (OW - sum(it["bw"] for it in r) - gap * (len(r) - 1)) / 2
        for it in r:
            it["x"], it["y"] = x + it["bw"] / 2, y + h / 2
            x += it["bw"] + gap
        y += h
    t_start = ch[0]["s"]
    for i, it in enumerate(items):
        w0 = it["w"]["s"] if i else t_start
        w1 = ch[i + 1]["s"] if i + 1 < len(ch) else end
        pos = f"\\an5\\pos({it['x']:.0f},{it['y']:.0f})\\fs{it['fs']:.0f}\\fn{it['font']}"
        if mode == "papel":
            ang = rng.uniform(-5, 5)
            hot = it["kw"] or (len(items) > 1 and i == 0 and ci % 2 == 0)
            col = ass_color(hl_hex if hot else st["paper"])
            jag = size * 0.07
            shape = _rect(it["bw"], it["fs"] * 1.02, jag, rng)
            inn = "\\fscx70\\fscy70\\t(0,100,\\fscx100\\fscy100)"
            p0 = f"\\an5\\pos({it['x'] + 5:.0f},{it['y'] + 7:.0f})\\frz{ang:.1f}"
            ev(0, w0, end, f"{{{p0}{inn}\\c&H000000&\\1a&H90&\\blur3\\p1}}{shape}", "Fig")
            p1 = f"\\an5\\pos({it['x']:.0f},{it['y']:.0f})\\frz{ang:.1f}"
            ev(1, w0, end, f"{{{p1}{inn}\\c{col}&\\p1}}{shape}", "Fig")
            ev(2, w0, end, f"{{{pos}\\frz{ang:.1f}{inn}\\c{ass_color(st['ink'])}&}}{it['t']}")
        elif mode == "marca":
            ang = st.get("angle", 0)
            c = f"\\c{kw}&" if it["kw"] else ""
            ev(1, t_start, w0, f"{{{pos}{c}}}{it['t']}")
            ev(1, w1, end, f"{{{pos}{c}}}{it['t']}")
            shape = _rect(it["bw"], it["fs"] * 0.92, size * 0.05, rng)
            p1 = f"\\an5\\pos({it['x']:.0f},{it['y']:.0f})\\frz{ang}"
            ev(0, w0, w1, f"{{{p1}\\fscx10\\t(0,90,\\fscx100)\\c{hl}&\\p1}}{shape}", "Fig")
            ev(2, w0, w1, f"{{{pos}\\bord0\\shad0\\frz{ang}\\c{ass_color(st['ink'])}&}}{it['t']}")
        elif mode == "cinetico":
            c = hl if i == big else ass_color(st.get("base", "#FFFFFF"))
            inn = ("\\fscx40\\fscy40\\t(0,120,\\fscx106\\fscy106)\\t(120,190,\\fscx100\\fscy100)"
                   if i == big else "\\alpha&HFF&\\t(0,90,\\alpha&H00&)")
            ev(1, w0, end, f"{{{pos}{inn}\\c{c}&}}{it['t']}")
        else:   # degradado: franjas de color recortadas
            on = st.get("allgrad")
            if not on:
                ev(0, t_start, w0, f"{{{pos}}}{it['t']}")
                ev(0, w1, end, f"{{{pos}}}{it['t']}")
            a, b = (t_start, end) if on else (w0, w1)
            c1, c2 = st["grad"]
            if not on and hl_hex.lower() != DEFAULT_HL:
                c2 = hl_hex
            ev(1, a, b, f"{{{pos}\\c{ass_color(c1)}&}}{it['t']}")
            n, top, hh = 9, it["y"] - it["fs"] * 0.36, it["fs"] * 0.72
            for q in range(1, n):
                y0 = top + hh * q / n
                y1 = OH if q == n - 1 else top + hh * (q + 1) / n
                ev(2, a, b, f"{{{pos}\\bord0\\shad0\\clip(0,{y0:.0f},{OW},{y1:.0f})"
                            f"\\c{ass_color(_mix(c1, c2, q / (n - 1)))}&}}{it['t']}")
            if on:   # la palabra activa, un poco mas grande por encima
                ev(3, w0, w1, f"{{{pos}\\bord0\\shad0\\c&HFFFFFF&\\1a&H60&}}{it['t']}")


# ============================================================== muestras para la app
SAMPLE = [{"w": "Tu", "s": 0.0, "e": 0.35}, {"w": "clip", "s": 0.4, "e": 0.9},
          {"w": "viral", "s": 0.95, "e": 1.9}]


def preview(sid, anim=False):
    """Imagen (o video corto) de muestra de un estilo. Se guarda para no repetirla."""
    import hashlib
    import json
    import shutil
    import tempfile
    mine = my_styles().get(sid)
    key = hashlib.md5(json.dumps([sid, mine, STYLES.get(sid), 6], sort_keys=True,
                                 default=str).encode()).hexdigest()[:16]
    folder = os.path.join(engine.DATA_DIR, "_muestras")
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, key + (".mp4" if anim else ".jpg"))
    if os.path.exists(out):
        return out
    W, H = 1080, 460
    tmp = tempfile.mkdtemp(dir=folder)
    try:
        shutil.copytree(engine.FONTS_DIR, os.path.join(tmp, "fonts"))
        s = {"style": sid, "color": engine.DEFAULTS["color"], "upper": True, "cap_y": 0,
             "kw_color": engine.DEFAULTS["kw_color"]}
        s["cap_y"] = 0.5
        write_ass(os.path.join(tmp, "m.ass"), SAMPLE, s, [], W, H, base=1080 * 1.7)
        src = ["-f", "lavfi", "-i", f"color=c=0x1a2140:s={W}x{H}:r=25:d=2.3"]
        vf = "ass=m.ass:fontsdir=fonts,scale=360:-2"
        tail = (["-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "26", "-movflags",
                 "+faststart", "o.mp4"] if anim else
                ["-ss", "1.35", "-frames:v", "1", "-q:v", "3", "o.jpg"])
        engine.run([engine.FFMPEG, "-y", *src, "-vf", vf, *tail], cwd=tmp)
        os.replace(os.path.join(tmp, "o" + os.path.splitext(out)[1]), out)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out
