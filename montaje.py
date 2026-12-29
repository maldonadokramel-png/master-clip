"""Master Clip - montaje del clip ya cortado:
  - gancho al inicio (lo mejor primero, con efecto y transicion)
  - memes que pausan el video y luego sigue
  - cierre (imagen o video final), musica de fondo
  - zooms en la linea de tiempo, camaras toma por toma, 2 pantallas
  - color (looks)

Dos relojes: "base" (el clip cortado) y "final" (con gancho, memes y cierre). Los tiempos
que elige el usuario en el editor (zooms, camaras, efectos, reacciones) son del final; si el
montaje cambia, se recalculan para que caigan en el mismo momento del video.
"""
import os

import cv2
import numpy as np

import engine
from engine import bare, norm

MUSIC_DIR = os.path.join(engine.DATA_DIR, "musica")
OUTRO_DIR = os.path.join(engine.DATA_DIR, "cierre")
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp")
VID_EXT = (".mp4", ".mov", ".m4v", ".webm", ".mkv", ".gif")
AUD_EXT = (".mp3", ".wav", ".m4a", ".aac", ".ogg", ".flac")

INTRO_FX = {"bn": "Blanco y negro", "color": "A todo color", "cine": "Franjas de cine",
            "zoom": "Acercamiento lento"}
INTRO_TRANS = {"flash": "Destello", "barrido": "Barrido", "glitch": "Interferencia",
               "negro": "Fundido a negro", "corte": "Corte seco"}
ZOOMS = {"lento": "Acercar lento", "golpe": "Golpe rápido", "alejar": "Alejar"}
LOOKS = {"ninguno": "Sin cambios", "vivo": "Vivo", "calido": "Cálido", "frio": "Frío",
         "cine": "Cine", "suave": "Suave", "bn": "Blanco y negro"}
CAMS = {"auto": "Sigue a quien habla", "dos": "2 pantallas", "fit": "Cuadro completo",
        "fixed": "Fijo"}
PIN_KEYS = ("react_pins", "meme_fx_pins", "zooms", "cams")


# ============================================================== relojes
def to_final(t, tl):
    if not tl:
        return t
    return tl.get("intro", 0) + t + sum(d for at, d in tl.get("inserts", []) if at <= t - 1e-3)


def to_base(t, tl):
    if not tl:
        return t
    t -= tl.get("intro", 0)
    if t <= 0:
        return 0.0
    for at, d in sorted(tl.get("inserts", [])):
        if t <= at:
            break
        t = max(at, t - d)
    return t


def move_pins(s, old, new):
    """Ajusta los tiempos elegidos a mano si cambio el montaje. Devuelve lo que cambio."""
    out = {}
    if (old or {}) == (new or {}):
        return out
    for k in PIN_KEYS:
        pins = s.get(k)
        if not pins:
            continue
        moved = []
        for p in pins:
            t = float(p.get("t", 0))
            q = dict(p)
            # el arranque del clip (toma 0) y lo que cae dentro del gancho no se mueven
            if t > (old or {}).get("intro", 0) or not (old or {}).get("intro"):
                if t > 0.01:
                    q["t"] = round(to_final(to_base(t, old), new), 2)
            moved.append(q)
        if moved != pins:
            out[k] = moved
            s[k] = moved
    return out


# ============================================================== gancho al inicio
def pick_intro(words, total, secs=3.0):
    """Tramo (a, b) mas fuerte del clip, que no sea el principio."""
    if not words or total < 10:
        return None
    best, best_sc = None, -1
    for i, w in enumerate(words):
        if w["s"] < total * 0.18:
            continue
        starts = i == 0 or words[i - 1]["w"][-1:] in ".!?…" or w["s"] - words[i - 1]["e"] > 0.35
        j = i
        while j + 1 < len(words) and words[j + 1]["e"] - w["s"] <= secs + 0.7:
            j += 1
        # cerrar en final de frase si lo hay
        cut = next((k for k in range(j, i, -1) if words[k]["w"][-1:] in ".!?…"
                    and words[k]["e"] - w["s"] >= max(1.2, secs * 0.45)), j)
        d = words[cut]["e"] - w["s"]
        if d < 1.2:
            continue
        text = norm(" ".join(x["w"] for x in words[i:cut + 1]))
        sc = (3 * engine._count(text, engine.HOOK_WORDS) + 3 * engine._count(text, engine.EMO_WORDS)
              + 2 * (words[cut]["w"][-1:] in "!?") + 1.5 * starts
              + 1.0 * (words[cut]["w"][-1:] in ".!?…") + min(1.5, (cut - i + 1) / d / 3))
        if sc > best_sc:
            best, best_sc = (w["s"], words[cut]["e"]), sc
    if not best:
        return None
    return max(0.0, best[0] - 0.05), min(total, best[1] + 0.12)


