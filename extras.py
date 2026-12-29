"""Master Clip 2.1 - funciones extra (todo gratis y local):
  - B-roll automatico (tu carpeta de fotos/videos y, opcional, Pexels gratis)
  - Voz en off con IA local (Piper)
  - Plantillas de marca guardadas
  - Kit de publicacion para TikTok, Instagram, YouTube y Facebook
  - Instalar/activar la IA local (Ollama) desde la app
  - Buscar e instalar actualizaciones
"""
import json
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import urllib.parse
import urllib.request
import wave
import zipfile

import numpy as np
import cv2

import engine
from engine import DATA_DIR, IS_MAC, IS_WIN, NO_WINDOW, bare, norm

VERSION = "4.0.0"
REPO = "maldonadokramel-png/master-clip"
UA = {"User-Agent": "MasterClip/" + VERSION}


def _get_json(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _download(url, path, progress=lambda f: None, cancelled=lambda: False, headers=None):
    """Descarga a un archivo temporal y lo renombra al terminar."""
    tmp = path + ".part"
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=60) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        while True:
            if cancelled():
                f.close()
                os.remove(tmp)
                raise engine.Cancelled()
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
            done += len(chunk)
            if total:
                progress(done / total)
    os.replace(tmp, path)
    return path


# ============================================================== B-roll
VIDEO_EXT = (".mp4", ".mov", ".m4v", ".mkv", ".webm", ".avi")
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
BROLL_CACHE = os.path.join(DATA_DIR, "broll_cache")
DEFAULT_BROLL = os.path.join(DATA_DIR, "broll")


def _tokens(name):
    return [t for t in re.split(r"[^a-z0-9]+", norm(name)) if len(t) >= 3]


def _stem(word):
    return word[:5] if len(word) > 5 else word


def local_broll_index(folder):
    """{archivo: [palabras del nombre]} de la carpeta de B-roll (y subcarpetas)."""
    out = {}
    if not folder or not os.path.isdir(folder):
        return out
    for root, _, files in os.walk(folder):
        for f in files:
            if f.lower().endswith(VIDEO_EXT + IMAGE_EXT):
                rel = os.path.relpath(os.path.join(root, f), folder)
                out[os.path.join(root, f)] = _tokens(os.path.splitext(rel)[0])
    return out


def local_match(index, keyword, used):
    st = _stem(keyword)
    for path, toks in index.items():
        if path not in used and any(t.startswith(st) for t in toks):
            return path
    return None


def pexels_video(keyword, key, portrait, log, cancelled):
    """Busca y descarga (con cache) un video de Pexels para la palabra."""
    os.makedirs(BROLL_CACHE, exist_ok=True)
    q = urllib.parse.urlencode({"query": keyword, "per_page": 6, "locale": "es-ES",
                                "orientation": "portrait" if portrait else "landscape",
                                "size": "medium"})
    try:
        data = _get_json("https://api.pexels.com/videos/search?" + q,
                         {"Authorization": key.strip()})
    except Exception as e:  # noqa: BLE001
        log(f"  B-roll: Pexels no respondió ({str(e)[:60]})")
        return None
    for v in data.get("videos", []):
        if not 2.5 <= (v.get("duration") or 0) <= 60:
            continue
        files = [f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                 and (f.get("width") or 0) >= 540]
        if not files:
            continue
        f = min(files, key=lambda f: abs(min(f["width"], f["height"]) - 1080))
        path = os.path.join(BROLL_CACHE, f"pexels_{v['id']}.mp4")
        if not os.path.exists(path):
            try:
                _download(f["link"], path, cancelled=cancelled)
            except engine.Cancelled:
                raise
            except Exception as e:  # noqa: BLE001
                log(f"  B-roll: no se pudo descargar ({str(e)[:60]})")
                continue
        return path
    return None


