"""Master Clip - memes en video (todo gratis y local).

  - Plantillas: caja blanca arriba (estilo Twitter), clasico (texto arriba y abajo),
    etiqueta (cartel blanco arriba)
  - Textos automaticos en espanol dominicano (reglas, o IA local con Ollama)
  - Efectos: zoom dramatico, temblor, congelar, momento triste, flash
  - Sonidos de meme generados por el propio programa (sin derechos de autor)
    + los que el usuario ponga en su carpeta "sonidos"
"""
import json
import os
import re
import urllib.request
import wave

import numpy as np
import cv2

import engine
from engine import DATA_DIR, EMOJI_DIR, bare, norm

SOUNDS_DIR = os.path.join(DATA_DIR, "sonidos")
GEN_DIR = os.path.join(SOUNDS_DIR, "_incluidos")
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac")

LAYOUTS = {"ninguno": "Sin meme", "caja": "Caja blanca arriba", "clasico": "Clásico (arriba y abajo)",
           "etiqueta": "Cartel arriba"}

FX = {   # tipo: (nombre, duracion, sonido por defecto)
    "zoom": ("🔍 Zoom dramático", 1.0, "boom"),
    "temblor": ("📳 Temblor", 0.7, "boom"),
    "congelar": ("⏸️ Congelar", 1.0, "scratch"),
    "triste": ("😢 Momento triste", 2.6, "triste"),
    "flash": ("⚡ Flash", 0.35, "ding"),
}
SFX_NAMES = {"boom": "💥 Boom", "whoosh": "💨 Whoosh", "ding": "🔔 Ding", "scratch": "💿 Disco rayado",
             "triste": "🎺 Trompeta triste", "ninguno": "🔇 Sin sonido"}
# emocion detectada -> efecto automatico
EMO_FX = {"sorpresa": "zoom", "risa": "congelar", "duda": "zoom", "negacion": "temblor",
          "enojo": "temblor", "celebra": "flash", "triste": "triste"}

# frases dominicanas por emocion (para los textos automaticos)
DOMI = {
    "sorpresa": ["¡Diablo loco! 😱", "¿Diache, y eso? 😳", "Esto ta' heavy 🔥", "Klk con esto 👀"],
    "risa": ["Me morí 😂💀", "Diablo, qué vacilón 🤣", "Esto e' pa' reírse 😂", "No puede ser 😂"],
    "duda": ["¿Y eso, manito? 🤨", "¿Tú ta' claro? 🤔", "Algo no cuadra aquí 🧐", "Explíquenme eso 🤨"],
    "negacion": ["Eso no e' así 🙅", "Qué va, manito 🙅", "Olvídate de eso 😒", "Ni loco 🙅"],
    "enojo": ["Se calentó la cosa 🔥", "Qué abuso 😤", "Diache, se prendió 🔥", "Eso e' un descaro 😠"],
    "celebra": ["¡Ta' to'! 🙌", "Eso e' así 💯", "Tremendo jevi 🔥", "¡Dale pa' encima! 🙌"],
    "triste": ["Qué vaina tan triste 😢", "Esto me dolió 😭", "Ay no, manito 😢", "Duro esto 💔"],
}


# ============================================================== texto con emojis
_EMOJI_RE = re.compile("(?:[\U0001F000-\U0001FAFF☀-➿⬀-⯿]"
                       "[️‍\U0001F3FB-\U0001F3FF]*)+")


def _tokens(line):
    """Palabras y emojis de una linea: [('t', 'hola'), ('e', '1f602'), ...]."""
    out = []
    for word in line.split():
        pos = 0
        for m in _EMOJI_RE.finditer(word):
            if m.start() > pos:
                out.append(("t", word[pos:m.start()]))
            code = engine.emoji_code(m.group(0))
            if code and os.path.exists(os.path.join(EMOJI_DIR, code + ".png")):
                out.append(("e", code))
            pos = m.end()
        if pos < len(word):
            out.append(("t", word[pos:]))
        if out:
            out.append(("s", " "))
    while out and out[-1][0] == "s":
        out.pop()
    return out


