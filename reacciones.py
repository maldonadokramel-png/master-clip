"""Master Clip - reacciones (B-roll de videos reaccion).

  - Biblioteca local de reacciones clasificadas por emocion
  - Buscar en internet: YouTube (sin clave), Giphy y Pexels (claves gratis)
  - Bajar una reaccion de cualquier enlace (TikTok, Instagram, YouTube, Facebook, X...)
  - Recortar el segundo exacto y guardarla en la biblioteca
  - Ponerlas solas en los clips donde se dice algo que pide reaccion
    (corte completo, ventanita encima o pantalla dividida)
"""
import hashlib
import json
import os
import random
import re
import threading
import time
import urllib.parse
import uuid

import numpy as np
import cv2

import engine
from engine import DATA_DIR, bare, norm

REACT_DIR = os.path.join(DATA_DIR, "reacciones")
CLIPS_DIR = os.path.join(REACT_DIR, "clips")
RAW_DIR = os.path.join(REACT_DIR, "_descargas")
LIB_FILE = os.path.join(REACT_DIR, "biblioteca.json")
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi", ".gif")

# emocion -> nombre, busquedas sugeridas y palabras que la disparan en un clip
EMOTIONS = {
    "risa": {
        "name": "😂 Risa",
        "search": "jajaja meme",
        "words": ["jaja", "jajaja", "jajajaja", "risa", "chiste", "gracioso", "comico", "vacilon",
                  "relajo", "payaso", "chercha", "jodiendo", "riendo", "ridiculo", "loquera"],
    },
    "sorpresa": {
        "name": "😱 ¡Diache!",
        "search": "diache sorprendido meme",
        "words": ["diache", "diantre", "increible", "wow", "no puede ser", "en serio",
                  "impresionante", "mira eso", "imaginate", "nadie sabia", "sorpresa",
                  "brutal", "tremendo", "anja", "oh oh"],
    },
    "duda": {
        "name": "🤨 ¿Y eso?",
        "search": "y eso confundido meme",
        "words": ["y eso", "como asi", "raro", "extrano", "no entiendo", "explicame",
                  "sospechoso", "quien dijo eso", "tu ta claro", "que cosa"],
    },
    "negacion": {
        "name": "🙅 Eso no e' así",
        "search": "eso no es asi meme no no no",
        "words": ["mentira", "falso", "imposible", "jamas", "no es verdad", "eso no es asi",
                  "eso no e asi", "que va", "olvidate", "ni loco", "embuste"],
    },
    "enojo": {
        "name": "😠 Se calentó",
        "search": "enojado se calento meme",
        "words": ["abuso", "corrupto", "corrupcion", "verguenza", "indignante", "robo", "ladron",
                  "injusticia", "sinverguenza", "descaro", "abusador", "desgracia",
                  "irrespeto", "ofensa"],
    },
    "celebra": {
        "name": "🙌 Ta' to'",
        "search": "ta to celebrando meme",
        "words": ["bravo", "felicidades", "ganamos", "exito", "logro", "campeon", "excelente",
                  "gol", "victoria", "ta to", "brillante", "aplauso"],
    },
    "triste": {
        "name": "😢 Triste",
        "search": "llorando triste meme",
        "words": ["murio", "muerte", "tragedia", "lamentable", "triste", "dolor", "luto",
                  "victimas", "fallecio", "llanto", "desgarrador"],
    },
}
SAFE_SOURCES = {"pexels", "carpeta", "panorama", "subido"}
SOURCE_NAMES = {"youtube": "YouTube", "giphy": "Giphy", "pexels": "Pexels", "tiktok": "TikTok",
                "instagram": "Instagram", "facebook": "Facebook", "x": "X", "enlace": "Enlace",
                "carpeta": "Mi carpeta", "panorama": "Archivo Panorama", "subido": "Subido"}

_LOCK = threading.RLock()
JOBS = {}


