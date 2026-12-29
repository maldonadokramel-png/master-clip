"""Master Clip - motor: video largo -> clips virales listos para redes.

Todo corre local y gratis (Windows y Mac):
  - Whisper (faster-whisper) transcribe con tiempos por palabra
  - Puntuacion de momentos virales + IA local opcional (Ollama) para titulos,
    ganchos, hashtags, palabras clave, emojis y busqueda por tema
  - YuNet (OpenCV) sigue a la persona que habla y reencuadra (9:16, 1:1, 16:9)
  - FFmpeg corta, quita silencios y muletillas, mejora el audio, quema subtitulos
  - Plantilla de marca: logo, titulo gancho, barra de progreso, emojis
  - Exporta a Premiere (XML con los cortes + subtitulos SRT)
"""
import copy
import difflib
import json
import math
import os
import re
import shutil
import subprocess
import threading
import sys
import time
import unicodedata
import urllib.request
import wave
from xml.sax.saxutils import escape as xml_escape

import numpy as np
import cv2

# ============================================================== rutas
IS_WIN = os.name == "nt"
IS_MAC = sys.platform == "darwin"
FROZEN = getattr(sys, "frozen", False)
BASE = os.path.dirname(os.path.abspath(__file__))
APP_DIR = getattr(sys, "_MEIPASS", BASE)           # archivos de la app
_VIDEOS = "Movies" if IS_MAC else "Videos"
DATA_DIR = os.environ.get("MC_DATA") or (os.path.join(os.path.expanduser("~"), _VIDEOS, "Master Clip")
            if FROZEN else BASE)                    # proyectos y ajustes del usuario
PROJECTS = os.path.join(DATA_DIR, "proyectos")
BRAND_FILE = os.path.join(DATA_DIR, "marca.json")
FONTS_DIR = os.path.join(APP_DIR, "fonts")
EMOJI_DIR = os.path.join(APP_DIR, "emoji")
YUNET_MODEL = os.path.join(APP_DIR, "models", "face_detection_yunet_2023mar.onnx")

_EXE = ".exe" if IS_WIN else ""
_BUNDLED_FF = os.path.join(APP_DIR, "ffmpeg")
if os.path.isfile(os.path.join(_BUNDLED_FF, "ffmpeg" + _EXE)):
    FFMPEG = os.path.join(_BUNDLED_FF, "ffmpeg" + _EXE)
    FFPROBE = os.path.join(_BUNDLED_FF, "ffprobe" + _EXE)
else:
    FFMPEG = shutil.which("ffmpeg") or "ffmpeg"
    FFPROBE = shutil.which("ffprobe") or "ffprobe"
OUT_FPS = 30
NO_WINDOW = 0x08000000 if IS_WIN else 0
ASPECTS = {"9:16": (1080, 1920), "1:1": (1080, 1080), "16:9": (1920, 1080),
           "4:5": (1080, 1350)}

DEFAULTS = {
    "aspect": "9:16", "layout": "auto", "crop_x": 0.5,
    "captions": True, "style": "clasico", "color": "#FFE500", "kw_color": "#3DFF8A",
    "upper": True, "emojis": True,
    "title_on": True, "title_secs": 0, "progress": False,
    "logo_on": True, "logo_pos": "tr", "brand_color": "#C8FF3D",
    "audio_enhance": True, "remove_silence": True, "remove_fillers": True,
    "hashtags": "",
    "broll": True,                       # B-roll automatico (si hay carpeta o Pexels)
    "vo_text": "", "vo_voice": "es_MX-claude-high", "vo_speed": 1.0,
    "vo_hook": False,                    # narrar el titulo gancho al inicio
    # reacciones (videos de reaccion de la biblioteca)
    "reacts": True, "react_style": "corte", "react_max": 2, "react_secs": 1.6,
    "react_vol": 1.0, "react_seed": 0, "react_pins": [],
    # memes: plantilla de texto + efectos con sonido
    "meme": "ninguno", "meme_top": "", "meme_bottom": "",
    "meme_fx": False, "meme_fx_max": 2, "meme_fx_pins": [], "meme_vol": 0.9,
    # subtitulos: letra, tamano y altura (0 = automatica)
    "cap_font": "", "cap_size": 1.0, "cap_y": 0,
    # gancho al inicio, memes con pausa, cierre y musica
    "intro": False, "intro_secs": 3.0, "intro_at": -1, "intro_fx": "bn", "intro_trans": "flash",
    "intro_sfx": "whoosh", "inserts": [], "outro_on": False, "outro": "", "outro_secs": 2.5,
    "music": "", "music_vol": 0.18, "music_duck": True,
    # zoom, camaras y color
    "zooms": [], "zoom_auto": False, "zoom_sfx": False, "cams": [], "two_x": None,
    "two_x2": None, "look": "ninguno",
    # marca: titulo, logo, marco (overlay) y portada
    "title_style": "caja", "title_anim": "auto", "title_font": "", "title_size": 1.0,
    "title_ink": "", "title_box": "", "title_y": 0, "logo_scale": 1.0, "logo_alpha": 1.0,
    "logo_shadow": False, "overlay_on": True, "cover_auto": False, "cover_first": False,
    "cover_design": "caja", "cover_font": "", "cover_color": "", "cover_accent": "",
    "footer": "",
}


class Cancelled(Exception):
    pass


# ============================================================== utilidades
def _setup_cuda_dlls():
    """Hace visibles las DLL de CUDA instaladas por pip (solo Windows)."""
    if not IS_WIN:
        return
    bases = [os.path.join(APP_DIR, "nvidia")]
    try:
        import nvidia  # paquete namespace de nvidia-*-cu12
        bases += list(nvidia.__path__)
    except ImportError:
        pass
    for base in bases:
        for sub in ("cublas", "cudnn", "cuda_nvrtc", "cuda_runtime"):
            p = os.path.join(base, sub, "bin")
            if os.path.isdir(p):
                try:
                    os.add_dll_directory(p)
                except (OSError, AttributeError):
                    pass
                os.environ["PATH"] = p + os.pathsep + os.environ.get("PATH", "")


_setup_cuda_dlls()


def run(cmd, cwd=None):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True,
                       encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
    if r.returncode != 0:
        raise RuntimeError("FFmpeg fallo:\n" + r.stderr[-1500:])
    return r


def open_path(path):
    if IS_WIN:
        os.startfile(path)
    elif IS_MAC:
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


def probe(path):
    r = run([FFPROBE, "-v", "error", "-show_entries",
             "format=duration:stream=codec_type,width,height,r_frame_rate",
             "-of", "json", path])
    d = json.loads(r.stdout)
    info = {"duration": float(d["format"]["duration"]), "fps": 30.0, "width": 0,
            "height": 0, "audio": False}
    for s in d.get("streams", []):
        if s.get("codec_type") == "video" and not info["width"]:
            info["width"], info["height"] = s.get("width", 0), s.get("height", 0)
            try:
                a, b = s.get("r_frame_rate", "30/1").split("/")
                info["fps"] = float(a) / float(b) if float(b) else 30.0
            except ValueError:
                pass
        if s.get("codec_type") == "audio":
            info["audio"] = True
    return info


def norm(text):
    t = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def bare(word):
    return norm(word).strip(".,;:!?¿¡\"'()[]-…")


def fmt_time(sec):
    sec = int(round(sec))
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def hex_rgb(h):
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


_ENCODER = None


def video_encoder():
    """Codificador por hardware si existe (NVENC / VideoToolbox), si no libx264."""
    global _ENCODER
    if _ENCODER is not None:
        return _ENCODER
    tries = []
    if IS_MAC:
        tries.append(["-c:v", "h264_videotoolbox", "-b:v", "8M", "-maxrate", "10M"])
    else:
        tries.append(["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "23",
                      "-b:v", "0", "-maxrate", "10M", "-bufsize", "20M"])
        tries.append(["-c:v", "h264_amf", "-quality", "balanced", "-rc", "cqp", "-qp_i", "21",
                      "-qp_p", "23"])                                   # AMD Radeon
        tries.append(["-c:v", "h264_qsv", "-global_quality", "23"])      # Intel
    for enc in tries:
        r = subprocess.run([FFMPEG, "-hide_banner", "-loglevel", "error", "-f", "lavfi",
                            "-i", "color=s=320x240:d=0.1", *enc, "-f", "null", "-"],
                           capture_output=True, creationflags=NO_WINDOW)
        if r.returncode == 0:
            _ENCODER = enc
            return enc
    _ENCODER = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21"]
    return _ENCODER


def load_brand():
    b = {}
    if os.path.exists(BRAND_FILE):
        try:
            with open(BRAND_FILE, encoding="utf-8") as f:
                b = json.load(f)
        except (OSError, ValueError):
            b = {}
    return b


def save_brand(b):
    os.makedirs(DATA_DIR, exist_ok=True)
    with open(BRAND_FILE, "w", encoding="utf-8") as f:
        json.dump(b, f, ensure_ascii=False, indent=1)


def overlay_path():
    p = os.path.join(DATA_DIR, "marco.png")
    return p if os.path.exists(p) else None


def logo_path():
    for ext in (".png", ".jpg", ".jpeg", ".webp"):
        p = os.path.join(DATA_DIR, "logo" + ext)
        if os.path.exists(p):
            return p
    return None


def settings_for(project, clip=None):
    """DEFAULTS <- marca <- ajustes del proyecto <- cambios del clip."""
    s = dict(DEFAULTS)
    s.update({k: v for k, v in load_brand().items() if k in DEFAULTS})
    s.update({k: v for k, v in (project.get("opts") or {}).items() if k in DEFAULTS})
    if clip:
        s.update({k: v for k, v in (clip.get("overrides") or {}).items() if k in DEFAULTS})
    return s


# ============================================================== entrada
def deno_path():
    """Motor JavaScript que YouTube exige a yt-dlp (sin el, YouTube frena la descarga)."""
    p = os.path.join(APP_DIR, "deno", "deno" + _EXE)
    if os.path.isfile(p):
        return p
    try:
        import deno
        p = deno.find_deno_bin()
        if p and os.path.isfile(p):
            return p
    except Exception:  # noqa: BLE001
        pass
    return shutil.which("deno")


def download_url(url, folder, log, progress=lambda f: None, cancelled=lambda: False):
    import yt_dlp
    log("Descargando video del enlace...")
    state = {"last": 0.0}

    def hook(d):
        if cancelled():
            raise Cancelled()
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            if total:
                progress(done / total)
            now = time.time()
            if now - state["last"] > 4:
                state["last"] = now
                speed = (d.get("speed") or 0) / 1e6
                pct = f"{100 * done / total:.0f}% · " if total else ""
                log(f"  Descargando: {pct}{done / 1e6:.0f} MB · {speed:.1f} MB/s")
        elif d.get("status") == "finished":
            log("  Parte descargada, uniendo audio y video...")

    opts = {
        "outtmpl": os.path.join(folder, "fuente.%(ext)s"),
        # mp4/h264 + m4a primero: se une sin recodificar
        "format": ("bv*[height<=1080][vcodec^=avc1]+ba[ext=m4a]/"
                   "bv*[height<=1080]+ba/b[height<=1080]/b"),
        "merge_output_format": "mp4",
        "quiet": True, "no_warnings": True, "noplaylist": True, "noprogress": True,
        "ffmpeg_location": os.path.dirname(FFMPEG),
        "progress_hooks": [hook],
        "concurrent_fragment_downloads": 4,
        "retries": 5, "fragment_retries": 5,
    }
    dp = deno_path()
    if dp:
        opts["js_runtimes"] = {"deno": {"path": dp}}
    else:
        log("  Aviso: falta el motor JavaScript (Deno); YouTube puede ir lento.")
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            title = info.get("title") or "video"
    except Cancelled:
        raise
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if "Cancelled" in type(e).__name__ or cancelled():
            raise Cancelled() from e
        if "Sign in" in msg or "age" in msg.lower():
            raise RuntimeError("YouTube pide iniciar sesión para este video (privado o con "
                               "restricción de edad). Descárgalo y súbelo como archivo.") from e
        raise RuntimeError("No se pudo descargar el enlace: " + msg[-300:]) from e
    for f in os.listdir(folder):
        if f.startswith("fuente."):
            return os.path.join(folder, f), title
    raise RuntimeError("No se pudo descargar el video.")