def intro_window(words, total, s):
    secs = max(1.0, min(8.0, float(s.get("intro_secs") or 3)))
    at = float(s.get("intro_at") if s.get("intro_at") is not None else -1)
    if at >= 0:
        a = min(at, max(0.0, total - 1.0))
        end = min(total, a + secs)
        ends = [w["e"] for w in words if a + 0.8 < w["e"] <= end + 0.4]
        return a, min(total, (ends[-1] + 0.1) if ends else end)
    return pick_intro(words, total, secs)


# ============================================================== carpetas
def _list(folder, exts):
    os.makedirs(folder, exist_ok=True)
    return sorted(f for f in os.listdir(folder) if f.lower().endswith(exts))


def list_music():
    return _list(MUSIC_DIR, AUD_EXT)


def list_outros():
    return _list(OUTRO_DIR, IMG_EXT + VID_EXT)


def file_in(folder, name):
    p = os.path.join(folder, os.path.basename(str(name or "")))
    return p if name and os.path.isfile(p) else None


# ============================================================== armar el clip
def build(cut, words, total, s, work, name, log):
    """Aplica gancho, memes con pausa y cierre.

    Devuelve (video, palabras, duracion, reloj, inserciones, fin_del_contenido)."""
    import reacciones
    tl = {"intro": 0.0, "inserts": []}
    intro = intro_window(words, total, s) if s.get("intro") else None
    lib = {it["id"]: it for it in reacciones.load_library()} if s.get("inserts") else {}
    ins = []
    for p in sorted(s.get("inserts") or [], key=lambda x: float(x.get("at", 0))):
        it = lib.get(p.get("id"))
        if not it or not os.path.exists(reacciones.item_path(it)):
            continue
        at = max(0.1, min(float(p.get("at", 0)), total - 0.2))
        if ins and at - ins[-1][0] < 0.1:
            continue
        d = max(0.4, min(float(p.get("secs") or it.get("dur") or 2), it.get("dur") or 15, 15))
        ins.append((at, round(d, 2), it))
    outro = file_in(OUTRO_DIR, s.get("outro")) if s.get("outro_on") else None
    if s.get("intro") and not intro:
        log("  Gancho al inicio omitido: el clip es muy corto o no tiene voz.")
    if not intro and not ins and not outro:
        return cut, words, total, tl, [], total

    args, flt, labels = [engine.FFMPEG, "-y", "-i", cut], [], []
    fps, w, h = engine.OUT_FPS, *_size(cut)
    vfmt = f"fps={fps},scale={w}:{h},setsar=1,format=yuv420p,setpts=PTS-STARTPTS"
    afmt = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS"

    def piece(a, b):
        k = len(labels)
        d = b - a
        flt.append(f"[0:v]trim={a:.3f}:{b:.3f},{vfmt}[v{k}]")
        flt.append(f"[0:a]atrim={a:.3f}:{b:.3f},{afmt},afade=t=in:d=0.02,"
                   f"afade=t=out:st={max(0, d - 0.03):.3f}:d=0.03,apad=whole_dur={d:.3f},"
                   f"atrim=0:{d:.3f}[a{k}]")
        labels.append(f"[v{k}][a{k}]")

    def frozen(at, d, path=None, vol=1.0):
        k = len(labels)
        at = max(0.0, min(at, total - 0.12))
        flt.append(f"[0:v]trim=start={at:.3f},trim=end_frame=1,setpts=PTS-STARTPTS,"
                   f"tpad=stop_mode=clone:stop_duration={d:.3f},{vfmt},trim=0:{d:.3f}[v{k}]")
        if path:
            n = args.count("-i")
            args.extend(["-i", path])
            flt.append(f"[{n}:a]{afmt},volume={vol:.2f},atrim=0:{d:.3f},"
                       f"afade=t=out:st={max(0, d - 0.12):.3f}:d=0.12,"
                       f"apad=whole_dur={d:.3f},atrim=0:{d:.3f}[a{k}]")
        else:
            flt.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{d:.3f},{afmt}[a{k}]")
        labels.append(f"[v{k}][a{k}]")

    def q(t):   # a cuadros exactos, para que audio y video no se separen
        return round(t * fps) / fps

    full = []
    if intro:
        a, b = q(intro[0]), q(intro[1])
        piece(a, b)
        tl["intro"] = round(b - a, 3)
    pos = 0.0
    vol = float(s.get("react_vol", 1.0))
    for at, d, it in ins:
        at, d = q(at), q(d)
        piece(pos, at)
        frozen(at, d, reacciones.item_path(it) if it.get("audio") else None, vol)
        t0 = to_final(at, tl)
        tl["inserts"].append([round(at, 3), round(d, 3)])
        full.append((it, t0, t0 + d))
        pos = at
    piece(pos, total)
    end = tl["intro"] + total + sum(d for _, d in tl["inserts"])
    new_total = end
    if outro:
        is_img = outro.lower().endswith(IMG_EXT)
        od = q(float(s.get("outro_secs") or 2.5) if is_img
               else min(10.0, engine.probe(outro)["duration"]))
        has_a = not is_img and engine.probe(outro)["audio"]
        frozen(total - 0.15, od, outro if has_a else None)
        full.append(({"path": outro}, end, end + od))
        new_total += od
    flt.append("".join(labels) + f"concat=n={len(labels)}:v=1:a=1[v][a]")
    out = os.path.join(work, f"{name}_montaje.mp4")
    engine.run([*args, "-filter_complex", ";".join(flt), "-map", "[v]", "-map", "[a]",
                "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-c:a", "aac",
                "-b:a", "192k", "-ar", "48000", out])
    new = []
    if intro:
        a, b = intro
        new += [{"w": x["w"], "s": max(0.0, x["s"] - a), "e": min(b, x["e"]) - a} for x in words
                if x["s"] >= a - 0.02 and x["e"] <= b + 0.1]
    for x in words:
        ns = to_final(x["s"] + 0.002, tl)
        new.append({"w": x["w"], "s": ns, "e": ns + (x["e"] - x["s"])})
    if intro:
        log(f"  Gancho al inicio: {tl['intro']:.1f} s")
    if ins:
        log(f"  {len(ins)} memes con pausa")
    return out, new, new_total, tl, full, end