# ============================================================== biblioteca
def _ensure_dirs():
    for d in (REACT_DIR, CLIPS_DIR, RAW_DIR):
        os.makedirs(d, exist_ok=True)
    for emo in EMOTIONS:
        os.makedirs(os.path.join(REACT_DIR, emo), exist_ok=True)
    readme = os.path.join(REACT_DIR, "LEEME.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write("Reacciones de Master Clip.\n\n"
                    "Puedes soltar videos cortos de reacción (2-4 segundos) dentro de las carpetas\n"
                    "risa, sorpresa, duda, negacion, enojo, celebra y triste.\n"
                    "Master Clip los añade solos a la biblioteca la próxima vez que la abras.\n\n"
                    "Las reacciones que descargas desde Master Clip se guardan en 'clips'.\n")


def load_library():
    _ensure_dirs()
    with _LOCK:
        try:
            with open(LIB_FILE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []


def save_library(items):
    _ensure_dirs()
    with _LOCK:
        tmp = LIB_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, LIB_FILE)


def item_path(item):
    return item.get("path") or os.path.join(REACT_DIR, item["file"])


def scan_folders():
    """Anade a la biblioteca los videos que el usuario solto en las carpetas por emocion."""
    items = load_library()
    known = {it["file"] for it in items}
    added = 0
    for emo in EMOTIONS:
        folder = os.path.join(REACT_DIR, emo)
        for f in sorted(os.listdir(folder)):
            rel = f"{emo}/{f}"
            if not f.lower().endswith(VIDEO_EXT) or rel in known:
                continue
            path = os.path.join(folder, f)
            try:
                info = engine.probe(path)
            except Exception:  # noqa: BLE001
                continue
            it = {"id": uuid.uuid4().hex[:10], "file": rel, "emotion": emo,
                  "title": os.path.splitext(f)[0][:60], "source": "carpeta", "url": "",
                  "risk": False, "dur": round(info["duration"], 2), "audio": info["audio"],
                  "added": time.strftime("%Y-%m-%d %H:%M")}
            it["thumb"] = _make_thumb(path, it["id"])
            items.append(it)
            added += 1
    # quitar entradas cuyo archivo ya no existe
    items = [it for it in items if os.path.exists(item_path(it))]
    save_library(items)
    return items, added


def _make_thumb(video, rid):
    cap = cv2.VideoCapture(video)
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, n // 3))
    ok, fr = cap.read()
    cap.release()
    if not ok:
        return ""
    h, w = fr.shape[:2]
    s = 240 / max(h, w)
    rel = f"clips/{rid}.jpg"
    ok, buf = cv2.imencode(".jpg", cv2.resize(fr, (int(w * s), int(h * s))))
    if ok:
        buf.tofile(os.path.join(REACT_DIR, rel))
    return rel


def update_item(rid, data):
    items = load_library()
    for it in items:
        if it["id"] == rid:
            if data.get("emotion") in EMOTIONS:
                it["emotion"] = data["emotion"]
            if "title" in data:
                it["title"] = str(data["title"])[:60]
            save_library(items)
            return it
    return None


def delete_item(rid):
    items = load_library()
    keep = []
    for it in items:
        if it["id"] == rid:
            for rel in (it.get("file"), it.get("thumb")):
                if rel:
                    try:
                        os.remove(os.path.join(REACT_DIR, rel))
                    except OSError:
                        pass
        else:
            keep.append(it)
    save_library(keep)


# ============================================================== buscar en internet
def _source_of(url):
    u = url.lower()
    for key, names in (("youtube", ("youtube.com", "youtu.be")), ("tiktok", ("tiktok.com",)),
                       ("instagram", ("instagram.com",)),
                       ("facebook", ("facebook.com", "fb.watch")),
                       ("x", ("twitter.com", "x.com")), ("giphy", ("giphy.com",)),
                       ("pexels", ("pexels.com",))):
        if any(n in u for n in names):
            return key
    return "enlace"