def extract_audio(src, wav_path):
    run([FFMPEG, "-y", "-i", src, "-vn", "-ac", "1", "-ar", "16000",
         "-c:a", "pcm_s16le", wav_path])
    with wave.open(wav_path, "rb") as w:
        data = w.readframes(w.getnframes())
    return np.frombuffer(data, dtype=np.int16).astype(np.float32) / 32768.0


def energy_curve(audio, sr=16000, hop=0.1):
    n = int(sr * hop)
    frames = len(audio) // n
    if frames == 0:
        return np.zeros(1)
    a = audio[: frames * n].reshape(frames, n)
    rms = np.sqrt(np.mean(a * a, axis=1) + 1e-10)
    return 20 * np.log10(rms + 1e-6)


# ============================================================== whisper
_MODEL = {"key": None, "model": None}


def gpu_available():
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:  # noqa: BLE001
        return False


def _load_model(size, device, log):
    from faster_whisper import WhisperModel
    key = (size, device)
    if _MODEL["key"] == key:
        return _MODEL["model"]
    log(f"Cargando Whisper '{size}' en {'GPU' if device == 'cuda' else 'CPU'} "
        "(la primera vez se descarga el modelo)...")
    if device == "cuda":
        last = None
        for ct in ("int8_float16", "float16", "int8_float32"):
            try:
                m = WhisperModel(size, device="cuda", compute_type=ct)
                break
            except Exception as e:  # noqa: BLE001
                last = e
        else:
            raise last
    else:
        m = WhisperModel(size, device="cpu", compute_type="int8",
                         cpu_threads=max(2, (os.cpu_count() or 4) - 1))
    _MODEL.update(key=key, model=m)
    return m


MLX_MODELS = {"small": "mlx-community/whisper-small-mlx",
              "medium": "mlx-community/whisper-medium-mlx",
              "large-v3-turbo": "mlx-community/whisper-large-v3-turbo",
              "large-v3": "mlx-community/whisper-large-v3-turbo"}


def apple_silicon():
    import platform
    return IS_MAC and platform.machine() == "arm64"


def mlx_available():
    if not apple_silicon():
        return False
    try:
        import mlx.core  # noqa: F401
        import mlx_whisper  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def transcribe_mlx(audio, size, language, log, progress, cancelled):
    """Mac M1-M4: Whisper en la GPU de Apple (MLX), mucho mas rapido que la CPU."""
    import inspect
    import threading
    import mlx_whisper
    duration = len(audio) / 16000
    repo = MLX_MODELS.get(size, MLX_MODELS["medium"])
    log(f"Transcribiendo con la GPU de Apple ({repo.split('/')[-1]}; la primera vez se "
        "descarga el modelo)...")
    kw = dict(path_or_hf_repo=repo, word_timestamps=True, language=language or None,
              verbose=None, condition_on_previous_text=False)
    if "hallucination_silence_threshold" in inspect.signature(mlx_whisper.transcribe).parameters:
        kw["hallucination_silence_threshold"] = 2.0
    box, t0 = {}, time.time()

    def work():
        try:
            box["r"] = mlx_whisper.transcribe(audio, **kw)
        except Exception as e:  # noqa: BLE001
            box["e"] = e
    th = threading.Thread(target=work, daemon=True)
    th.start()
    est = max(20.0, duration / 12)  # estimacion: ~12x tiempo real
    while th.is_alive():
        th.join(1.0)
        progress(min(0.95, (time.time() - t0) / est))
        if cancelled():
            raise Cancelled()
    if "e" in box:
        raise box["e"]
    r = box["r"]
    words = []
    for seg in r.get("segments", []):
        for w in seg.get("words") or []:
            txt = w["word"].strip()
            if txt:
                words.append({"w": txt, "s": round(float(w["start"]), 3),
                              "e": round(float(w["end"]), 3)})
    log(f"Idioma: {r.get('language')} - transcripción lista en "
        f"{fmt_time(time.time() - t0)}.")
    return words, r.get("language")


def transcribe(audio, size, language, log, progress, cancelled):
    duration = len(audio) / 16000
    if mlx_available():
        try:
            return transcribe_mlx(audio, size, language, log, progress, cancelled)
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"La GPU de Apple falló ({str(e)[:120]}). Sigo con la CPU...")
    devices = ["cuda", "cpu"] if gpu_available() else ["cpu"]
    cpu_size = {"medium": "small", "large-v3-turbo": "small", "large-v3": "medium"}.get(size, size)
    for i, device in enumerate(devices):
        try:
            model = _load_model(size if device == "cuda" else cpu_size, device, log)
            segs, info = model.transcribe(
                audio, language=language or None, word_timestamps=True,
                vad_filter=True, beam_size=5,
                vad_parameters={"min_silence_duration_ms": 500})
            log(f"Idioma: {info.language} - transcribiendo {fmt_time(duration)} de audio...")
            words = []
            for seg in segs:
                if cancelled():
                    raise Cancelled()
                for w in seg.words or []:
                    txt = w.word.strip()
                    if txt:
                        words.append({"w": txt, "s": round(w.start, 3), "e": round(w.end, 3)})
                progress(min(1.0, seg.end / max(duration, 1)))
            return words, info.language
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001
            if i == len(devices) - 1:
                raise
            log(f"La GPU fallo ({str(e)[:120]}). Sigo con la CPU...")
            _MODEL.update(key=None, model=None)


# ============================================================== vocabulario
HOOK_WORDS = [
    "nunca", "nadie", "secreto", "verdad", "increible", "impresionante", "mira",
    "atencion", "escucha", "cuidado", "error", "problema", "por que", "como es",
    "que paso", "la razon", "imagina", "sabias", "jamas", "lo peor", "lo mejor",
    "primera vez", "no vas a creer", "te voy a", "les voy a", "ojo", "ultima hora",
    "confirmado", "exclusiva", "nadie sabe", "lo que nadie", "la clave", "el truco",
    "never", "nobody", "secret", "truth", "the reason", "why", "how to", "imagine",
]
EMO_WORDS = [
    "jaja", "wow", "guau", "dios", "brutal", "loco", "locura", "miedo", "amor",
    "odio", "grave", "fuerte", "tremendo", "escandalo", "polemica", "muerte",
    "murio", "dinero", "millones", "gratis", "mentira", "verdad", "increible",
    "impresionante", "terrible", "horrible", "perfecto", "epico", "historico",
    "golazo", "gol", "ganamos", "perdimos", "crisis", "urgente", "peligro",
    "corrupcion", "robo", "denuncia", "insane", "crazy", "amazing", "money",
]
BAD_START = {"y", "pero", "entonces", "porque", "o", "osea", "pues", "que", "e",
             "ni", "sino", "and", "but", "so", "because"}
BAD_END = {"y", "pero", "que", "de", "el", "la", "los", "las", "un", "una", "a",
           "en", "con", "por", "para", "o", "porque", "and", "the", "to", "of"}
FILLERS = {"eh", "ehh", "ehhh", "ehm", "em", "emm", "mm", "mmm", "hmm", "ah", "ahh",
           "uh", "um", "uhm", "mhm"}
STOP = set("""a al algo algunos ante antes aqui asi aun bien cada casi como con contra
cual cuando de del desde donde dos el ella ellos en entre era eran es esa ese eso esta
estaba estamos estan estar este esto estos fue fueron ha han hasta hay la las le les
lo los mas me mi mis mucho muy nada ni no nos nosotros o otra otro para pero poco por
porque que quien se sea ser si sin sobre son su sus tambien tan tanto te tiene tienen
todo todos tu un una uno unos usted ustedes va van vamos y ya yo the and of to in is it
that this for on with you he she they we was were be are""".split())

EMOJI_MAP = {
    "1f525": ["fuego", "brutal", "candela", "caliente", "explosivo", "fire"],
    "1f4b0": ["dinero", "plata", "millones", "pesos", "dolares", "presupuesto",
              "money", "pago", "salario", "precio"],
    "1f602": ["jaja", "jajaja", "risa", "chiste", "gracioso"],
    "2764": ["amor", "corazon", "quiero", "love"],
    "1f631": ["miedo", "terror", "horrible", "panico"],
    "1f92f": ["increible", "impresionante", "wow", "insolito"],
    "1f4a1": ["idea", "solucion", "propuesta"],
    "26a0": ["peligro", "cuidado", "alerta", "riesgo", "problema"],
    "2705": ["verdad", "correcto", "confirmado", "aprobado", "exacto"],
    "274c": ["mentira", "falso", "error", "rechazo", "prohibido"],
    "2757": ["importante", "atencion", "urgente", "ojo"],
    "23f0": ["tiempo", "hora", "tarde", "minutos"],
    "1f64f": ["dios", "gracias", "ojala", "fe"],
    "1f3db": ["gobierno", "presidente", "congreso", "senado", "diputados", "ministro",
              "alcalde", "alcaldia", "estado"],
    "2696": ["ley", "justicia", "tribunal", "juez", "fiscal", "fiscalia", "corte"],
    "1f3e5": ["salud", "hospital", "medico", "enfermedad"],
    "1f4da": ["escuela", "educacion", "estudiantes", "universidad", "maestros"],
    "1f697": ["carro", "vehiculo", "transito", "trafico", "carretera"],
    "1f693": ["policia", "seguridad", "delincuencia", "preso", "arresto"],
    "26bd": ["gol", "futbol", "partido", "golazo"],
    "1f3b5": ["musica", "cancion", "cantante"],
    "1f3e0": ["casa", "vivienda", "hogar", "barrio"],
    "1f4bc": ["trabajo", "empleo", "empresa", "empresarios", "negocio"],
    "1f30e": ["mundo", "pais", "internacional"],
    "1f4c8": ["crecimiento", "aumento", "subir", "subio", "crece"],
    "1f4c9": ["caida", "bajo", "bajar", "crisis", "perdida"],
    "1f3c6": ["ganar", "ganamos", "campeon", "victoria", "premio"],
    "1f4f1": ["telefono", "celular", "redes", "internet"],
    "1f4a7": ["agua", "lluvia"],
    "26a1": ["luz", "electricidad", "apagones", "energia"],
    "1f622": ["triste", "llorar", "dolor", "lamentable"],
    "1f621": ["rabia", "indignante", "abuso", "enojo"],
    "1f92b": ["secreto", "callado"],
    "1f440": ["mira", "miren", "ojo", "fijense"],
    "1f4aa": ["fuerza", "luchar", "lucha"],
    "1f4f0": ["noticia", "noticias", "informe", "reporte"],
    "1f384": ["navidad", "navidena"],
    "1f389": ["fiesta", "celebrar", "celebracion"],
    "1f914": ["pregunta", "duda", "pensar"],
    "1f44f": ["felicidades", "aplausos", "felicito"],
    "1f680": ["rapido", "lanzamiento", "despegue"],
}
WORD_EMOJI = {w: code for code, ws in EMOJI_MAP.items() for w in ws}


# ============================================================== puntuacion
def build_sentences(words):
    sents, cur = [], []

    def flush():
        if cur:
            sents.append({"i0": cur[0][0], "i1": cur[-1][0],
                          "s": cur[0][1]["s"], "e": cur[-1][1]["e"],
                          "text": " ".join(w["w"] for _, w in cur)})
            cur.clear()

    for i, w in enumerate(words):
        if cur and w["s"] - cur[-1][1]["e"] > 0.9:
            flush()
        cur.append((i, w))
        t = w["w"]
        if re.search(r"[.!?…]$", t):
            flush()
        elif len(cur) >= 28 and t.endswith(","):
            flush()
        elif len(cur) >= 45:
            flush()
    flush()
    return sents