def text_block(text, font_file, size, max_w, fill=(255, 255, 255), stroke=0,
               stroke_fill=(0, 0, 0), upper=False, line_h=1.16, max_lines=6, align="center"):
    """Dibuja texto (con emojis a color) y devuelve RGBA numpy recortado."""
    from PIL import Image, ImageDraw
    if upper:
        text = text.upper()
    font = engine._font(font_file, size)
    esz = int(size * 1.02)
    space = font.getlength(" ")

    def tw(tok):
        return esz if tok[0] == "e" else (space if tok[0] == "s" else font.getlength(tok[1]))

    lines = []
    for raw in text.split("\n"):
        toks = _tokens(raw)
        cur, w = [], 0.0
        for tok in toks:
            if tok[0] == "s":
                if cur:
                    cur.append(tok)
                    w += space
                continue
            ww = tw(tok)
            if cur and w + ww > max_w:
                while cur and cur[-1][0] == "s":
                    w -= space
                    cur.pop()
                lines.append((cur, w))
                cur, w = [], 0.0
            cur.append(tok)
            w += ww
        while cur and cur[-1][0] == "s":
            w -= space
            cur.pop()
        lines.append((cur, w))
    lines = lines[:max_lines]
    lh = int(size * line_h)
    W = int(max([w for _, w in lines] + [1])) + 2 * stroke + 4
    H = lh * len(lines) + 2 * stroke + int(size * 0.25)
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, (toks, w) in enumerate(lines):
        x = stroke + 2 + ((W - 2 * stroke - 4 - w) / 2 if align == "center" else 0)
        y = stroke + i * lh
        for tok in toks:
            if tok[0] == "t":
                d.text((x, y), tok[1], font=font, fill=fill + (255,), stroke_width=stroke,
                       stroke_fill=stroke_fill + (255,))
            elif tok[0] == "e":
                em = Image.fromarray(engine.emoji_img(tok[1], esz))
                img.alpha_composite(em, (int(x), int(y + size * 0.08)))
            x += tw(tok)
    return np.array(img)


