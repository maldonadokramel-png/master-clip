"""Master Clip - vista previa en vivo del editor, tira de fotogramas y ondas de audio.

La vista se hace en dos pasos:
  base   el clip ya cortado, encuadrado y montado, SIN textos y a media resolucion (lento)
  vista  la base con los subtitulos, el titulo, el logo y los emojis reales encima (rapido)
Cambiar un texto o un estilo solo repite el segundo paso.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time

import numpy as np

import engine
from engine import FFMPEG, NO_WINDOW, bare

# ajustes que solo tocan la capa de textos: no obligan a rehacer la base
OVERLAY_KEYS = {"captions", "upper", "emojis", "title_on", "title_secs", "title_style", "title_anim", "title_font", "title_size", "title_ink", "title_box",
                "title_y",
                "logo_on", "logo_pos", "logo_scale", "logo_alpha", "logo_shadow", "overlay_on",
                "progress", "style", "color", "kw_color", "cap_font", "cap_size", "cap_y",
                "brand_color", "hashtags", "footer", "cover_auto", "cover_first", "cover_design",
                "cover_font", "cover_color", "cover_accent", "title_rules", "broll_dir",
                "pexels_key"}
OFF = {"captions": False, "emojis": False, "title_on": False, "logo_on": False,
       "overlay_on": False, "progress": False, "cover_auto": False, "cover_first": False}
_VIEW_LOCK = threading.Lock()
_WAVE_LOCK = threading.Lock()
_WAVES = set()


def live_dir(pid, name):
    d = os.path.join(engine.project_dir(pid), "_vivo", re.sub(r"[^\w\-]", "", name))
    os.makedirs(d, exist_ok=True)
    return d


def _same(o):
    """1 y 1.0 son lo mismo: la pagina manda enteros donde Python guarda decimales."""
    if isinstance(o, dict):
        return {k: _same(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_same(v) for v in o]
    if isinstance(o, float):
        return int(o) if o == int(o) else round(o, 4)
    return o


def edit_text(all_words, clip, text, span=None):
    """Correcciones del texto. `span` es el tramo del original que cubre ese texto: asi, si a la
    vez se alargo el clip, lo nuevo conserva sus palabras."""
    c = {k: clip[k] for k in ("start", "end", "segments", "word_edits", "edit_span")
         if clip.get(k) is not None}
    if span and not clip.get("segments"):
        c["start"], c["end"] = float(span[0]), float(span[1])
    base = engine.clip_words(all_words, c)
    text = re.sub(r"\s+", " ", str(text)).strip()
    if text == " ".join(w["w"] for w in base):
        return
    edits = engine.apply_text_edit(base, text)
    old = clip.get("edit_span")
    if base:
        a, b = base[0]["s"], base[-1]["e"]
        clip["edit_span"] = [min(a, old[0]), max(b, old[1])] if old else [a, b]
    clip["word_edits"] = edits


def _hash(obj):
    obj = _same(obj)
    return hashlib.sha1(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:14]


def draft(project, clip, data):
    """Copia del clip con los cambios del editor, sin guardar nada."""
    c = json.loads(json.dumps(clip))
    for k in ("title", "hook"):
        if k in data:
            c[k] = str(data[k])[:200]
    if "keywords" in data:
        c["keywords"] = [bare(k) for k in re.split(r"[\s,]+", str(data["keywords"])) if bare(k)]
        c["emojis"] = {k: v for k, v in (c.get("emojis") or {}).items()
                       if k in c["keywords"]} or engine.auto_emojis(c["keywords"])
    if c.get("segments"):
        if data.get("segments"):
            segs = []
            for x in data["segments"]:
                a, b = (x["start"], x["end"]) if isinstance(x, dict) else x
                a, b = max(0.0, round(float(a), 2)), round(float(b), 2)
                if b - a >= 0.3:
                    segs.append([a, b])
            if segs and segs != c["segments"]:
                c["segments"] = segs
                c.pop("word_edits", None)
                c.pop("edit_span", None)
    elif "start" in data and "end" in data:
        a, b = round(max(0, float(data["start"])), 2), round(float(data["end"]), 2)
        if b - a >= 1:
            c["start"], c["end"] = a, b
    ov = c.setdefault("overrides", {})
    for k, v in (data.get("overrides") or {}).items():
        if k in engine.DEFAULTS:
            ov[k] = v
    if data.get("timeline"):
        c["timeline"] = data["timeline"]
    if "text" in data:
        same = c.get("segments") == clip.get("segments")
        if same:
            edit_text(engine.load_words(project["id"]), c, data["text"], data.get("span"))
    return c, engine.settings_for(project, c)


def base_key(clip, s):
    k = {a: b for a, b in s.items() if a not in OVERLAY_KEYS}
    k["_t"] = [clip["start"], clip["end"], clip.get("segments"), clip.get("timeline")]
    # cosas del texto que si cambian la imagen o el sonido
    if s.get("vo_hook") or (s.get("meme") or "ninguno") != "ninguno":
        k["_h"] = clip.get("hook")
    if s.get("zoom_auto") or s.get("broll"):
        k["_k"] = clip.get("keywords")
    return _hash(k)


def base_info(pid, name, key):
    d = live_dir(pid, name)
    try:
        with open(os.path.join(d, key + ".json"), encoding="utf-8") as f:
            info = json.load(f)
        if os.path.exists(os.path.join(d, key + ".mp4")):
            for x in (".mp4", ".json"):   # en uso: que _tidy no la tome por vieja
                os.utime(os.path.join(d, key + x))
            return info
    except (OSError, ValueError):
        pass
    return None


def make_base(project, clip, s, key, log, cancelled, progress):
    pid, name = project["id"], clip["name"]
    d = live_dir(pid, name)
    work = os.path.join(d, "t_" + key)
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    try:
        c = {**clip, "name": "base"}
        c.pop("cover", None)
        info = engine.render_clip(project["source_path"], c, engine.load_words(pid), work,
                                  {**s, **OFF, "_vivo": True}, log, cancelled, progress)
        os.replace(os.path.join(work, "base.mp4"), os.path.join(d, key + ".mp4"))
        keep = {k: info.get(k) for k in ("final_duration", "timeline", "zooms", "cams", "reactions",
                                         "fx", "captions_at", "words_at", "main_end", "meme")}
        keep["moved"] = {k: v for k, v in (info.get("overrides") or {}).items()
                         if k in ("react_pins", "meme_fx_pins", "zooms", "cams")
                         and v != (clip.get("overrides") or {}).get(k)}
        with open(os.path.join(d, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(keep, f, ensure_ascii=False)
        # el montaje pudo mover los tiempos: lo mismo, pedido con los tiempos nuevos, ya esta hecho
        c2 = {**clip, "timeline": keep["timeline"]}
        k2 = base_key(c2, {**s, **keep["moved"]})
        if k2 != key:
            for ext in (".mp4", ".json"):
                a, b = os.path.join(d, key + ext), os.path.join(d, k2 + ext)
                if os.path.exists(b):
                    os.remove(b)
                try:
                    os.link(a, b)
                except OSError:
                    shutil.copy2(a, b)
        return keep
    finally:
        shutil.rmtree(work, ignore_errors=True)
        _tidy(d)


def _stamp(path):
    """Marca del archivo. La fecha de las bases cambia al usarlas: ahi vale el tamano."""
    return os.path.getsize(path) if os.sep + "_vivo" + os.sep in os.path.normpath(path) \
        else int(os.path.getmtime(path))


def _tidy(d, keep=24):
    """Deja solo los archivos mas nuevos de cada clip."""
    fs = [os.path.join(d, f) for f in os.listdir(d) if not f.startswith("t_")]
    for f in sorted(fs, key=os.path.getmtime, reverse=True)[keep:]:
        try:
            os.remove(f)
        except OSError:
            pass


def clean_old(days=5):
    limit = time.time() - days * 86400
    for pid in os.listdir(engine.PROJECTS):
        root = os.path.join(engine.PROJECTS, pid, "_vivo")
        if os.path.isdir(root) and os.path.getmtime(root) < limit:
            shutil.rmtree(root, ignore_errors=True)


def make_view(project, clip, s, key, info, text=None):
    """Pone los textos reales sobre la base. Devuelve el nombre del archivo."""
    pid = project["id"]
    d = live_dir(pid, clip["name"])
    words = [dict(w) for w in info.get("words_at") or []]
    if text:
        new = [w for w in re.sub(r"\s+", " ", text).strip().split(" ")
               if not (s["remove_fillers"] and bare(w) in engine.FILLERS)]
        words = engine.apply_text_edit(words, " ".join(new))
    look = {k: s.get(k) for k in OVERLAY_KEYS}
    marks = [os.path.getmtime(p) for p in (engine.logo_path(), engine.overlay_path()) if p]
    vk = f"{key}_{_hash([look, clip.get('hook'), clip.get('keywords'), clip.get('emojis'), text, marks])}"
    out = os.path.join(d, vk + ".mp4")
    if os.path.exists(out):
        os.utime(out)
        return vk + ".mp4", words
    with _VIEW_LOCK:
        OW, OH = (x // 2 for x in engine.ASPECTS.get(s["aspect"], engine.ASPECTS["9:16"]))
        work = os.path.join(d, "t_v" + vk[-12:])
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        try:
            layers = engine.text_layers(clip, words, s, OW, OH, meme=bool(info.get("meme")))
            _burn(os.path.join(d, key + ".mp4"), work, words, s, clip, layers, OW, OH,
                  info.get("main_end") or info["final_duration"], info["final_duration"])
            os.replace(os.path.join(work, "v.mp4"), out)
        finally:
            shutil.rmtree(work, ignore_errors=True)
            _tidy(d)
    return vk + ".mp4", words


def _burn(base, work, words, s, clip, layers, OW, OH, t_end, dur):
    from PIL import Image
    s = engine.caption_place(dict(s), OW, OH)
    inp, chain, last = [], [], "0:v"
    n = 1
    for img, x, y, a, b in layers[:40]:
        f = f"l{n}.png"
        Image.fromarray(img).save(os.path.join(work, f))
        inp += ["-i", f]
        chain.append(f"[{last}][{n}:v]overlay={x}:{y}:enable='between(t,{a:.3f},{min(b, t_end):.3f})'[o{n}]")
        last = f"o{n}"
        n += 1
    if s["progress"]:
        c = s["brand_color"].lstrip("#")
        inp += ["-f", "lavfi", "-t", f"{dur:.2f}", "-i", f"color=0x{c}:s={OW}x6:r=30"]
        chain.append(f"[{last}][{n}:v]overlay=x='-W+W*t/{max(dur, .1):.2f}':y=H-6:shortest=0:eof_action=pass[o{n}]")
        last = f"o{n}"
        n += 1
    if s["captions"] and words:
        engine.write_ass(os.path.join(work, "c.ass"), words, s, clip.get("keywords") or [], OW, OH)
        fd = os.path.join(engine.DATA_DIR, "_letras")
        _fonts(fd)
        try:
            rel = os.path.relpath(fd, work).replace("\\", "/")
        except ValueError:
            shutil.copytree(engine.FONTS_DIR, os.path.join(work, "f"))
            rel = "f"
        chain.append(f"[{last}]ass=c.ass:fontsdir='{rel}'[fin]")
        last = "fin"
    cmd = [FFMPEG, "-v", "error", "-y", "-i", base, *inp]
    if chain:
        cmd += ["-filter_complex", ";".join(chain), "-map", f"[{last}]", "-map", "0:a?"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "23", "-pix_fmt", "yuv420p",
            "-g", "15", "-c:a", "copy", "-movflags", "+faststart", "v.mp4"]
    r = subprocess.run(cmd, cwd=work, capture_output=True, creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[-400:])


def _fonts(fd):
    """Carpeta de letras en una ruta fija (el filtro ass no acepta 'C:')."""
    os.makedirs(fd, exist_ok=True)
    for f in os.listdir(engine.FONTS_DIR):
        if f.endswith(".ttf") and not os.path.exists(os.path.join(fd, f)):
            shutil.copy2(os.path.join(engine.FONTS_DIR, f), fd)


def timed_words(pid, clip, s):
    """Palabras del clip con su tiempo en el video ya montado (t, u) y en el original (s, e)."""
    import montaje
    ws = engine.clip_words(engine.load_words(pid), clip)
    if not ws:
        return []
    ivs = engine.flat(engine.clip_intervals(ws, clip, s))
    rmap = engine.remap_any if clip.get("segments") else engine.remap
    tl = clip.get("timeline")
    return [{"w": w["w"], "s": w["s"], "e": w["e"],
             "t": round(montaje.to_final(rmap(w["s"], ivs), tl), 2),
             "u": round(montaje.to_final(rmap(w["e"], ivs), tl), 2),
             "x": bool(s["remove_fillers"] and bare(w["w"]) in engine.FILLERS)} for w in ws]


def peek(url_or_path, local=None):
    """Titulo, duracion e imagen de un enlace o archivo, sin descargarlo."""
    if local:
        i = engine.probe(local)
        r = subprocess.run([FFMPEG, "-v", "error", "-ss", f"{min(5, i['duration'] / 3):.1f}", "-i",
                            local, "-frames:v", "1", "-vf", "scale=320:-2", "-f", "image2", "-c:v",
                            "mjpeg", "-"], capture_output=True, creationflags=NO_WINDOW)
        import base64
        return {"title": os.path.splitext(os.path.basename(local))[0], "duration": i["duration"],
                "thumb": "data:image/jpeg;base64," + base64.b64encode(r.stdout).decode()
                if r.stdout else ""}
    import yt_dlp
    o = {"quiet": True, "no_warnings": True, "noplaylist": True, "skip_download": True,
         "socket_timeout": 12}
    dp = engine.deno_path()
    if dp:
        o["js_runtimes"] = {"deno": {"path": dp}}
    with yt_dlp.YoutubeDL(o) as y:
        i = y.extract_info(url_or_path, download=False)
    return {"title": i.get("title") or "video", "duration": i.get("duration") or 0,
            "thumb": i.get("thumbnail") or "", "live": bool(i.get("is_live"))}


# ============================================================== ondas y tiras
def peaks(path, bins, rate=4000):
    r = subprocess.run([FFMPEG, "-v", "error", "-vn", "-i", path, "-map", "0:a:0", "-ac", "1",
                        "-ar", str(rate), "-f", "s16le", "-"], capture_output=True,
                       creationflags=NO_WINDOW)
    x = np.abs(np.frombuffer(r.stdout, np.int16).astype(np.float32))
    if len(x) < bins:
        return []
    n = len(x) // bins
    p = np.sqrt((x[:n * bins].reshape(bins, n) ** 2).mean(1))
    top = float(np.percentile(p, 98)) or 1.0
    return [round(float(min(1.0, v / top)), 2) for v in p]


def clip_wave(path, bins=500):
    side = f"{path}.{_stamp(path)}.onda"
    d = os.path.join(os.path.dirname(path), "_vivo") if "_vivo" not in path else os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    side = os.path.join(d, os.path.basename(side))
    if os.path.exists(side):
        with open(side, encoding="utf-8") as f:
            return json.load(f)
    p = peaks(path, bins)
    with open(side, "w", encoding="utf-8") as f:
        json.dump(p, f)
    return p


def strip(path, dur, n=24, h=72):
    """Una sola imagen con n fotogramas seguidos del clip."""
    d = os.path.join(os.path.dirname(path), "_vivo") if "_vivo" not in path else os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f"{os.path.basename(path)}.{_stamp(path)}.{n}.jpg")
    if not os.path.exists(out):
        tmp = out + f".{threading.get_ident()}.tmp.jpg"
        r = subprocess.run([FFMPEG, "-v", "error", "-y", "-i", path, "-an", "-vf",
                            f"fps={n / max(dur, 0.5):.5f},scale=-2:{h},tile={n}x1", "-frames:v", "1",
                            "-q:v", "5", tmp], capture_output=True, creationflags=NO_WINDOW)
        if r.returncode != 0 or not os.path.exists(tmp):
            return None
        os.replace(tmp, out)
    return out


def source_wave(project, bins=900):
    """Onda del video original. La primera vez se calcula aparte y devuelve None."""
    pid = project["id"]
    f = os.path.join(engine.project_dir(pid), "onda.json")
    if os.path.exists(f):
        try:
            with open(f, encoding="utf-8") as h:
                return json.load(h)
        except ValueError:
            pass
    src = project.get("source_path")
    if not src or not os.path.exists(src):
        return []
    if pid not in _WAVES:
        _WAVES.add(pid)

        def work():
            try:
                with _WAVE_LOCK:
                    p = peaks(src, bins, 1000)
                if os.path.isdir(os.path.dirname(f)):
                    with open(f, "w", encoding="utf-8") as h:
                        json.dump(p, h)
            except Exception:  # noqa: BLE001 - sin onda, el mapa se ve igual
                pass
            finally:
                _WAVES.discard(pid)
        threading.Thread(target=work, daemon=True).start()
    return None