def _size(video):
    i = engine.probe(video)
    return i["width"] // 2 * 2, i["height"] // 2 * 2


# ============================================================== sonidos y musica
def transition_sounds(cut, tl, zooms, s, work, name):
    """Sonido en la transicion del gancho y en los golpes de zoom."""
    import memes
    plan = []
    if tl.get("intro") and (s.get("intro_sfx") or "ninguno") != "ninguno":
        plan.append(("", max(0.0, tl["intro"] - 0.12), 0, s["intro_sfx"]))
    if s.get("zoom_sfx"):
        plan += [("", z["t"], 0, "whoosh") for z in zooms if z["type"] == "golpe"]
    return memes.mix_sfx(cut, plan, s, work, name + "_tr") if plan else cut


def add_music(cut, s, work, name, total, log):
    p = file_in(MUSIC_DIR, s.get("music"))
    if not p:
        return cut
    vol = max(0.0, min(1.0, float(s.get("music_vol") or 0.18)))
    out = os.path.join(work, f"{name}_musica.mp4")
    fade = max(0.0, total - 1.2)
    music = (f"[1:a]aresample=48000,aformat=channel_layouts=stereo,volume={vol:.2f},"
             f"afade=t=in:d=0.4,afade=t=out:st={fade:.2f}:d=1.2[m]")
    if s.get("music_duck", True):   # baja sola cuando alguien habla
        chain = (f"{music};[0:a]asplit[v1][v2];[m][v2]sidechaincompress=threshold=0.03:ratio=6:"
                 "attack=30:release=350[m2];[v1][m2]")
    else:
        chain = f"{music};[0:a][m]"
    chain += "amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]"
    engine.run([engine.FFMPEG, "-y", "-i", cut, "-stream_loop", "-1", "-i", p, "-filter_complex",
                chain, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a",
                "192k", "-ar", "48000", "-t", f"{total:.3f}", out])
    log("  Música: " + os.path.basename(p))
    return out