def search(query, emotion="", dominican=True, sources=("youtube", "giphy", "pexels"), log=print):
    """Busca reacciones. Devuelve (resultados, avisos)."""
    import extras
    q = (query or "").strip() or EMOTIONS.get(emotion, {}).get("search", "reaccion meme")
    brand = engine.load_brand()
    results, notes = [], []
    lock = threading.Lock()

    def add(lst):
        with lock:
            results.extend(lst)

    def youtube():
        import yt_dlp
        qq = q + (" dominicano" if dominican and "dominic" not in norm(q) else "")
        url = "https://www.youtube.com/results?" + urllib.parse.urlencode(
            {"search_query": qq + " #shorts", "sp": "EgIYAQ=="})   # filtro: menos de 4 min
        opts = {"quiet": True, "no_warnings": True, "extract_flat": True, "playlistend": 18}
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                info = y.extract_info(url, download=False)
        except Exception as e:  # noqa: BLE001
            notes.append("YouTube no respondió: " + str(e)[:80])
            return
        out = []
        for e in info.get("entries") or []:
            vid, d = e.get("id"), e.get("duration")
            if not vid or not d or d > 600:
                continue
            out.append({"source": "youtube", "id": vid, "title": e.get("title") or "",
                        "thumb": f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg",
                        "dur": d, "url": f"https://www.youtube.com/watch?v={vid}",
                        "risk": True})
        add(out)

    def giphy():
        key = (brand.get("giphy_key") or "").strip()
        if not key:
            notes.append("Giphy: añade tu clave gratis en 😂 Reacciones → Ajustes.")
            return
        qq = q + (" dominicano" if dominican and "dominic" not in norm(q) else "")
        params = {"api_key": key, "q": qq, "limit": 18, "lang": "es", "rating": "pg-13"}
        try:
            data = extras._get_json("https://api.giphy.com/v1/gifs/search?" +
                                    urllib.parse.urlencode(params))
            if not data.get("data") and dominican:   # sin resultados: probar sin "dominicano"
                params["q"] = q
                data = extras._get_json("https://api.giphy.com/v1/gifs/search?" +
                                        urllib.parse.urlencode(params))
        except Exception as e:  # noqa: BLE001
            notes.append("Giphy no respondió (¿clave correcta?): " + str(e)[:60])
            return
        out = []
        for g in data.get("data", []):
            im = g.get("images", {})
            mp4 = (im.get("original") or {}).get("mp4") or (im.get("downsized_small") or {}).get("mp4")
            if not mp4:
                continue
            out.append({"source": "giphy", "id": g.get("id"), "title": g.get("title") or "GIF",
                        "thumb": (im.get("fixed_height_still") or im.get("original_still") or {}).get("url", ""),
                        "preview": (im.get("fixed_height") or {}).get("mp4", ""),
                        "dur": None, "url": mp4, "page": g.get("url", ""), "risk": True})
        add(out)

    def pexels():
        key = (brand.get("pexels_key") or "").strip()
        if not key:
            notes.append("Pexels: añade tu clave gratis en 🎨 Mi marca para videos sin derechos.")
            return
        qq = q.replace("meme", "").strip() or "surprised person"
        try:
            data = extras._get_json("https://api.pexels.com/videos/search?" + urllib.parse.urlencode(
                {"query": qq, "per_page": 15, "locale": "es-ES", "size": "medium"}),
                {"Authorization": key})
        except Exception as e:  # noqa: BLE001
            notes.append("Pexels no respondió: " + str(e)[:60])
            return
        out = []
        for v in data.get("videos", []):
            files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                     and (f.get("width") or 0) >= 480]
            if not files:
                continue
            f = min(files, key=lambda f: abs(min(f["width"], f["height"]) - 720))
            out.append({"source": "pexels", "id": str(v["id"]), "title": v.get("url", "").rstrip("/").split("/")[-1].replace("-", " ")[:60] or "Pexels",
                        "thumb": v.get("image", ""), "dur": v.get("duration"),
                        "url": f["link"], "page": v.get("url", ""), "risk": False})
        add(out)

    fns = {"youtube": youtube, "giphy": giphy, "pexels": pexels}
    threads = [threading.Thread(target=fns[s]) for s in sources if s in fns]
    for t in threads:
        t.start()
    for t in threads:
        t.join(40)
    order = {s: i for i, s in enumerate(sources)}
    # intercalar fuentes para que se vean todas arriba
    by = {}
    for r in results:
        by.setdefault(r["source"], []).append(r)
    mixed = []
    for i in range(max((len(v) for v in by.values()), default=0)):
        for s in sorted(by, key=lambda s: order.get(s, 9)):
            if i < len(by[s]):
                mixed.append(by[s][i])
    return mixed, notes