def plan_broll(clip, new_words, total_dur, s, OW, OH, log, cancelled):
    """Elige en que momentos poner B-roll y con que archivo.
    Devuelve [(ruta, t0, t1, palabra)]."""
    if not s.get("broll"):
        return []
    brand = engine.load_brand()
    folder, key = brand.get("broll_dir") or DEFAULT_BROLL, brand.get("pexels_key", "")
    index = local_broll_index(folder)
    if not index and not key:
        return []
    kws = [k for k in (clip.get("keywords") or []) if len(k) >= 3 and not k.isdigit()]
    if not kws:
        return []
    dur, gap, max_n = 2.6, 6.5, max(1, min(4, int(total_dur // 14)))
    plan, used, last = [], set(), -99.0
    tried = set()
    for w in new_words:
        if len(plan) >= max_n:
            break
        b = bare(w["w"])
        k = next((k for k in kws if b == k or (len(b) > 4 and b.startswith(_stem(k)))), None)
        if not k or k in tried:
            continue
        t0 = w["s"]
        if t0 < 2.5 or t0 - last < gap or t0 + dur > total_dur - 0.6:
            continue
        tried.add(k)
        path = local_match(index, k, used) if index else None
        if not path and key:
            if cancelled():
                raise engine.Cancelled()
            path = pexels_video(k, key, OH > OW, log, cancelled)
        if path:
            used.add(path)
            plan.append((path, t0, t0 + dur, k))
            last = t0
    if plan:
        log(f"  B-roll: {', '.join(p[3] for p in plan)}")
    return plan


def _cover(img, OW, OH, zoom=1.0):
    h, w = img.shape[:2]
    s = max(OW / w, OH / h) * zoom
    nw, nh = max(OW, int(round(w * s))), max(OH, int(round(h * s)))
    r = cv2.resize(img, (nw, nh), interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_LINEAR)
    x0, y0 = (nw - OW) // 2, (nh - OH) // 2
    return r[y0:y0 + OH, x0:x0 + OW]


class BrollSource:
    """Entrega un frame (BGR, OW x OH) del B-roll para cada instante."""

    def __init__(self, path, t0, t1, OW, OH, fps):
        self.t0, self.t1, self.OW, self.OH, self.fps = t0, t1, OW, OH, fps
        self.cap, self.img, self.last = None, None, None
        if path.lower().endswith(IMAGE_EXT):
            data = np.fromfile(path, dtype=np.uint8)
            self.img = cv2.imdecode(data, cv2.IMREAD_COLOR)
        else:
            self.cap = cv2.VideoCapture(path)
            src_fps = self.cap.get(cv2.CAP_PROP_FPS) or 30
            self.step = src_fps / fps
            self.pos = 0.0
            n = self.cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            # empezar un poco despues del inicio si el video es largo
            if n > src_fps * 8:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, int(src_fps * 1.5))
        self.ok = self.img is not None or (self.cap is not None and self.cap.isOpened())

    def frame(self, t):
        if self.img is not None:  # foto: zoom lento (Ken Burns)
            k = (t - self.t0) / max(0.1, self.t1 - self.t0)
            return _cover(self.img, self.OW, self.OH, 1.0 + 0.08 * k)
        # video: avanzar al ritmo de salida
        self.pos += self.step
        while self.pos >= 1:
            ok, fr = self.cap.read()
            if not ok:
                self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, fr = self.cap.read()
                if not ok:
                    break
            self.last = fr
            self.pos -= 1
        return None if self.last is None else _cover(self.last, self.OW, self.OH)

    def close(self):
        if self.cap is not None:
            self.cap.release()


def apply_broll(img, sources, t):
    for src in sources:
        if src.ok and src.t0 <= t < src.t1:
            fr = src.frame(t)
            if fr is None:
                return img
            a = min(1.0, (t - src.t0) / 0.18, (src.t1 - t) / 0.18)
            if a >= 1:
                return fr.copy()
            return cv2.addWeighted(fr, a, img, 1 - a, 0)
    return img


# ============================================================== voz en off (Piper)
VOICES = {
    "es_MX-claude-high": "Español (México) · voz 1",
    "es_MX-ald-medium": "Español (México) · voz 2",
    "es_ES-davefx-medium": "Español (España) · voz 1",
    "es_ES-sharvard-medium": "Español (España) · voz 2",
    "es_AR-daniela-high": "Español (Argentina)",
    "en_US-lessac-medium": "English (US)",
    "pt_BR-faber-medium": "Português (Brasil)",
}
VOICES_DIR = os.path.join(DATA_DIR, "voces")
_VOICE_CACHE = {}


def voice_files(vid):
    return (os.path.join(VOICES_DIR, vid + ".onnx"), os.path.join(VOICES_DIR, vid + ".onnx.json"))


def ensure_voice(vid, log=lambda m: None, cancelled=lambda: False):
    if vid not in VOICES:
        vid = next(iter(VOICES))
    lang, name, q = vid.split("-")
    os.makedirs(VOICES_DIR, exist_ok=True)
    for path, ext in zip(voice_files(vid), (".onnx", ".onnx.json")):
        if not os.path.exists(path):
            if ext == ".onnx":
                log(f"Descargando la voz «{VOICES[vid]}» (solo la primera vez, ~60 MB)...")
            url = (f"https://huggingface.co/rhasspy/piper-voices/resolve/main/"
                   f"{lang.split('_')[0]}/{lang}/{name}/{q}/{vid}{ext}?download=true")
            _download(url, path, cancelled=cancelled)
    return vid


def synthesize(text, vid, out_wav, speed=1.0, log=lambda m: None, cancelled=lambda: False):
    """Texto -> WAV con voz neural local. Devuelve la duracion en segundos."""
    from piper_tts import PiperVoice, SynthesisConfig
    vid = ensure_voice(vid, log, cancelled)
    if vid not in _VOICE_CACHE:
        import piper_tts
        espeak = os.path.join(os.path.dirname(piper_tts.__file__), "espeak-ng-data")
        _VOICE_CACHE[vid] = PiperVoice.load(voice_files(vid)[0], espeak_data_dir=espeak)
    with wave.open(out_wav, "wb") as wf:
        _VOICE_CACHE[vid].synthesize_wav(
            text, wf, syn_config=SynthesisConfig(length_scale=1.0 / max(0.6, speed)))
    with wave.open(out_wav, "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def add_voiceover(cut, text, s, work, name, log, cancelled):
    """Mezcla la voz en off al inicio del clip, bajando el audio original."""
    vo = os.path.join(work, f"{name}_vo.wav")
    log("Generando voz en off...")
    d = synthesize(text, s.get("vo_voice") or next(iter(VOICES)), vo,
                   float(s.get("vo_speed") or 1.0), log, cancelled)
    out = os.path.join(work, f"{name}_cutvo.mp4")
    duck = d + 0.5
    engine.run([engine.FFMPEG, "-y", "-i", cut, "-i", vo, "-filter_complex",
                f"[1:a]aresample=48000,adelay=150:all=1,volume=1.5[vo];"
                f"[0:a]volume='if(lt(t,{duck:.2f}),0.15,1)':eval=frame[bg];"
                f"[bg][vo]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                "-ar", "48000", out])
    return out, d


# ============================================================== plantillas de marca
TEMPLATES_DIR = os.path.join(DATA_DIR, "plantillas")


def _tpl_id(name):
    return re.sub(r"[^\w\- ]+", "", name, flags=re.UNICODE).strip()[:40] or "plantilla"


def list_templates():
    out = []
    if os.path.isdir(TEMPLATES_DIR):
        for f in sorted(os.listdir(TEMPLATES_DIR)):
            if f.endswith(".json"):
                try:
                    with open(os.path.join(TEMPLATES_DIR, f), encoding="utf-8") as fh:
                        t = json.load(fh)
                    out.append({"name": t.get("name", f[:-5]), "id": f[:-5],
                                "brand_color": t.get("brand", {}).get("brand_color"),
                                "style": t.get("brand", {}).get("style"),
                                "has_logo": bool(t.get("logo"))})
                except (OSError, ValueError):
                    pass
    return out


def save_template(name):
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    tid = _tpl_id(name)
    brand = {k: v for k, v in engine.DEFAULTS.items() if k != "vo_text"}
    brand.update({k: v for k, v in engine.load_brand().items()
                  if k in engine.DEFAULTS and k != "vo_text"})
    logo = None
    lp = engine.logo_path()
    if lp:
        logo = tid + "_logo" + os.path.splitext(lp)[1]
        shutil.copyfile(lp, os.path.join(TEMPLATES_DIR, logo))
    with open(os.path.join(TEMPLATES_DIR, tid + ".json"), "w", encoding="utf-8") as f:
        json.dump({"name": name.strip()[:40], "brand": brand, "logo": logo}, f,
                  ensure_ascii=False, indent=1)
    return tid


def apply_template(tid):
    path = os.path.join(TEMPLATES_DIR, os.path.basename(tid) + ".json")
    with open(path, encoding="utf-8") as f:
        t = json.load(f)
    b = engine.load_brand()
    for k in list(b):
        if k in engine.DEFAULTS:
            b.pop(k)
    b.update(t.get("brand", {}))
    b["template"] = t.get("name")
    engine.save_brand(b)
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        try:
            os.remove(os.path.join(DATA_DIR, "logo" + ext))
        except OSError:
            pass
    if t.get("logo") and os.path.exists(os.path.join(TEMPLATES_DIR, t["logo"])):
        shutil.copyfile(os.path.join(TEMPLATES_DIR, t["logo"]),
                        os.path.join(DATA_DIR, "logo" + os.path.splitext(t["logo"])[1]))


def delete_template(tid):
    path = os.path.join(TEMPLATES_DIR, os.path.basename(tid) + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            logo = json.load(f).get("logo")
        if logo:
            os.remove(os.path.join(TEMPLATES_DIR, logo))
    except (OSError, ValueError):
        pass
    try:
        os.remove(path)
    except OSError:
        pass


# ============================================================== kit de publicacion
UPLOAD_URLS = {
    "tiktok": "https://www.tiktok.com/tiktokstudio/upload",
    "instagram": "https://www.instagram.com/",
    "youtube": "https://studio.youtube.com/",
    "facebook": "https://www.facebook.com/reels/create",
}


def platform_texts(clip):
    title = (clip.get("title") or "").strip()
    foot = (engine.load_brand().get("footer") or "").strip()
    desc = (clip.get("description") or "").strip()
    if desc == title:
        desc = ""
    tags = [t for t in (clip.get("hashtags") or []) if t]
    body = "\n\n".join(x for x in (title, desc) if x)
    yt_title = title if len(title) <= 95 else title[:92].rsplit(" ", 1)[0] + "..."
    if foot:
        body += "\n\n" + foot
    return {
        "tiktok": (body + "\n\n" + " ".join(tags + ["#fyp", "#parati"])).strip()[:2200],
        "instagram": (body + "\n.\n.\n" + " ".join(tags + ["#reels"])).strip()[:2200],
        "youtube": f"TÍTULO:\n{yt_title} #Shorts\n\nDESCRIPCIÓN:\n{body}\n\n" + " ".join(tags),
        "facebook": (body + "\n\n" + " ".join(tags[:5])).strip(),
    }


def build_kit(project, folder, only=None):
    """ZIP con cada clip, su miniatura y los textos para cada red social."""
    name = re.sub(r"[^\w\- ]+", "", project.get("title") or "clips",
                  flags=re.UNICODE).strip()[:40] or "clips"
    zpath = os.path.join(folder, f"Kit_redes_{name.replace(' ', '_')}.zip")
    labels = {"tiktok": "TIKTOK", "instagram": "INSTAGRAM (Reels)",
              "youtube": "YOUTUBE SHORTS", "facebook": "FACEBOOK (Reels)"}
    # primero los pedidos a mano (en su orden), luego por puntos
    clips = sorted((c for c in project.get("clips", []) if not only or c["name"] in only), key=lambda c: (not c.get("kind"), -c.get("score", 0)))
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_STORED) as z:
        resumen = []
        for i, c in enumerate(clips, 1):
            base = f"{i:02d}_{c['name']}" if c.get("kind") else f"{i:02d}_{c.get('score', 0)}pts_{c['name']}"
            for f in (c.get("file"), c.get("thumb"), c.get("cover_file")):
                if f and os.path.exists(os.path.join(folder, f)):
                    z.write(os.path.join(folder, f), f"{base}/{f}")
            txt = platform_texts(c)
            body = "\n\n".join(f"===== {labels[k]} =====\n{v}" for k, v in txt.items())
            z.writestr(f"{base}/publicar.txt", body + "\n")
            pts = "a pedido" if c.get("kind") else f"{c.get('score', 0)} pts"
            resumen.append(f"{i:02d}. [{pts}] {c.get('title', '')}")
        z.writestr("LEEME.txt",
                   "Kit de publicación de Master Clip\n\nPublica primero los de más puntos.\n"
                   "Cada carpeta tiene el video, la miniatura y el texto listo para cada red.\n\n"
                   + "\n".join(resumen) + "\n")
    return zpath


# ============================================================== IA local (Ollama)
AI_STATE = {"status": "idle", "progress": 0, "msg": ""}


MODELS = {"qwen2.5:3b": "Ligero · 1,9 GB · cualquier PC",
          "qwen2.5:7b": "Bueno · 4,7 GB · tarjeta de 6 GB",
          "qwen3:8b": "Muy bueno · 5,2 GB · tarjeta de 8 GB",
          "qwen3:14b": "El mejor · 9,3 GB · tarjeta de 12 GB o más"}


def hardware():
    """Que PC es y que le conviene."""
    import multiprocessing
    vram, card = 0, ""
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True,
                           creationflags=NO_WINDOW, timeout=6)
        if r.returncode == 0 and r.stdout.strip():
            card, mem = r.stdout.strip().splitlines()[0].rsplit(",", 1)
            vram = round(float(mem) / 1024, 1)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    enc = engine.video_encoder()
    enc = enc[enc.index("-c:v") + 1] if "-c:v" in enc else str(enc[0])
    names = {"h264_nvenc": "tarjeta NVIDIA", "h264_amf": "tarjeta AMD", "h264_qsv": "Intel",
             "h264_videotoolbox": "Mac", "libx264": "procesador"}
    fast = engine.gpu_available() or engine.mlx_available()
    return {"cpu": multiprocessing.cpu_count(), "card": card.strip(), "vram": vram,
            "encoder": names.get(enc, enc), "fast": fast,
            "whisper": "medium" if fast else "small",
            "model": "qwen3:14b" if vram >= 11.5 else "qwen3:8b" if vram >= 7.5
            else recommended_model()}


def recommended_model():
    if engine.gpu_available() or (IS_MAC and platform.machine() == "arm64"):
        return "qwen2.5:7b"
    return "qwen2.5:3b"  # PC sin tarjeta NVIDIA o Mac Intel: modelo ligero


def ollama_exe():
    if IS_WIN:
        p = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Ollama", "ollama.exe")
        return p if os.path.isfile(p) else shutil.which("ollama")
    if IS_MAC:
        for p in ("/Applications/Ollama.app", os.path.expanduser("~/Applications/Ollama.app")):
            if os.path.isdir(p):
                return p
    return shutil.which("ollama")


def ai_status():
    model = engine.ollama_model()
    return {"installed": bool(ollama_exe()) or model is not None,
            "running": _ollama_running(), "model": model,
            "recommended": recommended_model(), "models": MODELS, **AI_STATE}


def _ollama_running():
    try:
        with urllib.request.urlopen(engine.OLLAMA + "/api/tags", timeout=1.5):
            return True
    except Exception:  # noqa: BLE001
        return False


def start_ollama():
    exe = ollama_exe()
    if not exe or _ollama_running():
        return
    try:
        if IS_MAC and exe.endswith(".app"):
            subprocess.Popen(["open", "-a", exe])
        else:
            subprocess.Popen([exe, "serve"], creationflags=NO_WINDOW,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def _set(**k):
    AI_STATE.update(k)


def install_ollama():
    """Windows: descarga y abre el instalador oficial. Mac: descarga la app."""
    def work():
        try:
            if IS_WIN:
                _set(status="downloading", progress=0, msg="Descargando Ollama...")
                path = os.path.join(os.environ.get("TEMP", DATA_DIR), "OllamaSetup.exe")
                _download("https://ollama.com/download/OllamaSetup.exe", path,
                          lambda f: _set(progress=round(100 * f)))
                _set(status="installing", msg="Sigue los pasos del instalador de Ollama.")
                subprocess.Popen([path])
            elif IS_MAC:
                _set(status="downloading", progress=0, msg="Descargando Ollama...")
                dl = os.path.join(os.path.expanduser("~/Downloads"), "Ollama-darwin.zip")
                _download("https://ollama.com/download/Ollama-darwin.zip", dl,
                          lambda f: _set(progress=round(100 * f)))
                subprocess.run(["ditto", "-x", "-k", dl, "/Applications"], check=True)
                subprocess.Popen(["open", "-a", "/Applications/Ollama.app"])
                _set(status="installing", msg="Ollama se está abriendo.")
            else:
                _set(status="error", msg="Instala Ollama desde ollama.com")
                return
            for _ in range(600):  # esperar a que arranque (10 min)
                if _ollama_running():
                    _set(status="installed", msg="Ollama listo. Falta descargar el modelo.")
                    return
                time.sleep(1)
        except Exception as e:  # noqa: BLE001
            _set(status="error", msg="No se pudo instalar Ollama: " + str(e)[:120])
    threading.Thread(target=work, daemon=True).start()


def pull_model(model=None):
    model = model or recommended_model()

    def work():
        try:
            start_ollama()
            for _ in range(30):
                if _ollama_running():
                    break
                time.sleep(1)
            _set(status="pulling", progress=0, msg=f"Descargando el modelo {model}...")
            req = urllib.request.Request(engine.OLLAMA + "/api/pull",
                                         data=json.dumps({"model": model}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=3600) as r:
                for line in r:
                    try:
                        d = json.loads(line)
                    except ValueError:
                        continue
                    if d.get("error"):
                        raise RuntimeError(d["error"])
                    if d.get("total"):
                        _set(progress=round(100 * d.get("completed", 0) / d["total"]),
                             msg=f"Descargando el modelo {model}...")
            _set(status="ready", progress=100, msg=f"IA lista: {model}")
        except Exception as e:  # noqa: BLE001
            _set(status="error", msg="No se pudo descargar el modelo: " + str(e)[:120])
    threading.Thread(target=work, daemon=True).start()


# ============================================================== actualizaciones
UPDATE = {"checked": 0, "info": None, "status": "idle", "progress": 0, "path": None, "msg": ""}


def _vtuple(v):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:3]) or (0,)


def asset_name():
    if IS_WIN:
        return "MasterClipSetup.exe"
    if IS_MAC:
        return ("MasterClip-Mac-arm64.dmg" if platform.machine() == "arm64"
                else "MasterClip-Mac-x86_64.dmg")
    return None


def check_update(force=False):
    if not force and time.time() - UPDATE["checked"] < 3600 and UPDATE["info"]:
        return UPDATE["info"]
    info = {"current": VERSION, "latest": VERSION, "newer": False}
    try:
        rel = _get_json(f"https://api.github.com/repos/{REPO}/releases/latest", timeout=8)
        latest = rel.get("tag_name", "").lstrip("v")
        asset = next((a for a in rel.get("assets", []) if a["name"] == asset_name()), None)
        info.update(latest=latest or VERSION,
                    newer=bool(asset) and _vtuple(latest) > _vtuple(VERSION),
                    notes=(rel.get("body") or "")[:1500],
                    url=asset["browser_download_url"] if asset else None,
                    size=asset["size"] if asset else 0)
    except Exception as e:  # noqa: BLE001
        info["error"] = str(e)[:100]
    UPDATE.update(checked=time.time(), info=info)
    return info


def download_update():
    info = check_update()
    if not info.get("newer") or UPDATE["status"] == "downloading":
        return

    def work():
        try:
            UPDATE.update(status="downloading", progress=0, msg="")
            dest = os.path.join(os.path.expanduser("~"), "Downloads", asset_name())
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            _download(info["url"], dest, lambda f: UPDATE.update(progress=round(100 * f)))
            UPDATE.update(status="ready", progress=100, path=dest)
        except Exception as e:  # noqa: BLE001
            UPDATE.update(status="error", msg=str(e)[:150])
    threading.Thread(target=work, daemon=True).start()


def install_update():
    """Abre el instalador descargado. Devuelve True si hay que cerrar la app."""
    p = UPDATE.get("path")
    if UPDATE["status"] != "ready" or not p or not os.path.exists(p):
        return False
    if IS_WIN:
        subprocess.Popen([p])
    elif IS_MAC:
        subprocess.Popen(["open", p])
    return True


# ============================================================== autodiagnostico
def selftest():
    """Comprueba que todo lo empaquetado carga (lo usan los instaladores en GitHub)."""
    res = {"version": VERSION, "platform": platform.platform(), "machine": platform.machine()}
    fails = []
    for mod in ("cv2", "faster_whisper", "ctranslate2", "piper_tts", "onnxruntime", "flask",
                "yt_dlp", "PIL", "reacciones", "memes", "resumen", "indicaciones",
                "estilos", "titulos", "montaje", "portadas", "transcribir", "publicar", "ia"):
        try:
            __import__(mod)
            res[mod] = "ok"
        except Exception as e:  # noqa: BLE001
            res[mod] = "FALLO: " + str(e)[:150]
            fails.append(mod)
    res["ffmpeg"] = "ok" if os.path.isfile(engine.FFMPEG) or shutil.which(engine.FFMPEG) else "FALLO"
    if res["ffmpeg"] != "ok":
        fails.append("ffmpeg")
    try:
        out = os.path.join(DATA_DIR, "_selftest.wav")
        d = synthesize("Hola, esto es una prueba de Master Clip.", "es_MX-claude-high", out)
        res["voz"] = f"ok ({d:.1f} s)"
    except Exception as e:  # noqa: BLE001
        res["voz"] = "FALLO: " + str(e)[:200]
        fails.append("voz")
    try:
        import indicaciones
        import memes
        plan = indicaciones.resolve("Clip 1: 0:10 a 0:20\nClip 2: 0:30 a 0:40 + 0:50 a 1:00", duration=120)
        if [len(c["segments"]) for c in plan["clips"]] != [1, 2]:
            raise RuntimeError("cortes mal entendidos")
        if not os.path.isfile(memes.sound_path("boom") or ""):
            raise RuntimeError("no se generan los sonidos")
        res["cortes_y_memes"] = "ok"
    except Exception as e:  # noqa: BLE001
        res["cortes_y_memes"] = "FALLO: " + str(e)[:200]
        fails.append("cortes_y_memes")
    try:
        import estilos
        import portadas
        for sid in ("clasico", "marcador", "papel"):
            if not os.path.isfile(estilos.preview(sid, False)):
                raise RuntimeError("no sale la muestra de " + sid)
        bg = np.zeros((960, 540, 3), np.uint8)
        for d in portadas.DESIGNS:
            portadas.draw(bg.copy(), {"design": d, "text": "¿Qué pasó aquí?"}, 540, 960)
        res["estilos_y_portadas"] = f"ok ({len(estilos.STYLES)} estilos, {len(portadas.DESIGNS)} portadas)"
    except Exception as e:  # noqa: BLE001
        res["estilos_y_portadas"] = "FALLO: " + str(e)[:200]
        fails.append("estilos_y_portadas")
    if IS_MAC and platform.machine() == "arm64":
        try:
            import mlx_whisper  # noqa: F401
            import mlx.core as mx
            res["mlx"] = "ok, " + str(mx.default_device())
        except Exception as e:  # noqa: BLE001
            # no es grave: la app transcribe con la CPU si MLX no carga
            res["mlx"] = "no disponible (usa CPU): " + str(e)[:200]
    res["fallos"] = fails
    return res