# ============================================================== zoom
def plan_zooms(words, total, s, keywords, busy=()):
    """Zooms elegidos a mano o automaticos (en palabras clave)."""
    out = []
    for z in s.get("zooms") or []:
        t = max(0.0, min(float(z.get("t", 0)), total - 0.2))
        out.append({"t": round(t, 2), "d": round(max(0.3, min(float(z.get("d") or 2), total - t)), 2),
                    "type": z.get("type") if z.get("type") in ZOOMS else "lento",
                    "amt": max(0.03, min(0.8, float(z.get("amt") or 0.16)))})
    # en 2 pantallas el zoom automatico moveria la union y cortaria a una persona
    if out or not s.get("zoom_auto") or s.get("layout") == "dos":
        return sorted(out, key=lambda z: z["t"])
    kws, last = set(keywords or []), -4.0
    kinds = ["lento", "golpe", "lento", "alejar"]
    for w in words:
        t = w["s"]
        if t < 1.5 or t - last < 6 or t > total - 2.5:
            continue
        strong = bare(w["w"]) in kws or w["w"][-1:] in "!?" or t - last > 9
        if not strong or any(a - 1 < t < b + 0.3 for a, b in busy):
            continue
        k = kinds[len(out) % len(kinds)]
        out.append({"t": round(t, 2), "d": 1.2 if k == "golpe" else 3.0, "type": k,
                    "amt": 0.18 if k == "golpe" else 0.14})
        last = t
    return out


class Zoomer:
    def __init__(self, zooms):
        self.z = [dict(z, c=None) for z in zooms]

    def apply(self, img, t):
        import memes
        for z in self.z:
            k = t - z["t"]
            if not (0 <= k < z["d"]):
                continue
            if z["c"] is None:
                z["c"] = memes._face_center(img)
            f = k / z["d"]
            ease = f * f * (3 - 2 * f)
            if z["type"] == "lento":
                v = 1 + z["amt"] * ease
            elif z["type"] == "alejar":
                v = 1 + z["amt"] * (1 - ease)
            else:   # golpe: entra de golpe y suelta al final
                v = 1 + z["amt"] * min(1.0, k / 0.08, (z["d"] - k) / 0.12)
            if v > 1.002:
                img = memes._zoom_at(img, v, *z["c"])
            break
        return img


# ============================================================== camaras
def two_faces(video, box, t0, t1):
    """Las dos personas que mas salen en el tramo: [(cx, cy, alto_cara), ...] (izq, der)."""
    bx0, by0, bx1, by1 = box
    W, H = bx1 - bx0, by1 - by0
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or engine.OUT_FPS
    pts, sc = [], 640 / W
    for k in range(14):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int((t0 + (t1 - t0) * (k + 0.5) / 14) * fps))
        ok, fr = cap.read()
        if not ok:
            continue
        small = cv2.resize(fr[by0:by1, bx0:bx1], (640, max(2, int(H * sc))))
        for f in engine.detect_faces(small):
            pts.append(((f[0] + f[2] / 2) / sc, (f[1] + f[3] / 2) / sc, f[3] / sc))
    cap.release()
    groups = []
    for p in sorted(pts):
        if groups and p[0] - np.mean([q[0] for q in groups[-1]]) < W * 0.09:
            groups[-1].append(p)
        else:
            groups.append([p])
    # la gente de fondo sale pequena: cuenta cuanto aparece y cuanto ocupa
    groups.sort(key=lambda g: len(g) * np.median([p[2] for p in g]), reverse=True)
    return sorted(tuple(float(np.median(c)) for c in zip(*g)) for g in groups[:2])