# ============================================================== bajar un video para recortarlo
def _raw_id(url, start=0):
    return hashlib.sha1(f"{url}|{int(start)}".encode()).hexdigest()[:14]


def _job(jid, **k):
    JOBS.setdefault(jid, {}).update(k)


def fetch(url, source="", title="", risk=None, start=0):
    """Empieza a bajar el video (en segundo plano). Devuelve el id del trabajo."""
    _ensure_dirs()
    source = source or _source_of(url)
    rid = _raw_id(url, start)
    jid = "r" + uuid.uuid4().hex[:8]
    _job(jid, id=jid, status="running", progress=0, msg="Conectando…", raw=None,
         source=source, url=url, title=title, risk=(source not in SAFE_SOURCES) if risk is None else risk)
    threading.Thread(target=_fetch_worker, args=(jid, url, source, rid, start), daemon=True).start()
    return jid


def _fetch_worker(jid, url, source, rid, start):
    import extras
    out = os.path.join(RAW_DIR, rid + ".mp4")
    try:
        if not os.path.exists(out):
            if source in ("giphy", "pexels") or re.search(r"\.(mp4|webm|mov|gif)(\?|$)", url.lower()):
                _job(jid, msg="Descargando…")
                tmp = os.path.join(RAW_DIR, rid + "_src" + (".gif" if url.lower().split("?")[0].endswith(".gif") else ".mp4"))
                extras._download(url, tmp, progress=lambda f: _job(jid, progress=int(f * 90)))
                _normalize(tmp, out)
                os.remove(tmp)
            else:
                _ytdlp(jid, url, rid, start)
        info = engine.probe(out)
        title = JOBS[jid].get("title") or ""
        _job(jid, status="done", progress=100, msg="Listo", raw=rid,
             dur=round(info["duration"], 2), audio=info["audio"], title=title,
             offset=start)
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "login" in msg.lower() or "sign in" in msg.lower() or "cookies" in msg.lower():
            msg = ("Esa red pide iniciar sesión para bajar este video. Descárgalo con el "
                   "teléfono o el navegador y súbelo con el botón «Subir archivo».")
        _job(jid, status="error", msg=msg[-300:])


def _ytdlp(jid, url, rid, start):
    import yt_dlp
    tmpl = os.path.join(RAW_DIR, rid + "_src.%(ext)s")

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                _job(jid, progress=int(85 * (d.get("downloaded_bytes") or 0) / total),
                     msg="Descargando…")

    opts = {"outtmpl": tmpl, "quiet": True, "no_warnings": True, "noplaylist": True,
            "format": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b",
            "merge_output_format": "mp4", "ffmpeg_location": os.path.dirname(engine.FFMPEG),
            "progress_hooks": [hook], "retries": 3}
    dp = engine.deno_path()
    if dp:
        opts["js_runtimes"] = {"deno": {"path": dp}}
    with yt_dlp.YoutubeDL({**opts, "skip_download": True}) as y:
        info = y.extract_info(url, download=False)
    if not JOBS[jid].get("title"):
        _job(jid, title=(info.get("title") or "")[:60])
    dur = info.get("duration") or 0
    if dur > 900 or start:
        # video largo: bajar solo 2 minutos desde el punto indicado
        from yt_dlp.utils import download_range_func
        a = max(0, float(start))
        opts["download_ranges"] = download_range_func(None, [(a, a + 120)])
        opts["force_keyframes_at_cuts"] = True
        _job(jid, msg=f"Video largo: bajando 2 minutos desde {engine.fmt_time(a)}…")
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    src = next((os.path.join(RAW_DIR, f) for f in os.listdir(RAW_DIR)
                if f.startswith(rid + "_src.")), None)
    if not src:
        raise RuntimeError("No se pudo bajar el video.")
    _job(jid, msg="Preparando…", progress=92)
    _normalize(src, os.path.join(RAW_DIR, rid + ".mp4"))
    os.remove(src)