# ============================================================== plantillas
class Layout:
    """Prepara el meme de un clip: capas fijas (clasico/etiqueta) o caja blanca."""

    def __init__(self, kind, top, bottom, OW, OH):
        self.kind, self.top, self.bottom, self.OW, self.OH = kind, top.strip(), bottom.strip(), OW, OH
        self.layers, self.bar = [], None
        vertical = OH > OW * 1.2
        if kind == "caja" and self.top:
            size = int(OW * (0.058 if vertical else 0.042))
            txt = text_block(self.top, "Poppins-ExtraBold.ttf", size, int(OW * 0.88),
                             fill=(16, 16, 16), max_lines=5)
            pad = int(size * 0.75)
            bh = min(int(OH * (0.34 if vertical else 0.30)), txt.shape[0] + 2 * pad)
            bh = max(bh, int(OH * (0.13 if vertical else 0.16)))
            bar = np.full((bh, OW, 3), 255, np.uint8)
            th, tw_ = txt.shape[:2]
            if th > bh - 8:   # demasiado texto: escalar
                sc = (bh - 8) / th
                txt = cv2.resize(txt, (int(tw_ * sc), int(th * sc)), interpolation=cv2.INTER_AREA)
                th, tw_ = txt.shape[:2]
            engine.blend(bar, txt, (OW - tw_) // 2, (bh - th) // 2)
            self.bar = bar
        elif kind == "clasico":
            size = int(OW * (0.085 if vertical else 0.06))
            stroke = max(3, size // 11)
            if self.top:
                im = text_block(self.top, "Anton-Regular.ttf", size, int(OW * 0.92), stroke=stroke,
                                upper=True, max_lines=3)
                self.layers.append((im, (OW - im.shape[1]) // 2, int(OH * 0.035)))
            if self.bottom:
                im = text_block(self.bottom, "Anton-Regular.ttf", size, int(OW * 0.92),
                                stroke=stroke, upper=True, max_lines=3)
                self.layers.append((im, (OW - im.shape[1]) // 2,
                                    OH - im.shape[0] - int(OH * 0.03)))
        elif kind == "etiqueta" and self.top:
            size = int(OW * (0.056 if vertical else 0.04))
            txt = text_block(self.top, "Poppins-ExtraBold.ttf", size, int(OW * 0.80),
                             fill=(16, 16, 16), max_lines=4)
            pad_x, pad_y = int(size * 0.6), int(size * 0.4)
            from PIL import Image, ImageDraw
            box = Image.new("RGBA", (txt.shape[1] + 2 * pad_x, txt.shape[0] + 2 * pad_y), (0, 0, 0, 0))
            ImageDraw.Draw(box).rounded_rectangle([0, 0, box.width - 1, box.height - 1],
                                                  radius=int(size * 0.5), fill=(255, 255, 255, 245))
            box.alpha_composite(Image.fromarray(txt), (pad_x, pad_y))
            im = np.array(box)
            self.layers.append((im, (OW - im.shape[1]) // 2, int(OH * (0.11 if vertical else 0.06))))

    @property
    def active(self):
        return self.bar is not None or bool(self.layers)

    def wrap(self, img):
        """Caja blanca: barra con el texto arriba y el video debajo."""
        if self.bar is None:
            return img
        bh = self.bar.shape[0]
        y0 = int(bh * 0.30)   # se pierde mas abajo que arriba: las caras suelen estar arriba
        return np.vstack([self.bar, img[y0:y0 + self.OH - bh]])

    def info(self):
        return {"layout": self.kind, "top": self.top, "bottom": self.bottom}


# ============================================================== textos automaticos
def clip_emotion(words):
    import reacciones
    counts = {}
    for i in range(len(words)):
        e = reacciones.detect_emotion(words, i)
        if e:
            counts[e] = counts.get(e, 0) + 1
    return max(counts, key=counts.get) if counts else "sorpresa"


def _sentences(words):
    out, cur = [], []
    for k, w in enumerate(words):
        cur.append(w["w"])
        gap = words[k + 1]["s"] - w["e"] if k + 1 < len(words) else 9
        if w["w"].rstrip().endswith((".", "?", "!", "…")) or gap > 0.6:
            out.append(" ".join(cur).strip())
            cur = []
    if cur:
        out.append(" ".join(cur).strip())
    return [s for s in out if s]


def best_quote(words, max_words=11):
    """Frase corta y fuerte del clip para citarla en el meme."""
    import reacciones
    sents = _sentences(words)
    if not sents:
        return ""
    trig = set()
    for i in range(len(words)):
        if reacciones.detect_emotion(words, i):
            trig.add(norm(bare(words[i]["w"])))

    def score(s):
        ws = s.split()
        n = len(ws)
        sc = -abs(n - 8)
        sc += 6 * sum(1 for w in ws if norm(bare(w)) in trig)
        sc += 2 if s.endswith(("?", "!")) else 0
        return sc

    q = max(sents, key=score).split()
    if len(q) > max_words:
        q = q[:max_words]
        q[-1] = q[-1].rstrip(",;:") + "…"
    q = " ".join(q).strip(" ,;:")
    return q[:1].upper() + q[1:] if q else q


def rule_suggestions(words, hook=""):
    emo = clip_emotion(words)
    q = best_quote(words)
    tags = DOMI.get(emo, DOMI["sorpresa"])
    out = []
    if q:
        out += [
            {"layout": "caja", "top": f"Cuando en el programa dicen: «{q}» {tags[0].split()[-1]}", "bottom": ""},
            {"layout": "caja", "top": f"POV: tú escuchando «{q}» 💀", "bottom": ""},
            {"layout": "caja", "top": f"Nadie:\nAbsolutamente nadie:\nEl panelista: «{q}»", "bottom": ""},
            {"layout": "clasico", "top": tags[0].rsplit(" ", 1)[0], "bottom": q},
        ]
    out += [{"layout": "etiqueta", "top": t, "bottom": ""} for t in tags[:3]]
    if hook:
        out.append({"layout": "etiqueta", "top": f"{hook} {tags[1].split()[-1]}", "bottom": ""})
    return out, emo


AI_MEME_PROMPT = """Eres un creador de memes dominicano muy gracioso. Escribes en espanol de Republica Dominicana
(usa expresiones como: klk, diache, diablo loco, ta' to', vaina, manito, tiguere, jevi, que lo que,
tu ta' claro, eso no e' asi, se calento). Nada ofensivo, nada de groserias fuertes.
Este es el texto de un clip de un programa de radio/TV:
\"\"\"{text}\"\"\"
Escribe 6 textos de meme distintos para ponerle a este video. Responde SOLO JSON:
{{"memes":[{{"formato":"caja","arriba":"texto"}},{{"formato":"clasico","arriba":"texto corto","abajo":"texto corto"}},{{"formato":"etiqueta","arriba":"texto"}}]}}
- "caja": texto encima del video estilo Twitter: "Cuando...", "POV: ...", "Nadie: / ...", maximo 110 caracteres.
- "clasico": arriba y abajo en mayusculas, cada uno maximo 35 caracteres.
- "etiqueta": frase corta, maximo 45 caracteres.
Puedes usar 1 o 2 emojis por texto."""


def ai_suggestions(words, model, timeout=90):
    text = " ".join(w["w"] for w in words)[:2500]
    body = json.dumps({"model": model, "prompt": AI_MEME_PROMPT.format(text=text), "stream": False,
                       "format": "json", "options": {"temperature": 0.9, "num_ctx": 4096}}).encode()
    req = urllib.request.Request(engine.OLLAMA + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        out = json.loads(json.loads(r.read())["response"])
    res = []
    for m in out.get("memes", []) if isinstance(out, dict) else []:
        if not isinstance(m, dict):
            continue
        lay = str(m.get("formato", "caja")).lower()
        lay = lay if lay in ("caja", "clasico", "etiqueta") else "caja"
        top = str(m.get("arriba") or "").strip().replace("\\n", "\n")
        bot = str(m.get("abajo") or "").strip()
        if top or bot:
            res.append({"layout": lay, "top": top[:140], "bottom": bot[:60] if lay == "clasico" else "",
                        "ai": True})
    return res


def suggest(words, hook="", use_ai=True):
    rules, emo = rule_suggestions(words, hook)
    ai, note = [], ""
    model = engine.ollama_model() if use_ai else None
    if model:
        try:
            ai = ai_suggestions(words, model)
        except Exception as e:  # noqa: BLE001
            note = "La IA no respondió, van textos automáticos. " + str(e)[:60]
    elif use_ai:
        note = "Activa la IA (botón IA arriba) para textos más graciosos y variados."
    return {"items": ai + rules, "emotion": emo, "note": note, "ai": bool(ai)}


# ============================================================== efectos
def plan_fx(clip, new_words, total_dur, s, busy=(), log=print):
    """[(tipo, t0, t1, sonido)] — elegidos a mano o automaticos."""
    pins = s.get("meme_fx_pins") or []
    out = []
    if pins:
        for p in pins:
            kind = p.get("type")
            if kind not in FX:
                continue
            t0 = max(0.0, min(float(p.get("t", 0)), total_dur - 0.3))
            d = FX[kind][1]
            out.append((kind, t0, min(total_dur, t0 + d), p.get("sfx") or FX[kind][2]))
        return sorted(out, key=lambda x: x[1])
    if not s.get("meme_fx"):
        return []
    import reacciones
    max_n = int(s.get("meme_fx_max") or 2)
    for i in range(len(new_words)):
        if len(out) >= max_n:
            break
        emo = reacciones.detect_emotion(new_words, i)
        if not emo:
            continue
        kind = EMO_FX.get(emo, "zoom")
        t0 = new_words[i]["s"]
        d = FX[kind][1]
        if t0 < 1.0 or t0 + d > total_dur - 0.3:
            continue
        if any(abs(t0 - o[1]) < 5 for o in out) or any(a - 0.3 < t0 < b + 0.3 for a, b in busy):
            continue
        out.append((kind, t0, t0 + d, FX[kind][2]))
    if out:
        log("  Efectos de meme: " + ", ".join(f"{FX[k][0]} en {a:.1f}s" for k, a, _, _ in out))
    return out


class FxState:
    def __init__(self, kind, t0, t1, sfx):
        self.kind, self.t0, self.t1, self.sfx = kind, t0, t1, sfx
        self.center, self.frozen = None, None
        self.rng = np.random.default_rng(int(t0 * 1000))


def _zoom_at(img, z, cx, cy):
    H, W = img.shape[:2]
    w, h = int(W / z), int(H / z)
    x0 = int(min(max(0, cx - w / 2), W - w))
    y0 = int(min(max(0, cy - h / 2), H - h))
    return cv2.resize(img[y0:y0 + h, x0:x0 + w], (W, H), interpolation=cv2.INTER_LINEAR)


def _face_center(img):
    H, W = img.shape[:2]
    sc = 360 / W
    try:
        faces = engine.detect_faces(cv2.resize(img, (360, int(H * sc))))
    except Exception:  # noqa: BLE001
        faces = []
    if len(faces) == 0:
        return W / 2, H * 0.42
    f = max(faces, key=lambda f: f[2] * f[3])
    return (f[0] + f[2] / 2) / sc, (f[1] + f[3] / 2) / sc


_VIGNETTE = {}


def apply_fx(img, states, t):
    for st in states:
        if not (st.t0 <= t < st.t1):
            continue
        k = t - st.t0
        if st.center is None:
            st.center = _face_center(img)
        cx, cy = st.center
        H, W = img.shape[:2]
        if st.kind == "zoom":
            z = 1.0 + 0.45 * min(1.0, k / 0.09)
            return _zoom_at(img, z, cx, cy)
        if st.kind == "temblor":
            amp = 0.035 * W * max(0.2, 1 - k / (st.t1 - st.t0))
            dx, dy = st.rng.uniform(-amp, amp, 2)
            return _zoom_at(img, 1.12, cx + dx, cy + dy)
        if st.kind == "congelar":
            if st.frozen is None:
                g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
                st.frozen = cv2.addWeighted(img, 0.55, g, 0.45, 0)
            return _zoom_at(st.frozen, 1.0 + 0.12 * min(1.0, k / 0.12), cx, cy)
        if st.kind == "triste":
            g = cv2.cvtColor(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
            key = (W, H)
            if key not in _VIGNETTE:
                yy, xx = np.mgrid[0:H, 0:W]
                r = np.sqrt(((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)
                _VIGNETTE[key] = np.clip(1.25 - 0.55 * r, 0.25, 1.0)[..., None].astype(np.float32)
            a = min(1.0, k / 0.25, (st.t1 - t) / 0.25)
            sad = (g.astype(np.float32) * _VIGNETTE[key]).astype(np.uint8)
            sad = _zoom_at(sad, 1.0 + 0.10 * k / (st.t1 - st.t0), cx, cy)
            return sad if a >= 1 else cv2.addWeighted(sad, a, img, 1 - a, 0)
        if st.kind == "flash":
            a = max(0.0, 1 - k / (st.t1 - st.t0))
            return cv2.addWeighted(img, 1 - a * 0.85, np.full_like(img, 255), a * 0.85, 0)
    return img


# ============================================================== sonidos
SR = 48000


def _save_wav(path, x):
    x = np.clip(x, -1, 1)
    st = np.stack([x, x], axis=1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32000).astype(np.int16).tobytes())


def _env(n, attack, decay_s):
    t = np.arange(n) / SR
    a = np.minimum(1, t / max(attack, 1e-4))
    return a * np.exp(-t / decay_s)


def _lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):   # filtro de un polo (sonidos cortos: rapido de sobra)
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def _gen_boom():
    n = int(SR * 1.6)
    t = np.arange(n) / SR
    f = 58 * np.exp(-t * 1.2) + 32
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sin(ph) + 0.5 * np.sin(2 * ph) + 0.25 * np.sin(3.01 * ph)
    x *= _env(n, 0.004, 0.55)
    click = np.random.default_rng(1).normal(0, 1, n) * _env(n, 0.0005, 0.012)
    x = np.tanh(2.6 * (x + 0.6 * click))
    return 0.9 * x / np.max(np.abs(x))


def _gen_whoosh():
    n = int(SR * 0.7)
    rng = np.random.default_rng(2)
    noise = rng.normal(0, 1, n)
    t = np.arange(n) / n
    env = np.sin(np.pi * t) ** 2
    cut = 400 + 3800 * np.sin(np.pi * t)
    out = np.zeros(n)
    acc = 0.0
    for i in range(n):
        a = np.exp(-2 * np.pi * cut[i] / SR)
        acc = (1 - a) * noise[i] + a * acc
        out[i] = acc
    out = out - _lowpass(out, 250)
    out *= env
    return 0.8 * out / np.max(np.abs(out))


def _gen_ding():
    n = int(SR * 1.4)
    t = np.arange(n) / SR
    x = (np.sin(2 * np.pi * 1568 * t) + 0.6 * np.sin(2 * np.pi * 2349 * t)
         + 0.3 * np.sin(2 * np.pi * 3136 * t)) * _env(n, 0.002, 0.35)
    return 0.7 * x / np.max(np.abs(x))


def _gen_scratch():
    n = int(SR * 0.45)
    t = np.arange(n) / SR
    rng = np.random.default_rng(3)
    f = 260 + 900 * np.abs(np.sin(2 * np.pi * 5.5 * t))
    ph = 2 * np.pi * np.cumsum(f) / SR
    saw = 2 * ((ph / (2 * np.pi)) % 1) - 1
    x = saw * 0.6 + rng.normal(0, 0.5, n) * np.abs(np.sin(2 * np.pi * 5.5 * t))
    x = _lowpass(x, 3500) * _env(n, 0.003, 0.25)
    return 0.8 * x / np.max(np.abs(x))


def _gen_triste():
    """Trompeta triste: cuatro notas que bajan, la ultima larga y temblorosa."""
    notes = [(392, 0.42), (370, 0.42), (349, 0.42), (330, 1.35)]
    parts = []
    for i, (f0, d) in enumerate(notes):
        n = int(SR * d)
        t = np.arange(n) / SR
        vib = 1 + (0.025 * np.sin(2 * np.pi * 5.5 * t) * np.minimum(1, t / 0.3) if i == 3 else 0)
        ph = 2 * np.pi * np.cumsum(f0 * vib) / SR
        saw = sum(np.sin(k * ph) / k for k in range(1, 9))
        wah = 0.55 + 0.45 * np.sin(np.pi * np.minimum(1, t / d))  # abre y cierra
        env = np.minimum(1, t / 0.03) * np.minimum(1, (d - t) / 0.06)
        parts.append(saw * wah * env)
    x = np.concatenate(parts)
    x = _lowpass(x, 2200)
    return 0.75 * x / np.max(np.abs(x))


_GENERATORS = {"boom": _gen_boom, "whoosh": _gen_whoosh, "ding": _gen_ding,
               "scratch": _gen_scratch, "triste": _gen_triste}


def sound_path(name):
    """Ruta del sonido: incluidos (se generan la primera vez) o de la carpeta del usuario."""
    if not name or name == "ninguno":
        return None
    if name in _GENERATORS:
        os.makedirs(GEN_DIR, exist_ok=True)
        p = os.path.join(GEN_DIR, name + ".wav")
        if not os.path.exists(p):
            _save_wav(p, _GENERATORS[name]())
        return p
    if name.startswith("mi:"):
        p = os.path.join(SOUNDS_DIR, os.path.basename(name[3:]))
        return p if os.path.exists(p) else None
    return None


def list_sounds():
    os.makedirs(SOUNDS_DIR, exist_ok=True)
    readme = os.path.join(SOUNDS_DIR, "LEEME.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write("Pon aquí tus propios sonidos de meme (.mp3, .wav, .m4a).\n"
                    "Aparecerán en Master Clip para usarlos en los efectos.\n")
    out = dict(SFX_NAMES)
    for f in sorted(os.listdir(SOUNDS_DIR)):
        if f.lower().endswith(AUDIO_EXT):
            out["mi:" + f] = "🎵 " + os.path.splitext(f)[0][:40]
    return out


def mix_sfx(cut, fx_plan, s, work, name):
    sounds = [(sound_path(sfx), a) for _, a, _, sfx in fx_plan]
    sounds = [(p, a) for p, a in sounds if p]
    if not sounds:
        return cut
    vol = float(s.get("meme_vol", 0.9))
    args = [engine.FFMPEG, "-y", "-i", cut]
    for p, _ in sounds:
        args += ["-i", p]
    parts, labels = [], []
    for k, (_, a) in enumerate(sounds, start=1):
        parts.append(f"[{k}:a]aresample=48000,atrim=0:4,volume={vol:.2f},"
                     f"adelay={int(a * 1000)}:all=1[s{k}]")
        labels.append(f"[s{k}]")
    parts.append(f"[0:a]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:"
                 f"normalize=0,alimiter=limit=0.95[a]")
    out = os.path.join(work, f"{name}_cutsfx.mp4")
    args += ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out]
    engine.run(args)
    return out