def _count(text_n, vocab):
    return sum(len(re.findall(r"\b" + re.escape(v) + r"\b", text_n)) for v in vocab)


def score_window(words, sents, a, b, energy, e_med, e_hi, target):
    s0, s1 = sents[a], sents[b]
    start, end = s0["s"], s1["e"]
    dur = end - start
    ws = words[s0["i0"]: s1["i1"] + 1]
    text = " ".join(s["text"] for s in sents[a: b + 1])
    tn = norm(text)
    first = norm(s0["text"])
    reasons = []

    hook = 0.0
    if "?" in s0["text"] or "¿" in s0["text"]:
        hook += 9
    hook += min(12, 6 * _count(first, HOOK_WORDS))
    if "!" in s0["text"] or "¡" in s0["text"]:
        hook += 4
    if 4 <= len(s0["text"].split()) <= 16:
        hook += 4
    if bare(ws[0]["w"]) in BAD_START:
        hook -= 8
    hook = max(0.0, min(25.0, hook))
    if hook >= 13:
        reasons.append("Gancho fuerte")

    i0, i1 = int(start * 10), max(int(start * 10) + 1, int(end * 10))
    seg = energy[i0:i1] if i1 <= len(energy) else energy[i0:]
    if len(seg):
        loud = np.percentile(seg, 75)
        rel = (loud - e_med) / max(1e-3, e_hi - e_med)
        ene = 17 * min(1.0, max(0.0, rel)) + min(8.0, float(np.std(seg)) / 2.0)
    else:
        ene = 0.0
    if ene >= 17:
        reasons.append("Mucha energía")

    gaps = sum(max(0.0, ws[k + 1]["s"] - ws[k]["e"]) for k in range(len(ws) - 1))
    silence_ratio = min(1.0, gaps / max(dur, 1e-3))
    wps = len(ws) / max(dur - gaps, 1e-3)
    pace = 15 * math.exp(-(((wps - 3.0) / 1.3) ** 2)) * (1 - 0.6 * silence_ratio)
    if pace >= 11:
        reasons.append("Ritmo rápido")

    emo_hits = _count(tn, EMO_WORDS) + text.count("!") + 0.5 * _count(tn, HOOK_WORDS)
    emo = min(20.0, 20 * emo_hits / max(4.0, len(ws) / 18))
    if emo >= 12:
        reasons.append("Momento emocional")

    last = ws[-1]["w"]
    end_s = 0.0
    if re.search(r"[.!?]$", last):
        end_s += 11
    if last.endswith("?") or last.endswith("!"):
        end_s += 4
    if bare(last) in BAD_END:
        end_s -= 8
    end_s = max(0.0, min(15.0, end_s))
    if end_s >= 11:
        reasons.append("Cierra la idea")

    len_f = 1 - 0.15 * min(1.0, abs(dur - target) / max(target, 1))
    raw = (hook + ene + pace + emo + end_s) * len_f
    return {
        "start": start, "end": end, "duration": dur, "text": text,
        "raw": raw, "reasons": reasons[:3] or ["Buen tema"],
        "parts": {"gancho": round(hook), "energia": round(ene), "ritmo": round(pace),
                  "emocion": round(emo), "final": round(end_s)},
        "hook_text": s0["text"],
    }


def topic_terms(topic):
    return [bare(t) for t in re.split(r"[\s,;]+", topic or "") if bare(t) and
            bare(t) not in STOP and len(bare(t)) > 2]


def topic_hits(text, terms):
    tn = norm(text)
    toks = re.findall(r"\w+", tn)
    hits = 0
    for t in terms:
        stem = t[:5] if len(t) > 5 else t
        hits += sum(1 for w in toks if w.startswith(stem))
    return hits


def pick_moments(words, energy, n_clips, min_len, max_len, topic=""):
    sents = build_sentences(words)
    if not sents:
        return []
    e_med = float(np.median(energy))
    e_hi = float(np.percentile(energy, 95))
    target = (min_len + max_len) / 2
    terms = topic_terms(topic)
    cands = []
    for a in range(len(sents)):
        last = None   # en clips largos basta probar un final cada pocos segundos
        for b in range(a, len(sents)):
            dur = sents[b]["e"] - sents[a]["s"]
            if dur > max_len:
                break
            if dur >= min_len and (last is None or dur - last >= (max_len - min_len) / 25):
                last = dur
                c = score_window(words, sents, a, b, energy, e_med, e_hi, target)
                if terms:
                    c["topic_hits"] = topic_hits(c["text"], terms)
                    c["raw"] *= 1 + min(1.5, 0.35 * c["topic_hits"])
                cands.append(c)
    if not cands:
        cands.append(score_window(words, sents, 0, len(sents) - 1, energy, e_med, e_hi,
                                  target))
    if terms and any(c.get("topic_hits") for c in cands):
        cands = [c for c in cands if c.get("topic_hits")]
    cands.sort(key=lambda c: c["raw"], reverse=True)
    chosen = []
    for c in cands:
        if all(min(c["end"], d["end"]) - max(c["start"], d["start"])
               <= 0.03 * min(c["duration"], d["duration"]) for d in chosen):
            chosen.append(c)
        if len(chosen) >= n_clips * 3:
            break
    return chosen


PART_MAX = {"gancho": 25, "energia": 25, "ritmo": 15, "emocion": 20, "final": 15}
PART_TEXT = {
    "gancho": ("engancha desde el primer segundo", "el inicio no engancha mucho"),
    "energia": ("tiene mucha energía en la voz", "la voz va con poca energía"),
    "ritmo": ("va a buen ritmo, sin pausas", "tiene pausas o va lento"),
    "emocion": ("tiene emoción y palabras fuertes", "le falta emoción"),
    "final": ("cierra la idea", "el final queda cortado"),
}


def viral_score(raw, top_raw):
    """Puntuacion 1-99: mezcla absoluta (que tan bueno es) y relativa (vs. el resto)."""
    absolute = min(1.0, raw / 78.0)
    relative = raw / max(top_raw, 1e-6)
    return int(round(30 + 69 * (0.6 * absolute + 0.4 * relative)))


def explain(parts):
    """Frase corta con lo mejor y lo peor del clip segun la puntuacion."""
    frac = {k: parts.get(k, 0) / m for k, m in PART_MAX.items()}
    best = sorted(frac, key=lambda k: -frac[k])
    good = [PART_TEXT[k][0] for k in best[:2] if frac[k] >= 0.55]
    weak = [PART_TEXT[k][1] for k in best[::-1][:1] if frac[k] < 0.35]
    txt = (("Funciona porque " + " y ".join(good)) if good else "Clip correcto")
    if weak:
        txt += "; ojo: " + weak[0]
    return txt + "."


def score_label(score):
    return ("Muy viral" if score >= 90 else "Alto potencial" if score >= 80
            else "Bueno" if score >= 68 else "Normal")


# ============================================================== textos (sin IA)
def make_title(hook_text, text):
    t = re.sub(r"\s+", " ", hook_text.strip().strip("-— "))
    if len(t) < 18:
        t = re.sub(r"\s+", " ", text[:90])
    if len(t) > 70:
        t = t[:70].rsplit(" ", 1)[0] + "..."
    return t[:1].upper() + t[1:]


def make_hook(title):
    t = title.rstrip(".")
    if len(t) > 48:
        t = t[:48].rsplit(" ", 1)[0] + "..."
    return t


COMMON = STOP | set("""entonces porque tambien ahora cuando despues todavia siempre
aunque mientras donde ademas solamente realmente simplemente digamos verdad bueno claro
oigan miren usted ustedes nosotros ellos señor señora gente cosas momento manera parte
tiempo forma hacer tener decir poder estar puede pueden tiene tienen hace dicho decir
cuanto cuantos cuantas mucho muchos muchas planteen plantea dijo dice decia esos esas
aquel aquella cualquier""".split())
_VERB_END = re.compile(r"(ar|er|ir|ando|iendo|ado|ada|ido|ida|aba|aban|ia|ian|amos|emos|"
                       r"imos|ara|iera|ase|iese|mente|aria|eria|iria|aron|ieron|a|e)$")


def _proper_nouns(text):
    """Palabras en mayuscula que no empiezan frase (nombres, lugares, instituciones)."""
    out = []
    prev_end = True
    for tok in re.findall(r"[\wÀ-ſ]+|[.!?…]", text):
        if tok in ".!?…":
            prev_end = True
            continue
        if not prev_end and tok[0].isupper() and len(tok) >= 4 and bare(tok) not in COMMON:
            out.append(tok)
        prev_end = False
    return out


def auto_keywords(text, limit=8):
    out = []
    nums = 0
    proper = {bare(p) for p in _proper_nouns(text)}
    for w in re.findall(r"[\wÀ-ſ]+", text):
        b = bare(w)
        if b in COMMON or b in out:
            continue
        if w.isdigit() and len(w) >= 2 and nums < 2:
            nums += 1
            out.append(b)
        elif b in WORD_EMOJI or any(b == norm(x) for x in EMO_WORDS) or b in proper:
            out.append(b)
    return out[:limit]


def auto_hashtags(text, fixed=""):
    tags = []
    for p in _proper_nouns(text):
        t = "#" + p[:1].upper() + p[1:]
        if t not in tags:
            tags.append(t)
    freq = {}
    for w in re.findall(r"[\wÀ-ſ]+", text):
        t = bare(w)
        if len(t) >= 6 and t not in COMMON and t.isalpha() and not _VERB_END.search(t[-4:]) \
                or (len(t) >= 6 and t in WORD_EMOJI):
            freq[t] = freq.get(t, 0) + 1
    tags += ["#" + t.capitalize() for t in sorted(freq, key=lambda k: -freq[k])[:4]]
    tags = tags[:5]
    for f in re.split(r"[\s,]+", fixed or ""):
        if f:
            tags.insert(0, f if f.startswith("#") else "#" + f)
    seen, out = set(), []
    for t in tags:
        if t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:7]


def auto_emojis(keywords):
    return {k: WORD_EMOJI[k] for k in keywords if k in WORD_EMOJI}


# ============================================================== IA local (Ollama)
OLLAMA = "http://127.0.0.1:11434"


_OLLAMA_SEEN = [0.0, None]


def ollama_model():
    """Modelo local disponible. Se recuerda unos segundos: preguntar sin Ollama tarda."""
    if time.time() - _OLLAMA_SEEN[0] > 8:
        _OLLAMA_SEEN[1] = _find_ollama_model()
        _OLLAMA_SEEN[0] = time.time()
    return _OLLAMA_SEEN[1]