def _normalize(src, out):
    """Cualquier video/GIF -> mp4 h264 30fps (max 720p) que el navegador puede mostrar."""
    info = engine.probe(src)
    args = [engine.FFMPEG, "-y", "-i", src]
    if not info["audio"]:   # GIF / video mudo: pista de silencio para que todo sea igual
        args += ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-shortest"]
    args += ["-vf", "fps=30,scale='min(720,iw)':-2:flags=lanczos,format=yuv420p",
             "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
             "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart", out]
    engine.run(args)


def save_upload(stream, fname):
    _ensure_dirs()
    rid = "u" + uuid.uuid4().hex[:13]
    ext = os.path.splitext(fname)[1].lower() or ".mp4"
    tmp = os.path.join(RAW_DIR, rid + "_src" + ext)
    with open(tmp, "wb") as f:
        while True:
            chunk = stream.read(8 << 20)
            if not chunk:
                break
            f.write(chunk)
    out = os.path.join(RAW_DIR, rid + ".mp4")
    _normalize(tmp, out)
    os.remove(tmp)
    info = engine.probe(out)
    return {"raw": rid, "dur": round(info["duration"], 2), "audio": info["audio"],
            "title": os.path.splitext(fname)[0][:60]}


def raw_path(rid):
    if not re.fullmatch(r"[a-z0-9]{8,20}", rid or ""):
        return None
    p = os.path.join(RAW_DIR, rid + ".mp4")
    return p if os.path.exists(p) else None


def save_reaction(raw, start, end, emotion, title="", source="", url="", risk=None):
    """Recorta [start, end] del video bajado y lo guarda en la biblioteca."""
    src = raw_path(raw)
    if not src:
        raise ValueError("El video ya no está; vuelve a bajarlo.")
    if emotion not in EMOTIONS:
        raise ValueError("Elige una emoción.")
    start, end = max(0.0, float(start)), float(end)
    if end - start < 0.4:
        raise ValueError("La reacción debe durar al menos medio segundo.")
    end = min(end, start + 12)
    rid = uuid.uuid4().hex[:10]
    rel = f"clips/{rid}.mp4"
    engine.run([engine.FFMPEG, "-y", "-ss", f"{start:.3f}", "-i", src, "-t", f"{end - start:.3f}",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-movflags", "+faststart",
                os.path.join(REACT_DIR, rel)])
    info = engine.probe(os.path.join(REACT_DIR, rel))
    source = source or "enlace"
    it = {"id": rid, "file": rel, "emotion": emotion, "title": (title or "Reacción")[:60],
          "source": source, "url": url or "", "dur": round(info["duration"], 2),
          "audio": info["audio"] and _has_sound(os.path.join(REACT_DIR, rel)),
          "risk": (source not in SAFE_SOURCES) if risk is None else bool(risk),
          "added": time.strftime("%Y-%m-%d %H:%M")}
    it["thumb"] = _make_thumb(os.path.join(REACT_DIR, rel), rid)
    items = load_library()
    items.append(it)
    save_library(items)
    return it


def _has_sound(path):
    """True si la pista de audio no es silencio (los GIF llevan una pista vacia)."""
    try:
        r = engine.run([engine.FFMPEG, "-i", path, "-af", "volumedetect", "-vn", "-f", "null", "-"])
        m = re.search(r"max_volume:\s*(-?[\d.]+|-inf)", r.stderr)
        return bool(m) and m.group(1) != "-inf" and float(m.group(1)) > -50
    except Exception:  # noqa: BLE001
        return False