class Cameras:
    """Encuadre de cada momento del clip."""

    def __init__(self, video, box, s, total, base_mode, base_cam, fps, W, H, OW, OH, log):
        self.base_mode, self.base_cam, self.fps = base_mode, base_cam, fps
        self.W, self.H, self.OW, self.OH = W, H, OW, OH
        cams = sorted((dict(c) for c in s.get("cams") or []), key=lambda c: float(c.get("t", 0)))
        if not cams or float(cams[0].get("t", 0)) > 0.05:
            cams.insert(0, {"t": 0, "layout": "dos" if s.get("layout") == "dos" else "auto",
                            "x": s.get("two_x"), "x2": s.get("two_x2")})
        self.cams = []
        for i, c in enumerate(cams):
            t0 = float(c.get("t", 0))
            t1 = float(cams[i + 1]["t"]) if i + 1 < len(cams) else total
            lay = c.get("layout") if c.get("layout") in CAMS else "auto"
            faces = None
            if lay == "dos":
                if c.get("x") not in (None, "") and c.get("x2") not in (None, ""):
                    faces = [(float(c["x"]) * W, H * 0.42, H * 0.2),
                             (float(c["x2"]) * W, H * 0.42, H * 0.2)]
                else:
                    faces = two_faces(video, box, t0, t1)
                if len(faces) < 2:
                    log("  2 pantallas: solo veo a una persona en esa toma; sigo a quien habla.")
                    lay = "auto"
            self.cams.append((t0, lay, float(c.get("x") if c.get("x") not in (None, "") else 0.5),
                              faces))

    def compose(self, frame, i):
        t = i / self.fps
        cam = self.cams[0]
        for c in self.cams:
            if t + 1e-3 >= c[0]:
                cam = c
        _, lay, x, faces = cam
        W, H, OW, OH = self.W, self.H, self.OW, self.OH
        if lay == "dos":
            return self._two(frame, faces)
        if lay == "fit":
            return engine.compose_frame(frame, "fit", W / 2, W, H, OW, OH)
        if lay == "fixed" and W / H > OW / OH + 0.02:
            return engine.compose_frame(frame, "crop", x * W, W, H, OW, OH)
        cx = self.base_cam[min(i, len(self.base_cam) - 1)] if self.base_cam is not None else W / 2
        return engine.compose_frame(frame, self.base_mode, cx, W, H, OW, OH)

    def _two(self, frame, faces):
        W, H, OW, OH = self.W, self.H, self.OW, self.OH
        tall = OH >= OW
        pw, ph = (OW, OH // 2) if tall else (OW // 2, OH)
        gap = abs(faces[1][0] - faces[0][0])
        parts = []
        for cx, cy, fh in faces:
            ch = min(H, max(H * 0.35, fh * 3.1))
            cw = ch * pw / ph
            lim = min(W, max(gap * 1.15, W * 0.2))   # que no se cuele la otra persona
            if cw > lim:
                cw, ch = lim, lim * ph / pw
            x0 = int(min(max(0, cx - cw / 2), W - cw))
            y0 = int(min(max(0, cy - ch * 0.47), H - ch))
            crop = frame[y0:y0 + int(ch), x0:x0 + int(cw)]
            parts.append(cv2.resize(crop, (pw, ph), interpolation=cv2.INTER_LINEAR))
        out = np.vstack(parts) if tall else np.hstack(parts)
        m = max(3, OW // 270)
        if tall:
            out[ph - m:ph + m] = 255
        else:
            out[:, pw - m:pw + m] = 255
        if out.shape[:2] != (OH, OW):
            out = cv2.resize(out, (OW, OH))
        return out

    def info(self):
        return [{"t": round(t, 2), "layout": lay, "x": x} for t, lay, x, _ in self.cams]


# ============================================================== color y gancho (imagen)
def _curve(pts):
    return np.interp(np.arange(256), *zip(*pts)).astype(np.float32)


def _lut(b=1.0, g=1.0, r=1.0, curve=((0, 0), (255, 255))):
    c = _curve(curve)
    return np.clip(np.stack([c * b, c * g, c * r], -1), 0, 255).astype(np.uint8)[None]


_LOOK = {
    "vivo": (_lut(curve=((0, 0), (64, 56), (192, 202), (255, 255))), 1.28),
    "calido": (_lut(0.90, 1.0, 1.07), 1.08),
    "frio": (_lut(1.09, 1.0, 0.92), 1.0),
    "cine": (_lut(0.97, 0.99, 1.04, ((0, 12), (60, 54), (190, 200), (255, 246))), 0.88),
    "suave": (_lut(curve=((0, 16), (128, 134), (255, 248))), 0.95),
    "bn": (_lut(curve=((0, 0), (64, 54), (192, 204), (255, 255))), 0.0),
}


def grade(img, look):
    if look not in _LOOK:
        return img
    lut, sat = _LOOK[look]
    out = cv2.LUT(img, lut)
    if sat != 1.0:
        g = cv2.cvtColor(cv2.cvtColor(out, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        out = cv2.addWeighted(out, sat, g, 1 - sat, 0)
    return out


def intro_image(img, t, L, s):
    """Efecto del gancho mientras dura y transicion al resto del clip."""
    if not L or t > L + 0.35:
        return img
    H, W = img.shape[:2]
    fx, tr = s.get("intro_fx") or "bn", s.get("intro_trans") or "flash"
    if t < L:
        if fx == "bn":
            img = grade(img, "bn")
        elif fx == "cine":
            img = grade(img, "cine")
            b = int(H * 0.07)
            img[:b] = 0
            img[H - b:] = 0
        if fx in ("zoom", "bn"):
            import memes
            img = memes._zoom_at(img, 1 + 0.10 * t / L, W / 2, H * 0.42)
    d = t - L
    if tr == "flash" and -0.06 <= d < 0.28:
        a = 1 - abs(d) / 0.06 if d < 0 else 1 - d / 0.28
        img = cv2.addWeighted(img, 1 - a * 0.9, np.full_like(img, 255), a * 0.9, 0)
    elif tr == "negro" and -0.18 <= d < 0.18:
        img = cv2.convertScaleAbs(img, alpha=abs(d) / 0.18)
    elif tr == "barrido" and -0.14 <= d < 0.14:
        k = max(3, int(W * 0.45 * (1 - abs(d) / 0.14)))
        small = cv2.resize(img, (W // 4, H // 4))
        small = cv2.blur(small, (max(1, k // 4), 1))
        img = np.roll(cv2.resize(small, (W, H)), int(-W * d * 1.5), axis=1)
    elif tr == "glitch" and -0.12 <= d < 0.2:
        rng = np.random.default_rng(int((t + 1) * 30))
        img = img.copy()
        amp = int(W * 0.05)
        for _ in range(9):
            y = int(rng.integers(0, H - 20))
            hh = int(rng.integers(12, max(13, H // 9)))
            img[y:y + hh] = np.roll(img[y:y + hh], int(rng.integers(-amp, amp)), axis=1)
        img[..., 2] = np.roll(img[..., 2], amp // 3, axis=1)
        img[..., 0] = np.roll(img[..., 0], -amp // 3, axis=1)
    return img


class FullSource:
    """Meme con pausa o cierre: ocupa la pantalla entera."""

    def __init__(self, item, t0, t1, fps, OW, OH):
        import reacciones
        self.t0, self.t1, self.OW, self.OH = t0, t1, OW, OH
        path = item.get("path")
        self.still = None
        self.src = None
        if path and path.lower().endswith(IMG_EXT):
            im = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
            self.still = self._fit(im) if im is not None else None
        else:
            self.src = reacciones.ReactSource(item, t0, t1, fps)

    def _fit(self, fr):
        """Completo si la forma es parecida; si no, con fondo desenfocado."""
        import reacciones
        h, w = fr.shape[:2]
        if abs((w / h) / (self.OW / self.OH) - 1) < 0.25:
            return reacciones._cover(fr, self.OW, self.OH)
        return engine.compose_frame(fr, "fit", w / 2, w, h, self.OW, self.OH)

    def apply(self, img, t):
        if not (self.t0 - 1e-3 <= t < self.t1):
            return img
        if self.still is not None:
            return self.still.copy()
        fr = self.src.frame() if self.src else None
        return img if fr is None else self._fit(fr)

    def close(self):
        if self.src:
            self.src.close()