def _find_ollama_model():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=1.5) as r:
            models = [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:  # noqa: BLE001
        return None
    if not models:
        return None
    for pref in ("qwen3:14b", "qwen3:8b", "qwen2.5:7b", "qwen3", "qwen2.5", "llama3.1", "gemma", "mistral"):
        for m in models:
            if m.startswith(pref):
                return m
    return models[0]


AI_PROMPT = """Eres el editor jefe de clips virales para TikTok, Reels y Shorts.
Analiza este fragmento transcrito de un video largo{topic_line}.
Responde SOLO un objeto JSON con estas claves:
"score": 0-100, potencial viral como clip independiente (gancho en 3 segundos, interes, emocion, se entiende sin contexto, final redondo). Se exigente: 90+ solo si de verdad engancha.
"why": una frase corta en espanol que explique por que puede funcionar (o que le falta).
"title": titulo llamativo para publicar, maximo 70 caracteres, en el idioma del texto.
"hook": frase corta para poner encima del video, maximo 45 caracteres, que provoque ver el clip.
"description": descripcion para la publicacion, 1-2 frases.
"hashtags": lista de 4 a 6 hashtags relevantes.
"keywords": lista de 3 a 8 palabras EXACTAS que aparecen en el texto y conviene resaltar en los subtitulos.
"emojis": objeto que asigna a 1-4 de esas palabras un emoji adecuado.{topic_key}

Fragmento:
\"\"\"{text}\"\"\""""


def ai_enrich(cands, model, log, topic="", cancelled=lambda: False):
    import ia
    log(f"La IA ({model}) está analizando {len(cands)} momentos...")
    fails = 0
    for i, c in enumerate(cands):
        if cancelled():
            raise Cancelled()
        prompt = AI_PROMPT.format(
            topic_line=f'. El usuario busca momentos sobre: "{topic}"' if topic else "",
            topic_key=('\n"relevance": 0-10, cuanto trata el fragmento sobre el tema buscado.'
                       if topic else ""),
            text=c["text"][:3500]) + ia._rules_txt()
        try:
            out = ia.ask_json(prompt)
        except Exception as e:  # noqa: BLE001
            log(f"  (la IA no respondió para un momento: {str(e)[:120]})")
            fails += 1
            if fails >= 3:   # sin saldo, sin internet...: no insistir con todos
                log("  Sigo sin la IA.")
                break
            continue
        try:
            c["ai_score"] = max(0, min(100, int(out.get("score", 0))))
        except (TypeError, ValueError):
            pass
        for k in ("title", "hook", "description", "why"):
            if isinstance(out.get(k), str) and out[k].strip():
                c[k] = out[k].strip()[:160]
        if isinstance(out.get("hashtags"), list):
            c["hashtags"] = [("#" + str(h).lstrip("#")).replace(" ", "")
                             for h in out["hashtags"]][:7]
        if isinstance(out.get("keywords"), list):
            kws = [bare(str(k)) for k in out["keywords"] if bare(str(k))]
            if kws:
                c["keywords"] = kws[:8]
        if isinstance(out.get("emojis"), dict):
            em = {}
            for k, v in out["emojis"].items():
                code = emoji_code(str(v))
                if code:
                    em[bare(k)] = code
            if em:
                c["emojis"] = em
        if topic and "relevance" in out:
            try:
                c["relevance"] = int(out["relevance"])
            except (TypeError, ValueError):
                pass
    return cands


def emoji_code(ch):
    """Convierte un emoji en el nombre del PNG si lo tenemos."""
    cps = [f"{ord(x):x}" for x in ch if ord(x) not in (0xFE0F, 0x200D)]
    if not cps:
        return None
    code = cps[0]
    return code if os.path.exists(os.path.join(EMOJI_DIR, code + ".png")) else None


# ============================================================== subtitulos
def ass_color(hex_rgb_str, alpha="00"):
    r, g, b = hex_rgb(hex_rgb_str)
    return f"&H{alpha}{b:02X}{g:02X}{r:02X}"


def ass_time(t):
    cs = int(round(max(0.0, t) * 100))
    return f"{cs // 360000}:{(cs // 6000) % 60:02d}:{(cs // 100) % 60:02d}.{cs % 100:02d}"


def chunk_words(words, per):
    chunks, cur = [], []
    max_chars = 18 if per <= 3 else 30
    for w in words:
        if cur and (len(cur) >= per or w["s"] - cur[-1]["e"] > 0.6
                    or sum(len(x["w"]) for x in cur) + len(w["w"]) > max_chars):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return chunks


def caption_y(OW, OH):
    """Posicion vertical (desde abajo) de los subtitulos segun formato."""
    if OH > OW * 1.5:
        return int(OH * 0.29)
    if OH > OW * 1.1:
        return int(OH * 0.2)
    return int(OH * 0.1)


def write_ass(path, words, s, keywords, OW, OH):
    import estilos
    estilos.write_ass(path, words, s, keywords, OW, OH)


def write_srt(path, words, per=6):
    out = []
    for i, ch in enumerate(chunk_words(words, per), 1):
        def t(x):
            ms = int(round(x * 1000))
            return f"{ms // 3600000:02d}:{(ms // 60000) % 60:02d}:{(ms // 1000) % 60:02d},{ms % 1000:03d}"
        out.append(f"{i}\n{t(ch[0]['s'])} --> {t(ch[-1]['e'] + 0.1)}\n"
                   + " ".join(w["w"] for w in ch) + "\n")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


# ============================================================== capas (titulo, logo, emojis)
def _font(name, size):
    from PIL import ImageFont
    p = os.path.join(FONTS_DIR, name)
    return ImageFont.truetype(p, size)


TITLE_STYLES = {"caja": "Caja de color", "blanco": "Caja blanca", "negro": "Caja negra",
                "sombra": "Solo letras", "franja": "Franja completa", "linea": "Una caja por línea",
                "marcador": "Marcador"}


def render_title(text, OW, brand_color, style="caja", o=None):
    """Titulo gancho (RGBA numpy) para poner encima del video."""
    import titulos
    if style in titulos.SPECS:
        return titulos.render(text, OW, brand_color, style, o)
    from PIL import Image, ImageDraw
    text, o = titulos.clean(text) or " ", o or {}
    size = int(OW * (0.062 if style in ("sombra", "marcador") else 0.052) * o.get("size", 1))
    fname = o.get("font") or ("PermanentMarker-Regular.ttf" if style == "marcador"
                              else "Poppins-ExtraBold.ttf")
    while True:                             # si no cabe, se achica: nunca se pierde texto
        font = _font(fname, size)
        lines = titulos._wrap(text, font, OW * 0.80)
        if (len(lines) <= 3 and max(font.getlength(x) for x in lines) <= OW * 0.80) \
                or size < OW * 0.03:
            break
        size = int(size * 0.93)
    lh = int(size * (1.5 if style == "linea" else 1.22))
    tw = int(max(font.getlength(l) for l in lines))
    pad_x, pad_y = int(size * 0.6), int(size * 0.35)
    W, H = (OW if style == "franja" else tw + 2 * pad_x), lh * len(lines) + 2 * pad_y
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fill = {"blanco": (255, 255, 255), "negro": (11, 12, 15)}.get(style, hex_rgb(brand_color))
    if o.get("box"):
        fill = hex_rgb(o["box"])
    dark_bg = sum(c * k for c, k in zip(fill, (0.299, 0.587, 0.114))) < 120
    ink = (255, 255, 255, 255) if dark_bg else (11, 12, 15, 255)
    if o.get("ink"):
        ink = hex_rgb(o["ink"]) + (255,)
    if style in ("caja", "blanco", "negro", "marcador"):
        d.rounded_rectangle([0, 0, W - 1, H - 1], radius=int(size * 0.45), fill=fill + (245,))
    elif style == "franja":
        d.rectangle([0, 0, W, H], fill=fill + (245,))
    for i, l in enumerate(lines):
        lw = font.getlength(l)
        y = pad_y + i * lh
        if style == "linea":
            d.rounded_rectangle([(W - lw) / 2 - size * .35, y, (W + lw) / 2 + size * .35,
                                 y + size * 1.42], radius=int(size * 0.2), fill=fill + (250,))
        if style == "sombra":
            d.text(((W - lw) / 2, y - size * 0.12), l, font=font,
                   fill=ink if o.get("ink") else (255, 255, 255, 255), stroke_width=max(3, size // 11),
                   stroke_fill=(fill + (255,)) if o.get("box") else (0, 0, 0, 255))
        else:
            d.text(((W - lw) / 2, y - size * (0.02 if style == "linea" else 0.12)), l, font=font,
                   fill=ink)
    out = np.array(img)
    if style == "marcador":
        out = np.array(img.rotate(2, resample=Image.BICUBIC, expand=True))
    return out


def render_logo(path, OW, s=None):
    from PIL import Image, ImageFilter
    s = s or {}
    im = Image.open(path).convert("RGBA")
    lim = OW * 0.16 * max(0.3, min(3.0, float(s.get("logo_scale") or 1)))
    target_w = int(lim)
    h = max(1, int(im.height * target_w / im.width))
    if h > lim:
        h = int(lim)
        target_w = max(1, int(im.width * h / im.height))
    im = im.resize((target_w, h), Image.LANCZOS)
    if s.get("logo_shadow"):
        p = max(6, int(lim * 0.08))
        base = Image.new("RGBA", (target_w + 2 * p, h + 2 * p), (0, 0, 0, 0))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 170))
        base.paste(sh, (p, p + p // 3), im.getchannel("A"))
        base = base.filter(ImageFilter.GaussianBlur(p / 2.5))
        base.alpha_composite(im, (p, p))
        im = base
    return np.array(im)


_EMOJI_CACHE = {}


def emoji_img(code, size):
    key = (code, size)
    if key not in _EMOJI_CACHE:
        from PIL import Image
        p = os.path.join(EMOJI_DIR, code + ".png")
        im = Image.open(p).convert("RGBA").resize((size, size), Image.LANCZOS)
        _EMOJI_CACHE[key] = np.array(im)
    return _EMOJI_CACHE[key]


def blend(dst, rgba, x, y, alpha_mul=1.0):
    """Pega una imagen RGBA (numpy, RGB) sobre un frame BGR."""
    h, w = rgba.shape[:2]
    H, W = dst.shape[:2]
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(W, x + w), min(H, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    src = rgba[y0 - y:y1 - y, x0 - x:x1 - x]
    a = (src[:, :, 3:4].astype(np.float32) / 255.0) * alpha_mul
    rgb = src[:, :, 2::-1].astype(np.float32)  # RGB -> BGR
    roi = dst[y0:y1, x0:x1].astype(np.float32)
    dst[y0:y1, x0:x1] = (rgb * a + roi * (1 - a)).astype(np.uint8)


# ============================================================== caras / hablante
_FACES = threading.local()   # un detector por hilo: la vista previa corre aparte de la cola
_CASCADE = None


def detect_faces(img):
    """Caras en una imagen BGR pequena -> filas [x,y,w,h, 10 landmarks, score]."""
    global _CASCADE
    h, w = img.shape[:2]
    if os.path.isfile(YUNET_MODEL) and hasattr(cv2, "FaceDetectorYN"):
        if getattr(_FACES, "det", None) is None:
            _FACES.det = cv2.FaceDetectorYN.create(YUNET_MODEL, "", (w, h), 0.7, 0.3, 50)
            _FACES.size = (w, h)
        if _FACES.size != (w, h):
            _FACES.det.setInputSize((w, h))
            _FACES.size = (w, h)
        _, faces = _FACES.det.detect(img)
        if faces is None:
            return []
        return [f for f in faces if f[3] >= h * 0.06]
    if _CASCADE is None:
        _CASCADE = cv2.CascadeClassifier(cv2.data.haarcascades +
                                         "haarcascade_frontalface_default.xml")
    gray = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
    rects = _CASCADE.detectMultiScale(gray, 1.1, 6, minSize=(int(h * 0.08),) * 2)
    return [np.array([x, y, fw, fh] + [0] * 11, dtype=np.float32) for x, y, fw, fh in rects]


def _mouth_patch(gray, f):
    x, y, w, h = f[:4]
    if f[10] or f[12]:  # comisuras de la boca (YuNet)
        mx0 = int(min(f[10], f[12]) - 0.15 * w)
        mx1 = int(max(f[10], f[12]) + 0.15 * w)
        my0 = int(f[9])
        my1 = int(max(f[11], f[13]) + 0.25 * h)
    else:
        mx0, mx1 = int(x + 0.25 * w), int(x + 0.75 * w)
        my0, my1 = int(y + 0.6 * h), int(y + h)
    H, W = gray.shape
    mx0, my0 = max(0, mx0), max(0, my0)
    mx1, my1 = min(W, mx1), min(H, my1)
    if mx1 - mx0 < 4 or my1 - my0 < 4:
        return None
    return cv2.resize(gray[my0:my1, mx0:mx1], (24, 16)).astype(np.float32)


def content_box(video):
    """Detecta franjas negras y devuelve la zona util (x0, y0, x1, y1)."""
    cap = cv2.VideoCapture(video)
    W = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    H = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    box = None
    for k in range(8):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(n * (k + 0.5) / 8))
        ok, fr = cap.read()
        if not ok:
            continue
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        cols = np.where(g.max(axis=0) > 28)[0]
        rows = np.where(g.max(axis=1) > 28)[0]
        if len(cols) == 0 or len(rows) == 0:
            continue
        b = [cols[0], rows[0], cols[-1] + 1, rows[-1] + 1]
        box = b if box is None else [min(box[0], b[0]), min(box[1], b[1]),
                                     max(box[2], b[2]), max(box[3], b[3])]
    cap.release()
    if box is None:
        return 0, 0, W, H
    x0, y0, x1, y1 = (int(v) // 2 * 2 for v in box)
    if (x1 - x0) * (y1 - y0) > 0.95 * W * H or (x1 - x0) < W * 0.2 or (y1 - y0) < H * 0.2:
        return 0, 0, W, H
    return x0, y0, x1, y1


def speaker_track(video, box, aspect_wh, layout, crop_x):
    """Calcula modo y centro X de camara por frame, siguiendo a quien habla."""
    cap = cv2.VideoCapture(video)
    fps = cap.get(cv2.CAP_PROP_FPS) or OUT_FPS
    bx0, by0, bx1, by1 = box
    W, H = bx1 - bx0, by1 - by0
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    target_ar = aspect_wh[0] / aspect_wh[1]
    src_ar = W / H
    if abs(src_ar - target_ar) < 0.02:
        cap.release()
        return "scale", None, fps, W, H
    if src_ar < target_ar:  # fuente mas estrecha que la salida
        cap.release()
        return "fit", None, fps, W, H
    if layout == "fit":
        cap.release()
        return "fit", None, fps, W, H
    cw = H * target_ar
    if layout == "fixed":
        cap.release()
        return "crop", np.full(max(n, 1), crop_x * W), fps, W, H

    step = max(1, int(fps * 0.2))
    scale = 480.0 / W
    samples, ts, xs = 0, [], []
    prev = []  # [(cx, patch)]
    idx = 0
    while True:
        if idx % step == 0:
            ok, frame = cap.read()
            if not ok:
                break
            samples += 1
            small = cv2.resize(frame[by0:by1, bx0:bx1], (480, max(2, int(H * scale))))
            gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
            faces = detect_faces(small)
            cur = []
            best, best_score = None, -1.0
            areas = [f[2] * f[3] for f in faces]
            amax = max(areas) if areas else 1
            for f in faces:
                cx = (f[0] + f[2] / 2) / scale
                patch = _mouth_patch(gray, f)
                motion = 0.0
                if patch is not None and prev:
                    pcx, pp = min(prev, key=lambda p: abs(p[0] - cx))
                    if pp is not None and abs(pcx - cx) < W * 0.08:
                        motion = float(np.mean(np.abs(patch - pp))) / 255.0
                cur.append((cx, patch))
                sc = 0.35 * (f[2] * f[3] / amax) + 0.65 * min(1.0, motion * 12)
                if sc > best_score:
                    best, best_score = cx, sc
            prev = cur
            if best is not None:
                xs.append(best)
                ts.append(idx)
        else:
            if not cap.grab():
                break
        idx += 1
    cap.release()
    n = max(n, idx)
    if samples == 0 or len(xs) / samples < 0.3:
        if layout == "track":
            return "crop", np.full(max(n, 1), W / 2), fps, W, H
        return "fit", None, fps, W, H
    # suavizado: mediana movil (~1.4 s) para no saltar en cada muestra
    xs = np.array(xs)
    med = np.array([np.median(xs[max(0, i - 3):i + 4]) for i in range(len(xs))])
    raw = np.interp(np.arange(n), ts, med)
    cam = np.empty(n)
    c = raw[0]
    hold = 0
    for i in range(n):
        d = raw[i] - c
        if abs(d) > cw * 0.45:  # otra persona: corte seco (tras 0.6 s estable)
            hold += 1
            if hold > fps * 0.6:
                c = raw[i]
                hold = 0
        else:
            hold = 0
            if abs(d) > cw * 0.10:
                c += d * 0.07
        cam[i] = c
    return "crop", cam, fps, W, H


def compose_frame(frame, mode, cx, W, H, OW, OH):
    if mode == "scale":
        return cv2.resize(frame, (OW, OH), interpolation=cv2.INTER_AREA)
    if mode == "crop":
        cw = int(round(H * OW / OH))
        x0 = int(min(max(0, cx - cw / 2), W - cw))
        return cv2.resize(frame[:, x0:x0 + cw], (OW, OH), interpolation=cv2.INTER_AREA)
    # fit: video completo centrado sobre fondo desenfocado
    sbg = max(OW / W, OH / H) / 8
    bg = cv2.resize(frame, (max(1, int(W * sbg)), max(1, int(H * sbg))))
    bg = cv2.GaussianBlur(bg, (0, 0), 6)
    bg = cv2.resize(bg, (max(OW, int(W * sbg * 8)), max(OH, int(H * sbg * 8))))
    by, bx = (bg.shape[0] - OH) // 2, (bg.shape[1] - OW) // 2
    bg = (bg[by:by + OH, bx:bx + OW] * 0.55).astype(np.uint8)
    s = min(OW / W, OH / H)
    fw, fh = int(W * s) // 2 * 2, int(H * s) // 2 * 2
    fg = cv2.resize(frame, (fw, fh), interpolation=cv2.INTER_AREA)
    y0, x0 = (OH - fh) // 2, (OW - fw) // 2
    bg[y0:y0 + fh, x0:x0 + fw] = fg
    return bg


# ============================================================== render
def clip_words(words_all, clip):
    if clip.get("segments"):   # varios fragmentos: palabras de cada uno, en orden del relato
        if clip.get("word_edits"):
            return [dict(w) for w in clip["word_edits"]]
        out = []
        for a, b in clip["segments"]:
            out += [dict(w) for w in words_all if w["s"] >= a - 0.01 and w["e"] <= b + 0.01]
        return out
    cs, ce = clip["start"], clip["end"]
    ws = [dict(w) for w in words_all if w["s"] >= cs - 0.01 and w["e"] <= ce + 0.01]
    edits = clip.get("word_edits")
    if edits or (edits is not None and clip.get("edit_span")):
        # el tramo corregido se guarda aparte: si se borro la primera frase, no debe volver
        es, ee = clip.get("edit_span") or (edits[0]["s"], edits[-1]["e"])
        ws = ([w for w in ws if w["e"] <= es]
              + [dict(w) for w in edits if w["s"] >= cs - 0.01 and w["e"] <= ce + 0.01]
              + [w for w in ws if w["s"] >= ee])
    return ws


def apply_text_edit(orig_words, new_text):
    """Reemplaza el texto manteniendo los tiempos (alineando palabra a palabra)."""
    new = new_text.split()
    old = [w["w"] for w in orig_words]
    out = []
    sm = difflib.SequenceMatcher(a=[bare(x) for x in old], b=[bare(x) for x in new],
                                 autojunk=False)
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        if op == "equal":
            for k in range(a1 - a0):
                w = dict(orig_words[a0 + k])
                w["w"] = new[b0 + k]
                out.append(w)
        elif op in ("replace", "insert"):
            if a1 > a0:
                s, e = orig_words[a0]["s"], orig_words[a1 - 1]["e"]
            else:
                s = out[-1]["e"] if out else (orig_words[0]["s"] if orig_words else 0)
                e = orig_words[a0]["s"] if a0 < len(orig_words) else s + 0.3 * (b1 - b0)
                e = max(e, s + 0.05)
            n = b1 - b0
            for k in range(n):
                out.append({"w": new[b0 + k], "s": round(s + (e - s) * k / n, 3),
                            "e": round(s + (e - s) * (k + 1) / n, 3)})
        # delete: las palabras borradas desaparecen del subtitulo
    return out


def keep_intervals(ws, cs, ce, remove_silence, remove_fillers, gap=0.45, pad=0.12):
    use = [w for w in ws if not (remove_fillers and bare(w["w"]) in FILLERS)]
    if not use:
        return [[cs, ce]]
    if not remove_silence and not remove_fillers:
        return [[cs, ce]]
    if not remove_silence:
        gap = 99.0
    ivs = []
    for w in use:
        s, e = max(cs - pad, w["s"] - pad), min(ce + pad, w["e"] + pad)
        if ivs and s - ivs[-1][1] <= gap:
            ivs[-1][1] = max(ivs[-1][1], e)
        else:
            ivs.append([s, e])
    if not remove_silence:
        # solo quitar muletillas: partir alrededor de cada muletilla
        out = [[ivs[0][0], ivs[-1][1]]]
        for w in ws:
            if bare(w["w"]) in FILLERS and out[-1][0] < w["s"] < out[-1][1]:
                last = out.pop()
                out += [[last[0], w["s"]], [w["e"], last[1]]]
        ivs = [iv for iv in out if iv[1] - iv[0] > 0.05]
    return [[max(0.0, a), b] for a, b in ivs]


def clip_intervals(ws, clip, s):
    """Tramos a conservar, en el orden en que se ven en el clip."""
    if not clip.get("segments"):
        return keep_intervals(ws, clip["start"], clip["end"], s["remove_silence"],
                              s["remove_fillers"])
    ivs = []
    for a, b in clip["segments"]:
        sw = [w for w in ws if w["s"] >= a - 0.01 and w["e"] <= b + 0.01]
        part = keep_intervals(sw, a, b, s["remove_silence"], s["remove_fillers"])
        ivs.append([[max(x, a - 0.12), min(y, b + 0.12)] for x, y in part])
    return ivs   # lista de listas: un grupo por fragmento


def flat(ivs):
    return [iv for g in ivs for iv in g] if ivs and isinstance(ivs[0][0], list) else ivs


def remap_any(t, ivs):
    """Como remap, pero los tramos pueden no estar en orden cronologico."""
    off = 0.0
    for a, b in ivs:
        if a - 0.001 <= t <= b + 0.001:
            return off + min(max(t - a, 0.0), b - a)
        off += b - a
    return off


def remap(t, ivs):
    off = 0.0
    for a, b in ivs:
        if t < a:
            return off
        if t <= b:
            return off + (t - a)
        off += b - a
    return off


AUDIO_FX = ("highpass=f=70,afftdn=nf=-25,"
            "acompressor=threshold=-20dB:ratio=3:attack=5:release=120,"
            "loudnorm=I=-14:TP=-1.5:LRA=11")


def _cut_part(src, ivs, out, afx):
    t0 = ivs[0][0]
    rel = [[a - t0, b - t0] for a, b in ivs]
    expr = "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in rel)
    # -t va antes de -i: si no, al quitar silencios se lee el video hasta el final
    run([FFMPEG, "-y", "-ss", f"{t0:.3f}", "-t", f"{rel[-1][1] + 0.05:.3f}", "-i", src,
         "-filter_complex",
         f"[0:v]fps={OUT_FPS},select='{expr}',setpts=N/{OUT_FPS}/TB[v];"
         f"[0:a]aselect='{expr}',asetpts=N/SR/TB{afx}[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "ultrafast",
         "-crf", "16", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", out])


def caption_place(s, OW, OH):
    if s.get("layout") == "dos" and not s.get("cams") and OH > OW * 1.2:
        # 2 pantallas: texto en la union y titulo pegado arriba, sin tapar las caras
        s["cap_y"] = s.get("cap_y") or 0.5
        s["title_y"] = s.get("title_y") or 0.055
    return s


def text_layers(clip, new_words, s, OW, OH, meme=False):
    """Titulo, marco, logo y emojis: [(rgba, x, y, desde, hasta)]."""
    s = caption_place(dict(s), OW, OH)
    layers = []
    hook = (clip.get("hook") or "").strip()
    if s["title_on"] and hook and not meme:
        import titulos
        img = render_title(hook, OW, s["brand_color"], s.get("title_style") or "caja",
                           titulos.options(s))
        ty = int(OH * (0.11 if OH > OW * 1.5 else 0.06))
        if s.get("title_y"):
            ty = int(min(max(0, OH * float(s["title_y"]) - img.shape[0] / 2), OH - img.shape[0]))
        t_end = s["title_secs"] if s["title_secs"] else 1e9
        layers += titulos.layers(img, (OW - img.shape[1]) // 2, ty, OW, OH,
                                 titulos.anim_of(s.get("title_style"), s.get("title_anim")), t_end)
    op = overlay_path()
    if s.get("overlay_on") and op:
        from PIL import Image
        layers.append((np.array(Image.open(op).convert("RGBA").resize((OW, OH), Image.LANCZOS)),
                       0, 0, 0, 1e9))
    lp = logo_path()
    if s["logo_on"] and lp:
        img = render_logo(lp, OW, s)
        la = max(0.05, min(1.0, float(s.get("logo_alpha") or 1)))
        if la < 1:
            img[..., 3] = (img[..., 3] * la).astype(np.uint8)
        m = int(OW * 0.04)
        pos = s.get("logo_pos", "tr")
        lx = m if pos.endswith("l") else OW - img.shape[1] - m
        ly = m if pos.startswith("t") else OH - img.shape[0] - m - (14 if s["progress"] else 0)
        layers.append((img, lx, ly, 0, 1e9))
    if s["emojis"] and s["captions"]:
        emap = clip.get("emojis") or {}
        size = int(OW * 0.13)
        ey = OH - caption_y(OW, OH) - int(OW * 0.11) - size
        last = -10.0
        for w in new_words:
            code = emap.get(bare(w["w"]))
            if code and w["s"] - last > 2.5 and os.path.exists(
                    os.path.join(EMOJI_DIR, code + ".png")):
                layers.append((emoji_img(code, size), (OW - size) // 2, ey, w["s"],
                               w["s"] + 1.1))
                last = w["s"]
    return layers


def render_clip(src, clip, words_all, folder, s, log, cancelled, progress):
    name = clip["name"]
    OW, OH = ASPECTS.get(s["aspect"], ASPECTS["9:16"])
    if s.get("_vivo"):   # vista previa del editor: a media resolucion
        OW, OH = OW // 2, OH // 2
    cs, ce = clip["start"], clip["end"]
    ws = clip_words(words_all, clip)
    work = os.path.join(folder, "_tmp")
    os.makedirs(work, exist_ok=True)
    cut = os.path.join(work, f"{name}_cut.mp4")
    afx = ("," + AUDIO_FX) if s["audio_enhance"] else ""
    if clip.get("segments"):
        groups = clip_intervals(ws, clip, s)
        parts = []
        for k, g in enumerate(groups):
            part = os.path.join(work, f"{name}_part{k}.mp4")
            _cut_part(src, g, part, "")
            parts.append(part)
            if cancelled():
                raise Cancelled()
        # unir los fragmentos (con un fundido de audio cortito para que no "pique")
        inp, chain = [], ""
        for k, part in enumerate(parts):
            inp += ["-i", part]
            d = sum(b - a for a, b in groups[k])
            chain += (f"[{k}:a]afade=t=in:d=0.04,afade=t=out:st={max(0, d - 0.06):.3f}:d=0.06"
                      f"[a{k}];")
        chain += "".join(f"[{k}:v][a{k}]" for k in range(len(parts)))
        chain += f"concat=n={len(parts)}:v=1:a=1[v][a0x]"
        chain += f";[a0x]anull{afx}[a]"
        run([FFMPEG, "-y", *inp, "-filter_complex", chain, "-map", "[v]", "-map", "[a]",
             "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-c:a", "aac",
             "-b:a", "192k", "-ar", "48000", cut])
        ivs = flat(groups)
        rmap = remap_any
    else:
        ivs = keep_intervals(ws, cs, ce, s["remove_silence"], s["remove_fillers"])
        _cut_part(src, ivs, cut, afx)
        rmap = remap
    if cancelled():
        raise Cancelled()

    import extras
    vo_text = (s.get("vo_text") or "").strip()
    if not vo_text and s.get("vo_hook"):
        vo_text = (clip.get("hook") or "").strip().rstrip(".…").strip()
    vo_info = None
    if vo_text:
        try:
            cut, d = extras.add_voiceover(cut, vo_text, s, work, name, log, cancelled)
            vo_info = {"text": vo_text, "secs": round(d, 1)}
        except Cancelled:
            raise
        except Exception as e:  # noqa: BLE001
            log(f"  No se pudo crear la voz en off: {str(e)[:150]}")

    new_words = [{"w": w["w"], "s": rmap(w["s"], ivs), "e": rmap(w["e"], ivs)}
                 for w in ws if not (s["remove_fillers"] and bare(w["w"]) in FILLERS)]
    total_dur = sum(b - a for a, b in ivs) if clip.get("segments") else remap(ce + 1, ivs)
    keywords = clip.get("keywords") or []
    import montaje
    s = dict(s)
    base_dur = total_dur
    cut, new_words, total_dur, tl, fulls, t_end_main = montaje.build(
        cut, new_words, total_dur, s, work, name, log)
    moved = montaje.move_pins(s, clip.get("timeline"), tl)
    if cancelled():
        raise Cancelled()
    # los memes con pausa y el cierre no llevan B-roll, reacciones ni zoom encima
    solid = [(a - 0.05, b + 0.05) for _, a, b in fulls]
    if tl["intro"]:
        solid.append((0, tl["intro"] + 0.3))
    s = caption_place(s, OW, OH)
    subs = f"{name}.ass"
    if s["captions"]:
        write_ass(os.path.join(work, subs), new_words, s, keywords, OW, OH)

    # capas: titulo, logo, emojis
    layers = []  # (rgba, x, y, t0, t1)
    hook = (clip.get("hook") or "").strip()
    import memes
    meme = None
    if (s.get("meme") or "ninguno") in ("caja", "clasico", "etiqueta"):
        top, bottom = s.get("meme_top") or "", s.get("meme_bottom") or ""
        if not top.strip() and not bottom.strip():   # sin texto: proponer uno solo
            sug, _ = memes.rule_suggestions(new_words, hook)
            pick = next((x for x in sug if x["layout"] == s["meme"]), sug[0] if sug else None)
            if pick:
                top, bottom = pick["top"], pick["bottom"]
        meme = memes.Layout(s["meme"], top, bottom, OW, OH)
        if not meme.active:
            meme = None
        else:
            layers += [(im, x, y, 0, 1e9) for im, x, y in meme.layers]
    layers += text_layers(clip, new_words, s, OW, OH, meme=meme is not None)

    box = content_box(cut)
    bx0, by0, bx1, by1 = box
    mode, cam, fps, W, H = speaker_track(cut, box, (OW, OH), s["layout"],
                                         float(s.get("crop_x", 0.5)))
    cams = montaje.Cameras(cut, box, s, t_end_main, mode, cam, fps, W, H, OW, OH, log)
    broll_plan, broll = [], []
    try:
        broll_plan = extras.plan_broll(clip, new_words, t_end_main, s, OW, OH, log, cancelled)
        broll_plan = [x for x in broll_plan if not any(a < x[2] and x[1] < b for a, b in solid)]
        broll = [extras.BrollSource(p, a, b, OW, OH, fps) for p, a, b, _ in broll_plan]
    except Cancelled:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"  B-roll omitido: {str(e)[:150]}")
    import reacciones
    react_plan, reacts = [], []
    react_style = s.get("react_style") or "corte"
    try:
        react_plan = reacciones.plan(clip, new_words, t_end_main, s,
                                     busy=[(a, b) for _, a, b, _ in broll_plan] + solid, log=log)
        if react_plan:
            cut = reacciones.mix_audio(cut, react_plan, s, work, name)
            reacts = [reacciones.ReactSource(it, a, b, fps) for it, a, b, _ in react_plan]
    except Cancelled:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"  Reacciones omitidas: {str(e)[:150]}")
        react_plan, reacts = [], []
    fx_plan, fxs = [], []
    try:
        fx_plan = memes.plan_fx(clip, new_words, t_end_main, s,
                                busy=solid + [(a, b) for _, a, b, _ in broll_plan] +
                                     [(a, b) for _, a, b, _ in react_plan], log=log)
        if fx_plan:
            cut = memes.mix_sfx(cut, fx_plan, s, work, name)
            fxs = [memes.FxState(*f) for f in fx_plan]
    except Cancelled:
        raise
    except Exception as e:  # noqa: BLE001
        log(f"  Efectos omitidos: {str(e)[:150]}")
        fx_plan, fxs = [], []
    zooms = montaje.plan_zooms(new_words, t_end_main, s, keywords,
                               busy=[(a, b) for _, a, b, _ in broll_plan + react_plan] + solid)
    zoomer = montaje.Zoomer(zooms)
    cut = montaje.transition_sounds(cut, tl, zooms, s, work, name)
    try:
        cut = montaje.add_music(cut, s, work, name, total_dur, log)
    except Exception as e:  # noqa: BLE001
        log(f"  Música omitida: {str(e)[-150:]}")
    full_src = [montaje.FullSource(it, a, b, fps, OW, OH) for it, a, b in fulls]
    cover, cover_cfg, cover_img = clip.get("cover_file"), clip.get("cover"), None
    if clip.get("cover") or s.get("cover_auto"):
        try:
            import portadas
            cover, cover_cfg, cover_img = portadas.make(src, clip, s, folder)
        except Exception as e:  # noqa: BLE001
            log(f"  Portada omitida: {str(e)[:150]}")
    out = os.path.join(folder, f"{name}.mp4")
    vf = []
    # el filtro ass no acepta rutas con ':' de unidad -> copiar fuentes junto al .ass
    if s["captions"]:
        fdir = os.path.join(work, "fonts")
        if not os.path.isdir(fdir):
            shutil.copytree(FONTS_DIR, fdir)
        vf = ["-vf", f"ass={subs}:fontsdir=fonts"]
    errlog_path = os.path.join(work, f"{name}_ffmpeg.log")
    errlog = open(errlog_path, "w", encoding="utf-8")
    ff = subprocess.Popen(
        [FFMPEG, "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{OW}x{OH}",
         "-r", f"{fps:.3f}", "-i", "-", "-i", os.path.basename(cut), "-map", "0:v",
         "-map", "1:a?", *vf, *video_encoder(), "-pix_fmt", "yuv420p", "-c:a", "copy",
         "-shortest", "-movflags", "+faststart", out],
        cwd=work, stdin=subprocess.PIPE, stderr=errlog, creationflags=NO_WINDOW)
    cap = cv2.VideoCapture(cut)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    bar_c = hex_rgb(s["brand_color"])[::-1]
    thumb = os.path.join(folder, f"{name}.jpg")
    i = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            t = i / fps
            solo = next((f_ for f_ in full_src if f_.t0 - 1e-3 <= t < f_.t1), None)
            img = (solo.apply(None, t) if solo else
                   cams.compose(frame[by0:by1, bx0:bx1], i))
            if img is None:
                img = np.zeros((OH, OW, 3), np.uint8)
            if not solo:
                if s.get("look") not in (None, "", "ninguno"):
                    img = montaje.grade(img, s["look"])
                if zooms:
                    img = zoomer.apply(img, t)
            if tl["intro"]:
                img = montaje.intro_image(img, t, tl["intro"], s)
            if broll:
                img = extras.apply_broll(img, broll, t)
            if fxs:
                img = memes.apply_fx(img, fxs, t)
            if reacts:
                img = reacciones.apply(img, reacts, t, react_style, OW, OH)
            if meme is not None:
                img = meme.wrap(img)
            for rgba, lx, ly, a, b in layers:
                if a <= t < b and t < t_end_main:
                    fade = min(1.0, (t - a) / 0.12) if 0.2 < b - a < 1.2 else 1.0  # emojis
                    blend(img, rgba, lx, ly, fade)
            if s["progress"]:
                pw = int(OW * min(1.0, t / max(total_dur, 0.1)))
                img[OH - 12:OH, :pw] = bar_c
            if cover_img is not None and s.get("cover_first") and i < 3:
                img = cover_img
            if i == int(min(total, t_end_main * fps) * 0.3):
                tw = 360
                cv2.imwrite(thumb, cv2.resize(img, (tw, int(tw * OH / OW))))
            ff.stdin.write(img.tobytes())
            i += 1
            if i % 30 == 0:
                progress(i / total)
                if cancelled():
                    raise Cancelled()
    except BrokenPipeError:
        pass
    finally:
        cap.release()
        for b_ in broll + reacts + full_src:
            b_.close()
        try:
            ff.stdin.close()
        except OSError:
            pass
        ff.wait()
        errlog.close()
    if ff.returncode != 0:
        with open(errlog_path, encoding="utf-8") as f:
            raise RuntimeError("Error al exportar el clip:\n" + f.read()[-1500:])
    if not os.path.exists(thumb):
        cap = cv2.VideoCapture(out)
        ok, fr = cap.read()
        cap.release()
        if ok:
            cv2.imwrite(thumb, cv2.resize(fr, (360, int(360 * OH / OW))))
    return {"file": f"{name}.mp4", "thumb": f"{name}.jpg", "layout": mode,
            "aspect": s["aspect"], "final_duration": round(total_dur, 1),
            "version": int(time.time()),
            "broll": [{"word": k, "t": round(a, 1), "file": os.path.basename(p)}
                      for p, a, _, k in broll_plan],
            "reactions": [{"id": it["id"], "t": round(a, 2), "secs": round(b - a, 2),
                           "emotion": e, "title": it.get("title", ""),
                           "thumb": it.get("thumb", ""), "risk": it.get("risk", False)}
                          for it, a, b, e in react_plan],
            "meme": meme.info() if meme is not None else None,
            "fx": [{"type": k, "t": round(a, 2), "sfx": sfx} for k, a, _, sfx in fx_plan],
            "voiceover": vo_info,
            "timeline": tl, "base_duration": round(base_dur, 2), "zooms": zooms,
            "cams": cams.info(), "cover_file": cover, "cover": cover_cfg,
            **({"words_at": [{"w": w["w"], "s": round(w["s"], 3), "e": round(w["e"], 3)}
                             for w in new_words], "main_end": round(t_end_main, 2)}
               if s.get("_vivo") else {}),
            "captions_at": [{"t": round(ch[0]["s"], 2), "e": round(ch[-1]["e"], 2),
                             "w": " ".join(x["w"] for x in ch)}
                            for ch in chunk_words(new_words, 4)],
            **({"overrides": {**(clip.get("overrides") or {}), **moved}} if moved else {})}


# ============================================================== Premiere
def export_premiere(project, clip, words_all, folder):
    """XML (Final Cut 7, lo abre Premiere) con los cortes sobre el video original
    + SRT de subtitulos. Devuelve la ruta del .zip."""
    import zipfile
    s = settings_for(project, clip)
    src = project["source_path"]
    info = probe(src)
    fps = info["fps"]
    tb = int(round(fps))
    ntsc = "TRUE" if abs(fps - tb) > 0.01 else "FALSE"
    OW, OH = ASPECTS.get(s["aspect"], ASPECTS["9:16"])
    ws = clip_words(words_all, clip)
    ivs = flat(clip_intervals(ws, clip, s))
    rmap = remap_any if clip.get("segments") else remap
    src_frames = int(info["duration"] * fps)
    fname = os.path.basename(src)
    url = "file://localhost/" + src.replace("\\", "/").replace(" ", "%20").lstrip("/")
    scale = 100.0
    if info["width"] and info["height"]:
        scale = round(100.0 * max(OW / info["width"], OH / info["height"]), 2)
    rate = f"<rate><timebase>{tb}</timebase><ntsc>{ntsc}</ntsc></rate>"
    file_def = (f'<file id="file-1"><name>{xml_escape(fname)}</name>'
                f"<pathurl>{xml_escape(url)}</pathurl>{rate}<duration>{src_frames}</duration>"
                "<media><video><samplecharacteristics>"
                f"<width>{info['width']}</width><height>{info['height']}</height>"
                "</samplecharacteristics></video><audio><channelcount>2</channelcount>"
                "</audio></media></file>")
    v_items, a_items = [], []
    pos = 0
    for k, (a, b) in enumerate(ivs):
        fin, fout = int(round(a * fps)), int(round(b * fps))
        if fout <= fin:
            continue
        length = fout - fin
        fdef = file_def if k == 0 else '<file id="file-1"/>'
        motion = ("<filter><effect><name>Basic Motion</name><effectid>basic</effectid>"
                  "<effectcategory>motion</effectcategory><effecttype>motion</effecttype>"
                  "<mediatype>video</mediatype><parameter><parameterid>scale</parameterid>"
                  f"<name>Scale</name><valuemin>0</valuemin><valuemax>1000</valuemax>"
                  f"<value>{scale}</value></parameter></effect></filter>")
        v_items.append(f'<clipitem id="v{k}"><name>{xml_escape(fname)}</name>'
                       f"<duration>{src_frames}</duration>{rate}<start>{pos}</start>"
                       f"<end>{pos + length}</end><in>{fin}</in><out>{fout}</out>{fdef}"
                       f"{motion}</clipitem>")
        a_items.append(f'<clipitem id="a{k}"><name>{xml_escape(fname)}</name>'
                       f"<duration>{src_frames}</duration>{rate}<start>{pos}</start>"
                       f"<end>{pos + length}</end><in>{fin}</in><out>{fout}</out>"
                       '<file id="file-1"/><sourcetrack><mediatype>audio</mediatype>'
                       "<trackindex>1</trackindex></sourcetrack></clipitem>")
        pos += length
    seq_name = xml_escape(f"Master Clip - {clip.get('title', clip['name'])}"[:80])
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE xmeml>\n<xmeml version="5">'
           f'<sequence id="seq-1"><name>{seq_name}</name><duration>{pos}</duration>{rate}'
           "<media><video><format><samplecharacteristics>"
           f"{rate}<width>{OW}</width><height>{OH}</height>"
           "<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>"
           f"<track>{''.join(v_items)}</track></video>"
           f"<audio><track>{''.join(a_items)}</track></audio></media></sequence></xmeml>")
    base = clip["name"]
    xml_path = os.path.join(folder, f"{base}_premiere.xml")
    with open(xml_path, "w", encoding="utf-8") as f:
        f.write(xml)
    srt_words = [{"w": w["w"], "s": rmap(w["s"], ivs), "e": rmap(w["e"], ivs)}
                 for w in ws if not (s["remove_fillers"] and bare(w["w"]) in FILLERS)]
    srt_path = os.path.join(folder, f"{base}.srt")
    write_srt(srt_path, srt_words)
    zpath = os.path.join(folder, f"{base}_premiere.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(xml_path, os.path.basename(xml_path))
        z.write(srt_path, os.path.basename(srt_path))
        z.writestr("COMO_ABRIR.txt",
                   "1. En Premiere: Archivo > Importar > " + os.path.basename(xml_path) +
                   "\n2. Se crea una secuencia con los cortes ya hechos sobre tu video "
                   "original.\n3. Arrastra " + os.path.basename(srt_path) +
                   " a la secuencia para los subtitulos.\n"
                   "Nota: ajusta la posicion horizontal del video si hace falta.\n")
    return zpath


# ============================================================== proyectos
def project_dir(pid):
    return os.path.join(PROJECTS, os.path.basename(pid))


def load_project(pid):
    with open(os.path.join(project_dir(pid), "proyecto.json"), encoding="utf-8") as f:
        return json.load(f)


def save_project(p):
    folder = project_dir(p["id"])
    tmp = os.path.join(folder, "proyecto.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(p, f, ensure_ascii=False, indent=1)
    os.replace(tmp, os.path.join(folder, "proyecto.json"))


def load_words(pid):
    with open(os.path.join(project_dir(pid), "transcripcion.json"), encoding="utf-8") as f:
        return json.load(f)["words"]


def _logger(job):
    def log(msg):
        job["log"].append(f"{time.strftime('%H:%M:%S')}  {msg}")
    return log


def _stager(job):
    def stage(name, lo, hi):
        job["stage"] = name

        def p(f):
            job["progress"] = round(lo + (hi - lo) * max(0.0, min(1.0, f)), 1)
        p(0)
        return p
    return stage


def clip_range(clip):
    if clip.get("segments"):
        return " + ".join(f"{fmt_time(a)}-{fmt_time(b)}" for a, b in clip["segments"])
    return f"{fmt_time(clip['start'])} - {fmt_time(clip['end'])}"


def exact_overrides(ov, exact):
    """Tiempos exactos: no quitar silencios, salvo que las indicaciones lo pidan."""
    return {**({"remove_silence": False, "remove_fillers": False} if exact else {}), **ov}


def new_clip(name, segs, words_all, title="", hook="", overrides=None, kind="manual", topic=""):
    """Clip hecho a pedido (indicaciones o resumen), con uno o varios fragmentos."""
    segs = [[round(float(a), 2), round(float(b), 2)] for a, b in segs]
    clip = {"name": name, "kind": kind, "score": 0, "label": "", "reasons": [], "ai": False,
            "start": min(a for a, _ in segs), "end": max(b for _, b in segs),
            "overrides": dict(overrides or {})}
    if len(segs) > 1:
        clip["segments"] = segs
    text = " ".join(w["w"] for w in clip_words(words_all, clip))
    title = (title or "").strip() or (make_title(text[:90], text) if text else name)
    clip.update(text=text, title=title[:200], hook=(hook or make_hook(title))[:120],
                description=title[:200], keywords=auto_keywords(text),
                hashtags=auto_hashtags(text, load_brand().get("hashtags", "")),
                why=(f"Junta {len(segs)} momentos sobre «{topic}» en un solo relato."
                     if kind == "story" else "Cortado según tus indicaciones."))
    clip["emojis"] = auto_emojis(clip["keywords"])
    return clip


def run_new(job):
    """Exporta clips nuevos (job["new"]) dentro de un proyecto que ya existe."""
    log, stage = _logger(job), _stager(job)
    cancelled = lambda: job.get("cancel", False)  # noqa: E731
    pid = job["project"]
    try:
        job["status"] = "running"
        words = load_words(pid)
        done, new = 0, job["new"]
        for k, clip in enumerate(new):
            project = load_project(pid)
            used = {c["name"] for c in project["clips"]}
            base, n = clip["name"], 1
            while f"{base}_{n:02d}" in used:
                n += 1
            clip["name"] = f"{base}_{n:02d}"
            p = stage(f"Creando {k + 1} de {len(new)}: {clip['title'][:50]}",
                      100 * k / len(new), 100 * (k + 1) / len(new))
            clip.update(render_clip(project["source_path"], clip, words, project_dir(pid),
                                    settings_for(project, clip), log, cancelled, p))
            clip["range"] = clip_range(clip)
            project = load_project(pid)
            project["clips"].append(clip)
            save_project(project)
            done += 1
        job.update(progress=100, stage="Terminado", status="done")
        log(f"{done} clips listos.")
    except Cancelled:
        job.update(status="cancelled", stage="Cancelado")
    except Exception as e:  # noqa: BLE001
        job.update(status="error", stage="Error", error=str(e))
        log("ERROR: " + str(e))
    finally:
        shutil.rmtree(os.path.join(project_dir(pid), "_tmp"), ignore_errors=True)


def nearest_aspect(info):
    r = (info["width"] or 16) / (info["height"] or 9)
    return min(ASPECTS, key=lambda k: abs(ASPECTS[k][0] / ASPECTS[k][1] - r))


def auto_count(seconds):
    """Mas o menos un clip por cada 5 minutos de video."""
    return max(3, min(20, int(round(seconds / 300)) + 1))


def _part(opts, duration):
    a = max(0.0, float(opts.get("desde") or 0))
    b = float(opts.get("hasta") or 0) or duration
    b = min(b, duration)
    return (a, b) if b - a >= 5 else (0.0, duration)


def run_analyze(job):
    """Trabajo completo: descargar/leer, transcribir, elegir momentos y exportar.

    opts["mode"]: clips (normal), subtitulos (video entero con subtitulos) o transcribir.
    Con job["resume"] continua un proyecto que se quedo a medias (project["plan"])."""
    opts = job["opts"]
    folder = job["folder"]
    mode = opts.get("mode") or "clips"
    log, stage = _logger(job), _stager(job)
    cancelled = lambda: job.get("cancel", False)  # noqa: E731
    project = {"id": job["id"], "title": job.get("title"), "created": job.get("created"),
               "opts": {k: v for k, v in opts.items()}, "clips": [], "status": "running"}
    if job.get("resume") or job.get("again"):   # conservar lo que ya habia
        old = load_project(job["id"])
        project = {**old, "opts": dict(opts), "status": "running"}
        project.pop("error", None)
        job["clips"] = list(project.get("clips") or [])
    try:
        job["status"] = "running"
        src = job.get("source")
        if job.get("url"):
            project["url"] = job["url"]
            save_project(project)
            pdl = stage("Descargando", 0, 10)
            src, title = download_url(job["url"], folder, log, pdl, cancelled)
            job["title"] = project["title"] = title
        info = probe(src)
        project.update(source_path=src, duration=info["duration"],
                       has_video=bool(info["width"]))
        job["duration"] = info["duration"]
        save_project(project)
        log(f"Video: {os.path.basename(src)} ({fmt_time(info['duration'])})")
        if not info["audio"]:
            raise RuntimeError("El video no tiene audio.")
        if mode != "transcribir" and not info["width"]:
            raise RuntimeError("Ese archivo es solo audio. Para clips hace falta un video; "
                               "puedes usarlo en «Transcribir».")

        cache = os.path.join(folder, "transcripcion.json")
        efile = os.path.join(folder, "energia.npy")
        if os.path.exists(cache) and os.path.exists(efile):
            with open(cache, encoding="utf-8") as f:
                words = json.load(f)["words"]
            energy = np.load(efile)
            log("Usando la transcripción guardada.")
        else:
            p = stage("Analizando audio", 10, 13)
            wav = os.path.join(folder, "_audio.wav")
            audio = extract_audio(src, wav)
            energy = energy_curve(audio)
            np.save(efile, energy)
            p(1)
            p = stage("Transcribiendo", 13, 98 if mode == "transcribir" else 50)
            words, lang = transcribe(audio, opts.get("whisper", "medium"),
                                     opts.get("language") or None, log, p, cancelled)
            with open(cache, "w", encoding="utf-8") as f:
                json.dump({"language": lang, "words": words}, f, ensure_ascii=False)
            del audio
            try:
                os.remove(wav)
            except OSError:
                pass
        orders = (opts.get("indicaciones") or "").strip()
        log(f"{len(words)} palabras transcritas.")

        if mode == "transcribir":
            if not words:
                raise RuntimeError("No se detectó voz.")
            import transcribir
            project["transcript"] = True
            project["chapters"] = transcribir.chapters_rules(words, info["duration"])
            project["status"] = "done"
            job.update(progress=100, stage="Terminado", status="done")
            log("Transcripción lista.")
            return
        if len(words) < 10 and not orders and mode != "subtitulos":
            raise RuntimeError("No se detectó suficiente voz en el video. Master Clip "
                               "necesita que alguien hable para encontrar momentos.")

        plan = project.pop("plan", None) if job.get("resume") else None
        if plan:
            log(f"Continúo donde quedó: faltan {len(plan)} clips.")
        elif mode == "subtitulos":
            a, b = _part(opts, info["duration"])
            clip = new_clip("completo", [[a, b]], words, project.get("title") or "",
                            kind="manual", overrides={
                                "remove_silence": False, "remove_fillers": False,
                                "title_on": False, "emojis": False, "broll": False,
                                "reacts": False, "meme": "ninguno", "meme_fx": False,
                                "intro": False, "zoom_auto": False, "layout": "auto",
                                "captions": True, "aspect": nearest_aspect(info)})
            clip["why"] = "Video completo con subtítulos."
            plan = [clip]
        elif orders:   # cortes pedidos por el usuario: no se elige nada solo
            import indicaciones
            stage("Leyendo tus indicaciones", 50, 52)
            r = indicaciones.resolve(orders, words, info["duration"], opts.get("reloj") or "",
                                     bool(opts.get("unir")), energy)
            for w in r["warnings"]:
                log("⚠ " + w)
            project["avisos"] = r["warnings"]
            if not r["clips"]:
                raise RuntimeError("No pude sacar ningún corte de tus indicaciones. "
                                   + " ".join(r["warnings"][:3]))
            log(f"{len(r['clips'])} cortes según tus indicaciones. Exportando...")
            plan = [new_clip("corte", c["segments"], words, c["title"],
                             overrides=exact_overrides(c["overrides"], opts.get("exacto", True)))
                    for c in r["clips"]]
        else:
            plan = choose_clips(words, energy, info, opts, log, stage, cancelled)
        used = {c["name"] for c in project["clips"]}
        for clip in plan:   # nombres libres, por si el proyecto ya tenia clips
            base = re.sub(r"_\d+$", "", clip["name"])
            if clip["name"] in used or clip["name"] in ("corte", "clip"):
                n = 1
                while f"{base}_{n:02d}" in used:
                    n += 1
                clip["name"] = f"{base}_{n:02d}"
            used.add(clip["name"])

        total = len(plan)
        project["plan"] = list(plan)
        save_project(project)
        for k, clip in enumerate(plan):
            lo, hi = 60 + 40 * k / total, 60 + 40 * (k + 1) / total
            pr = stage(f"Creando clip {k + 1} de {total}", lo, hi)
            info2 = render_clip(src, clip, words, folder, settings_for(project, clip),
                                log, cancelled, pr)
            clip.update(info2)
            clip["range"] = clip_range(clip)
            # recargar: el usuario pudo editar otro clip mientras tanto
            fresh = load_project(job["id"])
            project["clips"] = fresh.get("clips", []) + [clip]
            project["title"] = fresh.get("title") or project["title"]
            project["plan"] = plan[k + 1:]
            job["clips"] = list(project["clips"])
            save_project(project)
            log(f"Listo {clip['name']}: {info2['final_duration']} s")
        project.pop("plan", None)
        project["status"] = "done"
        job.update(progress=100, stage="Terminado", status="done")
        log("Todos los clips están listos.")
    except Cancelled:
        project["status"] = job["status"] = "cancelled"
        job["stage"] = "Detenido"
        log("Detenido. Puedes continuar cuando quieras desde Proyectos.")
    except Exception as e:  # noqa: BLE001
        project["status"] = job["status"] = "error"
        project["error"] = job["error"] = str(e)
        job["stage"] = "Error"
        log("ERROR: " + str(e))
    finally:
        shutil.rmtree(os.path.join(folder, "_tmp"), ignore_errors=True)
        if project.get("source_path") or project.get("url"):
            save_project(project)


def choose_clips(words, energy, info, opts, log, stage, cancelled):
    """Elige y titula los mejores momentos. Devuelve la lista de clips por exportar."""
    p = stage("Buscando los mejores momentos", 50, 52)
    a, b = _part(opts, info["duration"])
    if (a, b) != (0.0, info["duration"]):
        words = [w for w in words if w["s"] >= a and w["e"] <= b]
        log(f"Uso solo de {fmt_time(a)} a {fmt_time(b)}.")
        if len(words) < 10:
            raise RuntimeError("En esa parte del video casi no se habla.")
    n = int(opts.get("clips") or 0) or auto_count(b - a)
    topic = (opts.get("topic") or "").strip()
    cands = pick_moments(words, energy, n, float(opts.get("min_len", 25)),
                         float(opts.get("max_len", 75)), topic)
    if topic:
        log(f"Buscando momentos sobre: «{topic}»")
    top_raw = max(c["raw"] for c in cands) if cands else 1
    brand = load_brand()
    for c in cands:
        c["score"] = viral_score(c["raw"], top_raw)
        c["why"] = explain(c["parts"])
        c["title"] = make_title(c["hook_text"], c["text"])
        c["hook"] = make_hook(c["title"])
        c["description"] = c["title"]
        c["keywords"] = auto_keywords(c["text"])
        c["emojis"] = auto_emojis(c["keywords"])
        c["hashtags"] = auto_hashtags(c["text"], brand.get("hashtags", ""))
    import ia
    model = ia.active() if opts.get("use_ai", True) else None
    if model:
        stage("La IA está eligiendo y titulando", 52, 60)
        cands = ai_enrich(cands[: n * 2], model, log, topic, cancelled)
        for c in cands:
            if "ai_score" in c:
                c["score"] = int(round(0.35 * c["score"] + 0.65 * max(c["ai_score"], 40)))
                if "IA: alto potencial" not in c["reasons"] and c["ai_score"] >= 80:
                    c["reasons"] = ["IA: alto potencial"] + c["reasons"][:2]
            if topic and c.get("relevance", 10) < 5:
                c["score"] -= 30
            if brand.get("hashtags"):
                c["hashtags"] = auto_hashtags("", brand["hashtags"]) + [
                    h for h in c.get("hashtags", [])][:5]
    else:
        log("Sin IA activa: uso el análisis por reglas.")
    cands.sort(key=lambda c: c["score"], reverse=True)
    cands = cands[:n]
    if opts.get("solo_virales"):
        best = [c for c in cands if c["score"] >= 75] or cands[:1]
        if len(best) < len(cands):
            log(f"Solo virales: descarto {len(cands) - len(best)} momentos flojos.")
        cands = best
    p(1)
    log(f"{len(cands)} momentos elegidos. Exportando clips...")
    out = []
    for k, c in enumerate(cands, 1):
        clip = {"name": f"clip_{k:02d}", "title": c["title"], "hook": c["hook"],
                "description": c["description"], "hashtags": c["hashtags"],
                "keywords": c["keywords"], "emojis": c["emojis"],
                "score": max(1, min(99, c["score"])),
                "start": round(c["start"], 2), "end": round(c["end"], 2),
                "reasons": c["reasons"], "parts": c["parts"], "text": c["text"],
                "why": c.get("why", ""), "ai": "ai_score" in c, "overrides": {}}
        clip["label"] = score_label(clip["score"])
        out.append(clip)
    return out


def run_render(job):
    """Vuelve a exportar un clip con los cambios del editor."""
    log, stage = _logger(job), _stager(job)
    cancelled = lambda: job.get("cancel", False)  # noqa: E731
    pid, name = job["project"], job["clip"]
    try:
        job["status"] = "running"
        project = load_project(pid)
        clip = next(c for c in project["clips"] if c["name"] == name)
        words = load_words(pid)
        p = stage(f"Exportando {name}", 0, 100)
        log("Aplicando cambios y exportando...")
        info = render_clip(project["source_path"], clip, words, project_dir(pid),
                           settings_for(project, clip), log, cancelled, p)
        project = load_project(pid)  # recargar por si cambio algo mientras tanto
        clip = next(c for c in project["clips"] if c["name"] == name)
        clip.update(info)
        clip["range"] = clip_range(clip)
        save_project(project)
        job["clips"] = project["clips"]
        job.update(progress=100, stage="Terminado", status="done")
        log("Clip actualizado.")
    except Cancelled:
        job.update(status="cancelled", stage="Cancelado")
    except Exception as e:  # noqa: BLE001
        job.update(status="error", stage="Error", error=str(e))
        log("ERROR: " + str(e))
    finally:
        shutil.rmtree(os.path.join(project_dir(pid), "_tmp"), ignore_errors=True)