def clean_raw(max_age_days=3):
    """Borra videos bajados para recortar que ya no se usan."""
    if not os.path.isdir(RAW_DIR):
        return
    lim = time.time() - max_age_days * 86400
    for f in os.listdir(RAW_DIR):
        p = os.path.join(RAW_DIR, f)
        try:
            if os.path.getmtime(p) < lim:
                os.remove(p)
        except OSError:
            pass


# ============================================================== elegir momentos en un clip
_EMO_PHRASES = {emo: [norm(w) for w in d["words"]] for emo, d in EMOTIONS.items()}


def detect_emotion(words, i):
    """Emocion que dispara la palabra i (mira frases de hasta 4 palabras)."""
    for n in (4, 3, 2, 1):
        if i + n > len(words):
            continue
        phrase = " ".join(bare(w["w"]) for w in words[i:i + n])
        for emo, phrases in _EMO_PHRASES.items():
            for p in phrases:
                if p.count(" ") + 1 != n:
                    continue
                if phrase == p or (n == 1 and len(p) >= 5 and phrase.startswith(p[:6])):
                    return emo
    w = bare(words[i]["w"])
    if re.fullmatch(r"(ja){2,}j?a?", w):
        return "risa"
    return None


def _sentence_end(words, i, limit=3.0):
    """Tiempo donde termina la frase que contiene la palabra i (o una pausa)."""
    t0 = words[i]["s"]
    for k in range(i, len(words)):
        w = words[k]
        if w["e"] - t0 > limit:
            return words[k - 1]["e"] if k > i else w["e"]
        if w["w"].rstrip().endswith((".", "?", "!", "…")):
            return w["e"]
        if k + 1 < len(words) and words[k + 1]["s"] - w["e"] > 0.35:
            return w["e"]
    return words[-1]["e"]


def plan(clip, new_words, total_dur, s, busy=(), log=print):
    """Devuelve [(item, t0, t1, emocion)] para el clip. `busy` = tramos ocupados (B-roll)."""
    if not s.get("reacts"):
        return []
    items = load_library()
    if not items:
        return []
    by_emo = {}
    for it in items:
        if os.path.exists(item_path(it)):
            by_emo.setdefault(it["emotion"], []).append(it)
    if not by_emo:
        return []
    secs = float(s.get("react_secs") or 1.6)
    rng = random.Random(f"{clip.get('name')}|{clip.get('start')}|{s.get('react_seed', 0)}")
    used, out = set(), []

    # 1) reacciones elegidas a mano en el editor
    pins = s.get("react_pins") or []
    if pins:
        by_id = {it["id"]: it for it in items}
        for p in pins:
            it = by_id.get(p.get("id"))
            if not it or not os.path.exists(item_path(it)):
                continue
            t0 = max(0.0, min(float(p.get("t", 0)), total_dur - 0.5))
            d = min(float(p.get("secs") or secs), it["dur"] or secs, total_dur - t0)
            out.append((it, t0, t0 + d, it["emotion"]))
        return sorted(out, key=lambda x: x[1])

    # 2) automaticas: donde una frase pide reaccion
    max_n = int(s.get("react_max") or 2)
    gap = 6.0
    cands = []
    for i in range(len(new_words)):
        emo = detect_emotion(new_words, i)
        if emo:
            cands.append((emo, _sentence_end(new_words, i)))
    # respaldo: si nada encaja con la biblioteca, una reaccion despues del gancho
    n_real = len(cands)
    if new_words and total_dur > 12:
        k = next((j for j, w in enumerate(new_words) if w["s"] > total_dur * 0.3), None)
        if k is not None:
            fb = "sorpresa" if by_emo.get("sorpresa") else max(by_emo, key=lambda e: len(by_emo[e]))
            cands.append((fb, _sentence_end(new_words, k)))
    for ci, (emo, t0) in enumerate(cands):
        if ci >= n_real and out:
            break   # el respaldo solo cuenta si no se puso ninguna
        if len(out) >= max_n:
            break
        pool = by_emo.get(emo) or []
        pool = [it for it in pool if it["id"] not in used]
        if not pool:
            continue
        t0 = t0 + 0.05
        if t0 < 2.0 or t0 + 0.8 > total_dur - 0.5:
            continue
        if any(abs(t0 - o[1]) < gap for o in out):
            continue
        if any(a - 0.5 < t0 < b + 0.5 for a, b in busy):
            continue
        it = rng.choice(pool)
        d = min(secs, it["dur"] or secs, total_dur - 0.4 - t0)
        if d < 0.6:
            continue
        used.add(it["id"])
        out.append((it, t0, t0 + d, emo))
    out.sort(key=lambda x: x[1])
    if out:
        log("  Reacciones: " + ", ".join(f"{EMOTIONS[e]['name']} en {a:.1f}s" for _, a, _, e in out))
    return out


