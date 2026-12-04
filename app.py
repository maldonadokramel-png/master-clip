"""Master Clip - servidor local con icono en la bandeja del sistema (Windows y Mac)."""
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from urllib.parse import unquote

import engine

os.makedirs(engine.DATA_DIR, exist_ok=True)
if sys.stdout is None or sys.stderr is None:  # exe sin consola
    _log = open(os.path.join(engine.DATA_DIR, "master_clip.log"), "a", encoding="utf-8",
                buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

from flask import Flask, Response, abort, jsonify, request, send_file, send_from_directory  # noqa: E402

PORT = int(os.environ.get("MC_PORT", "5577"))
URL = f"http://127.0.0.1:{PORT}"
STATIC = os.path.join(engine.APP_DIR, "static")
app = Flask(__name__, static_folder=STATIC, static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = None
JOBS = {}
QUEUE_LOCK = threading.Lock()  # un trabajo pesado a la vez
os.makedirs(engine.PROJECTS, exist_ok=True)


def safe_name(name):
    name = re.sub(r"[^\w\-. ]+", "", name, flags=re.UNICODE).strip() or "video"
    return name[:60]


def resolve_local(text):
    """Si el texto es una ruta de archivo del PC/Mac, la devuelve (tolera espacios raros)."""
    p = text.strip().strip('"').strip("'")
    if p.startswith("file://"):
        p = unquote(p[7:])
    if not (re.match(r"^[a-zA-Z]:[\\/]|^\\\\", p) or p.startswith("/") or p.startswith("~")):
        return None
    p = os.path.expanduser(p)
    if os.path.isfile(p):
        return os.path.abspath(p)
    folder, name = os.path.split(p)
    simple = lambda s: re.sub(r"[\s\u00a0\u202f]+", " ", s).lower()  # noqa: E731
    if os.path.isdir(folder):
        for f in os.listdir(folder):
            if simple(f) == simple(name):
                return os.path.join(folder, f)
    return None


def new_folder(label):
    pid = time.strftime("%Y%m%d_%H%M%S_") + safe_name(label).replace(" ", "_")[:30]
    folder = os.path.join(engine.PROJECTS, pid)
    os.makedirs(folder, exist_ok=True)
    return pid, folder


def start_job(job, fn):
    job.setdefault("log", [])
    job.setdefault("clips", [])
    job.setdefault("status", "queued")
    job.setdefault("stage", "En cola")
    job.setdefault("progress", 0)
    JOBS[job["id"]] = job

    def worker():
        with QUEUE_LOCK:
            if job.get("cancel"):
                job["status"] = "cancelled"
                return
            fn(job)

    threading.Thread(target=worker, daemon=True).start()
    return job["id"]


# ------------------------------------------------------------------ paginas
@app.get("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.get("/api/ping")
def ping():
    return "master-clip"


@app.get("/api/status")
def status():
    return jsonify(gpu=engine.gpu_available(), ai=engine.ollama_model(),
                   folder=engine.PROJECTS,
                   styles={k: v["name"] for k, v in engine.STYLES.items()},
                   aspects=list(engine.ASPECTS), defaults=engine.DEFAULTS)


# ------------------------------------------------------------------ crear clips
@app.post("/api/upload")
def upload():
    fname = safe_name(os.path.basename(unquote(request.headers.get("X-Filename", "video.mp4"))))
    pid, folder = new_folder(os.path.splitext(fname)[0])
    ext = os.path.splitext(fname)[1].lower() or ".mp4"
    path = os.path.join(folder, "fuente" + ext)
    with open(path, "wb") as f:
        while True:
            chunk = request.stream.read(8 * 1024 * 1024)
            if not chunk:
                break
            f.write(chunk)
    return jsonify(project=pid, path=path, title=os.path.splitext(fname)[0])


@app.post("/api/jobs")
def create_job():
    data = request.get_json(force=True)
    opts = data.get("opts", {})
    text = (data.get("url") or "").strip()
    if data.get("project"):
        pid = data["project"]
        folder = engine.project_dir(pid)
        srcs = [f for f in os.listdir(folder) if f.startswith("fuente.")] \
            if os.path.isdir(folder) else []
        if not srcs:
            abort(400)
        source, url, title = os.path.join(folder, srcs[0]), None, data.get("title")
    elif text and resolve_local(text):
        source = resolve_local(text)
        title = os.path.splitext(os.path.basename(source))[0]
        pid, folder = new_folder(title)
        url = None
    elif text:
        url, source, title = text, None, text
        pid, folder = new_folder("enlace")
    else:
        abort(400)
    job = {"id": pid, "kind": "analyze", "folder": folder, "source": source, "url": url,
           "title": title or pid, "opts": opts, "created": time.strftime("%Y-%m-%d %H:%M")}
    return jsonify(id=start_job(job, engine.run_analyze))


@app.get("/api/jobs/<jid>")
def job_status(jid):
    job = JOBS.get(jid)
    if not job:
        abort(404)
    return jsonify({k: job.get(k) for k in ("id", "kind", "title", "status", "stage",
                                             "progress", "clips", "error", "duration",
                                             "project")} | {"log": job["log"][-12:]})


@app.post("/api/jobs/<jid>/cancel")
def cancel(jid):
    if jid in JOBS:
        JOBS[jid]["cancel"] = True
    return jsonify(ok=True)


# ------------------------------------------------------------------ proyectos
@app.get("/api/projects")
def projects():
    out = []
    for pid in sorted(os.listdir(engine.PROJECTS), reverse=True):
        meta = os.path.join(engine.PROJECTS, pid, "proyecto.json")
        if os.path.exists(meta):
            try:
                with open(meta, encoding="utf-8") as f:
                    m = json.load(f)
            except (OSError, ValueError):
                continue
            if pid in JOBS:
                m["status"] = JOBS[pid]["status"]
            m["id"] = pid
            out.append(m)
    return jsonify(out)


@app.get("/api/projects/<pid>")
def project(pid):
    try:
        p = engine.load_project(pid)
    except OSError:
        abort(404)
    if pid in JOBS:
        p["status"] = JOBS[pid]["status"]
    for c in p.get("clips", []):
        c["settings"] = engine.settings_for(p, c)
        c["edited_text"] = bool(c.get("word_edits"))
        c.pop("word_edits", None)
    return jsonify(p)


@app.get("/api/projects/<pid>/clips/<name>/text")
def clip_text(pid, name):
    p = engine.load_project(pid)
    clip = next((c for c in p["clips"] if c["name"] == name), None)
    if clip is None:
        abort(404)
    ws = engine.clip_words(engine.load_words(pid), clip)
    return jsonify(text=" ".join(w["w"] for w in ws))


@app.delete("/api/projects/<pid>")
def delete_project(pid):
    if pid in JOBS and JOBS[pid]["status"] in ("running", "queued"):
        return jsonify(error="Está en proceso"), 409
    shutil.rmtree(engine.project_dir(pid), ignore_errors=True)
    JOBS.pop(pid, None)
    return jsonify(ok=True)


@app.get("/api/projects/<pid>/words")
def words(pid):
    a = float(request.args.get("from", 0))
    b = float(request.args.get("to", 1e9))
    ws = [w for w in engine.load_words(pid) if w["e"] >= a and w["s"] <= b]
    return jsonify(ws)


@app.get("/api/projects/<pid>/frame")
def frame(pid):
    p = engine.load_project(pid)
    t = float(request.args.get("t", 0))
    r = subprocess.run([engine.FFMPEG, "-v", "error", "-ss", f"{t:.2f}", "-i",
                        p["source_path"], "-frames:v", "1", "-vf", "scale=640:-2",
                        "-f", "image2", "-c:v", "mjpeg", "-"],
                       capture_output=True, creationflags=engine.NO_WINDOW)
    if r.returncode != 0:
        abort(500)
    return Response(r.stdout, mimetype="image/jpeg")


@app.post("/api/projects/<pid>/clips/<name>")
def save_clip(pid, name):
    """Guarda los cambios del editor y vuelve a exportar el clip."""
    data = request.get_json(force=True)
    p = engine.load_project(pid)
    clip = next((c for c in p["clips"] if c["name"] == name), None)
    if clip is None:
        abort(404)
    for k in ("title", "hook", "description"):
        if k in data:
            clip[k] = str(data[k])[:200]
    if "hashtags" in data:
        clip["hashtags"] = [h if h.startswith("#") else "#" + h
                            for h in re.split(r"[\s,]+", data["hashtags"]) if h]
    if "keywords" in data:
        clip["keywords"] = [engine.bare(k) for k in re.split(r"[\s,]+", data["keywords"])
                            if engine.bare(k)]
        clip["emojis"] = {k: v for k, v in (clip.get("emojis") or {}).items()
                          if k in clip["keywords"]} or engine.auto_emojis(clip["keywords"])
    if "start" in data and "end" in data:
        s, e = float(data["start"]), float(data["end"])
        if e - s < 1:
            return jsonify(error="El clip es demasiado corto"), 400
        clip["start"], clip["end"] = round(max(0, s), 2), round(e, 2)
    if "text" in data:
        all_words = engine.load_words(pid)
        base = engine.clip_words(all_words, clip)
        new_text = re.sub(r"\s+", " ", data["text"]).strip()
        if new_text and new_text != " ".join(w["w"] for w in base):
            clip["word_edits"] = engine.apply_text_edit(base, new_text)
    if "overrides" in data:
        ov = clip.setdefault("overrides", {})
        for k, v in data["overrides"].items():
            if k in engine.DEFAULTS:
                ov[k] = v
    engine.save_project(p)
    if data.get("render", True):
        jid = f"{pid}::{name}::{int(time.time())}"
        start_job({"id": jid, "kind": "render", "project": pid, "clip": name},
                  engine.run_render)
        return jsonify(job=jid)
    return jsonify(ok=True)


@app.post("/api/projects/<pid>/clips/<name>/reset-text")
def reset_text(pid, name):
    p = engine.load_project(pid)
    for c in p["clips"]:
        if c["name"] == name:
            c.pop("word_edits", None)
    engine.save_project(p)
    return jsonify(ok=True)


@app.get("/api/projects/<pid>/clips/<name>/premiere")
def premiere(pid, name):
    p = engine.load_project(pid)
    clip = next((c for c in p["clips"] if c["name"] == name), None)
    if clip is None:
        abort(404)
    z = engine.export_premiere(p, clip, engine.load_words(pid), engine.project_dir(pid))
    return send_file(z, as_attachment=True, download_name=os.path.basename(z))


@app.post("/api/open/<pid>")
def open_folder(pid):
    folder = engine.project_dir(pid)
    if os.path.isdir(folder):
        engine.open_path(folder)
    return jsonify(ok=True)


@app.post("/api/open-all")
def open_all():
    engine.open_path(engine.PROJECTS)
    return jsonify(ok=True)


@app.get("/media/<pid>/<path:fname>")
def media(pid, fname):
    return send_from_directory(engine.project_dir(pid), fname,
                               as_attachment=request.args.get("dl") == "1",
                               conditional=True, max_age=0)


# ------------------------------------------------------------------ marca
@app.get("/api/brand")
def get_brand():
    b = dict(engine.DEFAULTS)
    b.update(engine.load_brand())
    b["has_logo"] = bool(engine.logo_path())
    return jsonify(b)


@app.post("/api/brand")
def set_brand():
    data = request.get_json(force=True)
    b = engine.load_brand()
    for k, v in data.items():
        if k in engine.DEFAULTS:
            b[k] = v
    engine.save_brand(b)
    return jsonify(ok=True)


@app.post("/api/brand/logo")
def set_logo():
    fname = unquote(request.headers.get("X-Filename", "logo.png")).lower()
    ext = os.path.splitext(fname)[1]
    if ext not in (".png", ".jpg", ".jpeg", ".webp"):
        return jsonify(error="Usa una imagen PNG, JPG o WEBP"), 400
    for old in (".png", ".jpg", ".jpeg", ".webp"):
        try:
            os.remove(os.path.join(engine.DATA_DIR, "logo" + old))
        except OSError:
            pass
    with open(os.path.join(engine.DATA_DIR, "logo" + ext), "wb") as f:
        f.write(request.get_data())
    return jsonify(ok=True)


@app.delete("/api/brand/logo")
def del_logo():
    p = engine.logo_path()
    if p:
        os.remove(p)
    return jsonify(ok=True)


@app.get("/brand/logo")
def logo_file():
    p = engine.logo_path()
    if not p:
        abort(404)
    return send_file(p, max_age=0)


# ------------------------------------------------------------------ arranque
def open_browser(url=URL):
    """Abre la app en Chrome o Edge. En Windows el navegador predeterminado puede ser
    Internet Explorer, que no puede mostrar Master Clip."""
    if engine.IS_WIN:
        roots = [os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        cands = []
        for r in filter(None, roots):
            cands += [os.path.join(r, "Google", "Chrome", "Application", "chrome.exe"),
                      os.path.join(r, "Microsoft", "Edge", "Application", "msedge.exe")]
        for exe in cands:
            if os.path.isfile(exe):
                try:
                    subprocess.Popen([exe, url], creationflags=engine.NO_WINDOW)
                    return
                except OSError:
                    pass
    elif engine.IS_MAC and os.path.isdir("/Applications/Google Chrome.app"):
        subprocess.Popen(["open", "-a", "Google Chrome", url])
        return
    webbrowser.open(url)


def already_running():
    try:
        with urllib.request.urlopen(URL + "/api/ping", timeout=1.5) as r:
            return r.read() == b"master-clip"
    except Exception:  # noqa: BLE001
        return False


def tray_icon_image():
    from PIL import Image, ImageDraw
    s = 64
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, s - 1, s - 1], radius=15, fill=(200, 255, 61, 255))
    d.line([(15, 47), (15, 18), (32, 35), (49, 18), (49, 47)], fill=(11, 12, 15, 255),
           width=8, joint="curve")
    return img


def run_tray():
    import pystray

    def open_app(icon=None, item=None):
        open_browser()

    def open_folder_(icon=None, item=None):
        engine.open_path(engine.PROJECTS)

    def quit_app(icon, item=None):
        for j in JOBS.values():
            j["cancel"] = True
        icon.stop()
        os._exit(0)

    menu = pystray.Menu(
        pystray.MenuItem("Abrir Master Clip", open_app, default=True),
        pystray.MenuItem("Abrir carpeta de clips", open_folder_),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Salir", quit_app))
    icon = pystray.Icon("MasterClip", tray_icon_image(), "Master Clip", menu)

    def ready(ic):
        ic.visible = True
        if engine.IS_WIN:
            try:
                ic.notify("Master Clip está abierto. Búscalo aquí, junto al reloj.",
                          "Master Clip")
            except Exception:  # noqa: BLE001
                pass
    icon.run(setup=ready)


def find_window_engine():
    """Edge o Chrome instalados (en Windows se usan solo como motor de la ventana)."""
    if not engine.IS_WIN:
        return None
    roots = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    for sub in (("Microsoft", "Edge", "Application", "msedge.exe"),
                ("Google", "Chrome", "Application", "chrome.exe")):
        for r in filter(None, roots):
            p = os.path.join(r, *sub)
            if os.path.isfile(p):
                return p
    return None


def window_args(exe):
    prof = os.path.join(engine.DATA_DIR, "ventana")
    return [exe, f"--app={URL}", f"--user-data-dir={prof}", "--window-size=1340,900",
            "--no-first-run", "--no-default-browser-check", "--disable-extensions",
            "--disable-features=Translate,msEdgeSidebarV2,msUndersideButton",
            "--disable-sync", "--hide-crash-restore-bubble"]


def open_window():
    """Abre (otra) ventana de Master Clip. Devuelve el proceso o None."""
    exe = find_window_engine()
    if exe:
        try:
            return subprocess.Popen(window_args(exe), creationflags=engine.NO_WINDOW)
        except OSError:
            pass
    return None


def quit_all():
    for j in JOBS.values():
        j["cancel"] = True
    os._exit(0)


def run_window_windows():
    """Ventana propia (sin barra de direcciones ni pestañas). Al cerrarla, se cierra todo."""
    proc = open_window()
    if proc is None:
        return False
    proc.wait()
    # el perfil propio puede seguir vivo un instante (otra ventana abierta): esperar
    prof = os.path.join(engine.DATA_DIR, "ventana")
    for _ in range(3):
        time.sleep(1)
        if not _profile_in_use(prof):
            break
    quit_all()
    return True


def _profile_in_use(prof):
    """True si queda alguna ventana de Master Clip abierta (otra instancia del perfil)."""
    try:
        r = subprocess.run(["wmic", "process", "where", "name='msedge.exe' or name='chrome.exe'",
                            "get", "CommandLine"], capture_output=True, text=True,
                           creationflags=engine.NO_WINDOW, timeout=5)
        return prof.lower() in r.stdout.lower()
    except Exception:  # noqa: BLE001
        return False


def run_window_mac():
    """Ventana nativa de macOS (WebKit)."""
    try:
        import webview
    except ImportError:
        return False
    webview.create_window("Master Clip", URL, width=1340, height=900, min_size=(900, 640))
    webview.start()
    quit_all()
    return True


def main():
    if already_running():
        if not open_window():
            open_browser()
        return
    print(f"\n  MASTER CLIP listo en {URL}\n")
    server = threading.Thread(
        target=lambda: app.run(host="127.0.0.1", port=PORT, threaded=True,
                               use_reloader=False),
        daemon=True)
    server.start()
    for _ in range(50):  # esperar a que el servidor responda
        if already_running():
            break
        time.sleep(0.1)
    if os.environ.get("MC_NO_BROWSER"):
        server.join()
        return
    if engine.IS_WIN and run_window_windows():
        return
    if engine.IS_MAC and run_window_mac():
        return
    # sin motor de ventana: navegador + icono en la bandeja
    open_browser()
    if os.environ.get("MC_NO_TRAY"):
        server.join()
    else:
        run_tray()


if __name__ == "__main__":
    main()