# ============================================================== audio
def mix_audio(cut, rplan, s, work, name):
    """Mezcla el sonido de las reacciones en el clip cortado."""
    sounds = [(it, a, b) for it, a, b, _ in rplan if it.get("audio")]
    if not sounds:
        return cut
    style = s.get("react_style") or "corte"
    vol = float(s.get("react_vol", 1.0))
    rvol = vol if style == "corte" else vol * 0.6
    args = [engine.FFMPEG, "-y", "-i", cut]
    for it, a, b in sounds:
        args += ["-i", item_path(it)]
    parts, labels = [], []
    for k, (it, a, b) in enumerate(sounds, start=1):
        d = b - a
        parts.append(f"[{k}:a]atrim=0:{d:.3f},asetpts=N/SR/TB,aresample=48000,"
                     f"afade=t=out:st={max(0, d - 0.15):.3f}:d=0.15,volume={rvol:.2f},"
                     f"adelay={int(a * 1000)}:all=1[r{k}]")
        labels.append(f"[r{k}]")
    if style == "corte":   # bajar la voz original mientras suena la reaccion
        cond = "+".join(f"between(t,{a:.3f},{b:.3f})" for _, a, b in sounds)
        parts.append(f"[0:a]volume='if({cond},0.25,1)':eval=frame[bg]")
    else:
        parts.append("[0:a]anull[bg]")
    parts.append(f"[bg]{''.join(labels)}amix=inputs={len(labels) + 1}:duration=first:"
                 f"normalize=0,alimiter=limit=0.95[a]")
    out = os.path.join(work, f"{name}_cutreact.mp4")
    args += ["-filter_complex", ";".join(parts), "-map", "0:v", "-map", "[a]",
             "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out]
    engine.run(args)
    return out


# ============================================================== imagen
def _cover(img, W, H):
    h, w = img.shape[:2]
    sc = max(W / w, H / h)
    nw, nh = max(W, int(round(w * sc))), max(H, int(round(h * sc)))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if sc < 1 else cv2.INTER_LINEAR)
    x0, y0 = (nw - W) // 2, (nh - H) // 2
    return r[y0:y0 + H, x0:x0 + W]


class ReactSource:
    """Entrega frames de una reaccion entre t0 y t1 (tiempo del clip)."""

    def __init__(self, item, t0, t1, fps):
        self.item, self.t0, self.t1, self.fps = item, t0, t1, fps
        self.cap = cv2.VideoCapture(item_path(item))
        self.ok = self.cap.isOpened()
        self.step = (self.cap.get(cv2.CAP_PROP_FPS) or 30) / fps
        self.pos, self.last = 1.0, None

    def frame(self):
        self.pos += self.step
        while self.pos >= 1:
            ok, fr = self.cap.read()
            if not ok:
                break
            self.last = fr
            self.pos -= 1
        return self.last

    def close(self):
        self.cap.release()


def _rounded_mask(w, h, r):
    m = np.zeros((h, w), np.uint8)
    cv2.rectangle(m, (r, 0), (w - r, h), 255, -1)
    cv2.rectangle(m, (0, r), (w, h - r), 255, -1)
    for cx, cy in ((r, r), (w - r - 1, r), (r, h - r - 1), (w - r - 1, h - r - 1)):
        cv2.circle(m, (cx, cy), r, 255, -1)
    return m


_MASKS = {}


def _face_center_y(img):
    """Altura (px) del centro de la cara mas grande, o el centro de la imagen."""
    H, W = img.shape[:2]
    sc = 360 / W
    try:
        faces = engine.detect_faces(cv2.resize(img, (360, int(H * sc))))
    except Exception:  # noqa: BLE001
        faces = []
    if len(faces) == 0:
        return H // 2
    f = max(faces, key=lambda f: f[2] * f[3])
    return int((f[1] + f[3] / 2) / sc)


def apply(img, sources, t, style, OW, OH):
    for src in sources:
        if not (src.ok and src.t0 <= t < src.t1):
            continue
        fr = src.frame()
        if fr is None:
            return img
        k = t - src.t0
        a = min(1.0, k / 0.08, (src.t1 - t) / 0.12)
        if style == "ventana":
            bw = int(OW * (0.46 if OH > OW else 0.30))
            bh = int(bw * 1.2)
            pop = min(1.0, 0.85 + k / 0.12 * 0.15)       # entra con un pequeno "pop"
            bw2, bh2 = max(8, int(bw * pop)), max(8, int(bh * pop))
            box = _cover(fr, bw2, bh2)
            m = int(OW * 0.04)
            x = OW - bw - m + (bw - bw2) // 2
            y = int(OH * (0.27 if OH > OW else 0.12)) + (bh - bh2) // 2
            border = max(4, OW // 180)
            key = (bw2, bh2)
            if key not in _MASKS:
                _MASKS[key] = _rounded_mask(bw2 + 2 * border, bh2 + 2 * border, OW // 30)
            mask = (_MASKS[key].astype(np.float32) / 255.0 * a)[..., None]
            x0, y0 = x - border, y - border
            x1, y1 = x0 + bw2 + 2 * border, y0 + bh2 + 2 * border
            if x0 < 0 or y0 < 0 or x1 > OW or y1 > OH:
                return img
            patch = np.full((bh2 + 2 * border, bw2 + 2 * border, 3), 255, np.uint8)
            patch[border:border + bh2, border:border + bw2] = box
            roi = img[y0:y1, x0:x1].astype(np.float32)
            img[y0:y1, x0:x1] = (patch * mask + roi * (1 - mask)).astype(np.uint8)
            return img
        if style == "dividida":
            if OH > OW:   # arriba quien habla (centrado en su cara), abajo la reaccion
                if getattr(src, "face_y", None) is None:
                    src.face_y = _face_center_y(img)
                hh = OH // 2
                y0 = int(min(max(0, src.face_y - hh * 0.45), OH - hh))
                top = img[y0:y0 + hh]
                bot = _cover(fr, OW, OH - OH // 2)
                out = np.vstack([top, bot])
                cv2.line(out, (0, OH // 2), (OW, OH // 2), (255, 255, 255), max(3, OW // 270))
            else:         # izquierda quien habla, derecha la reaccion
                left = _cover(img, OW // 2, OH)
                right = _cover(fr, OW - OW // 2, OH)
                out = np.hstack([left, right])
                cv2.line(out, (OW // 2, 0), (OW // 2, OH), (255, 255, 255), max(3, OH // 270))
            return out if a >= 1 else cv2.addWeighted(out, a, img, 1 - a, 0)
        # corte completo con un pequeno zoom de entrada
        z = 1.0 + 0.06 * max(0.0, 1 - k / 0.25)
        full = _cover(fr, int(OW * z), int(OH * z))
        if z > 1:
            dx, dy = (full.shape[1] - OW) // 2, (full.shape[0] - OH) // 2
            full = full[dy:dy + OH, dx:dx + OW]
        return full.copy() if a >= 1 else cv2.addWeighted(full, a, img, 1 - a, 0)
    return img
