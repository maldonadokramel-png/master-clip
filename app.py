"""Master Clip - servidor local con icono en la bandeja del sistema (Windows y Mac)."""
import itertools
import io
import json
import os
import queue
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
import extras
import reacciones
import memes
import resumen
import indicaciones
import estilos
from PIL import Image

import estudio
import titulos
import ia
import montaje
import portadas
import publicar
import transcribir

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
app.json.sort_keys = False  # las listas salen en su orden, no alfabetico
app.config["MAX_CONTENT_LENGTH"] = None
JOBS = {}
# cola: un trabajo pesado a la vez; los cambios del editor pasan antes que los videos nuevos
WORK_QUEUE = queue.PriorityQueue()
_SEQ = itertools.count()
os.makedirs(engine.PROJECTS, exist_ok=True)
threading.Thread(target=reacciones.clean_raw, daemon=True).start()
threading.Thread(target=estudio.clean_old, daemon=True).start()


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
    job["seq"] = next(_SEQ)
    JOBS[job["id"]] = job
    WORK_QUEUE.put((0 if job.get("kind") == "render" else 1, job["seq"], job["id"], fn))
    return job["id"]


def queue_worker():
    while True:
        _, _, jid, fn = WORK_QUEUE.get()
        job = JOBS.get(jid)
        if job is None:
            continue
        if job.get("cancel"):
            job.update(status="cancelled", stage="Cancelado")
            continue
        try:
            fn(job)
        except Exception as e:  # noqa: BLE001
            job.update(status="error", stage="Error", error=str(e))


threading.Thread(target=queue_worker, daemon=True).start()


@app.before_request
def only_local():
    """Solo la propia ventana puede usar la app: otra pagina web abierta en el PC no."""
    host = (request.host or "").rsplit(":", 1)[0]
    origin = request.headers.get("Origin")
    if host not in ("127.0.0.1", "localhost") or (
            origin and origin not in (URL, f"http://localhost:{PORT}")):
        abort(403)


def get_clip(p, name):
    clip = next((c for c in p.get("clips", []) if c["name"] == name), None)
    if clip is None:
        abort(404)
    return clip


# ------------------------------------------------------------------ paginas
@app.get("/")
def index():
    return send_from_directory(STATIC, "index.html")


@app.get("/api/ping")
def ping():
    return "master-clip"


@app.get("/api/status")
def status():
    return jsonify(gpu=engine.gpu_available(), ai=ia.active(),
                   mlx=engine.mlx_available(), apple=engine.apple_silicon(),
                   mac=engine.IS_MAC, version=extras.VERSION,
                   folder=engine.PROJECTS, voices=extras.VOICES,
                   styles=estilos.all_names(), my_styles=list(estilos.my_styles()),
                   fonts=sorted(estilos.FONT_FILES), intro_fx=montaje.INTRO_FX,
                   intro_trans=montaje.INTRO_TRANS, zooms=montaje.ZOOMS, looks=montaje.LOOKS,
                   cams=montaje.CAMS, title_styles=titulos.names(), title_anims=titulos.ANIMS, langs=ia.LANGS,
                   covers={k: {"name": v[0], "color": v[3], "accent": v[4]}
                           for k, v in portadas.DESIGNS.items()},
                   exports=transcribir.FORMATS,
                   aspects=list(engine.ASPECTS), defaults=engine.DEFAULTS)


@app.get("/api/queue")
def queue_list():
    out = [{"id": j["id"], "title": j.get("title"), "status": j["status"],
            "stage": j.get("stage"), "progress": j.get("progress", 0)}
           for j in sorted(JOBS.values(), key=lambda j: j.get("seq", 0))
           if j.get("kind") == "analyze" and j["status"] in ("queued", "running")]
    return jsonify(out)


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
        if pid in JOBS and JOBS[pid]["status"] in ("running", "queued"):
            return jsonify(error="Ese video ya está en proceso"), 409
        source = find_source(pid, folder)
        if not source:
            return jsonify(error=NO_SOURCE), 400
        url, title = None, data.get("title")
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
    if data.get("project") and os.path.exists(os.path.join(folder, "proyecto.json")):
        job["again"] = True   # otra pasada sobre un video ya transcrito
        job["title"] = title or engine.load_project(pid).get("title") or pid
    return jsonify(id=start_job(job, engine.run_analyze))


def find_source(pid, folder):
    try:
        src = engine.load_project(pid).get("source_path")
        if src and os.path.exists(src):
            return src
    except (OSError, ValueError):
        pass
    srcs = [f for f in os.listdir(folder) if f.startswith("fuente.")] \
        if os.path.isdir(folder) else []
    return os.path.join(folder, srcs[0]) if srcs else None


@app.post("/api/projects/<pid>/continuar")
def resume_job(pid):
    """Sigue un proyecto detenido, con error o interrumpido, sin repetir lo ya hecho."""
    if pid in JOBS and JOBS[pid]["status"] in ("running", "queued"):
        return jsonify(id=pid)
    p = engine.load_project(pid)
    folder = engine.project_dir(pid)
    src = find_source(pid, folder)
    if not src and not p.get("url"):
        return jsonify(error=NO_SOURCE), 400
    job = {"id": pid, "kind": "analyze", "folder": folder, "source": src,
           "url": None if src else p["url"], "title": p.get("title") or pid,
           "opts": p.get("opts") or {}, "created": p.get("created"), "resume": True}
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
            fix_status(pid, m)
            m["id"] = pid
            out.append(m)
    return jsonify(out)


def fix_status(pid, p):
    if pid in JOBS:
        p["status"] = JOBS[pid]["status"]
    elif p.get("status") in ("running", "queued"):
        p["status"] = "interrupted"   # la app se cerro a mitad del trabajo
    p["left"] = len(p.pop("plan", None) or [])


@app.get("/api/projects/<pid>")
def project(pid):
    try:
        p = engine.load_project(pid)
    except OSError:
        abort(404)
    fix_status(pid, p)
    for c in p.get("clips", []):
        c.setdefault("label", engine.score_label(c.get("score", 0)))
        if not c.get("why") and c.get("parts"):
            c["why"] = engine.explain(c["parts"])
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
    ws = estudio.timed_words(pid, clip, engine.settings_for(p, clip))
    return jsonify(text=" ".join(w["w"] for w in ws), words=ws)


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
    if "start" in data and "end" in data and not clip.get("segments"):
        s, e = float(data["start"]), float(data["end"])
        if e - s < 1:
            return jsonify(error="El clip es demasiado corto"), 400
        clip["start"], clip["end"] = round(max(0, s), 2), round(e, 2)
    if "segments" in data and clip.get("segments"):
        segs = _segs(data["segments"])
        if not segs:
            return jsonify(error="El clip se quedó sin fragmentos"), 400
        if segs != clip["segments"]:
            clip["segments"] = segs
            clip["start"], clip["end"] = min(a for a, _ in segs), max(b for _, b in segs)
            clip.pop("word_edits", None)
            clip.pop("edit_span", None)
            data.pop("text", None)
    if "text" in data:
        all_words = engine.load_words(pid)
        estudio.edit_text(all_words, clip, data["text"], data.get("span"))
    if "overrides" in data:
        ov = clip.setdefault("overrides", {})
        for k, v in data["overrides"].items():
            if k in engine.DEFAULTS:
                ov[k] = v
    if data.get("timeline"):   # los tiempos del editor ya siguen el montaje de la vista previa
        clip["timeline"] = data["timeline"]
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
            c.pop("edit_span", None)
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


@app.post("/api/projects/<pid>/kit")
def social_kit(pid):
    p = engine.load_project(pid)
    only = (request.get_json(silent=True) or {}).get("only")
    z = extras.build_kit(p, engine.project_dir(pid), only)
    return send_file(z, as_attachment=True, download_name=os.path.basename(z))


@app.get("/api/projects/<pid>/clips/<name>/social")
def social_texts(pid, name):
    p = engine.load_project(pid)
    clip = next((c for c in p["clips"] if c["name"] == name), None)
    if clip is None:
        abort(404)
    return jsonify(extras.platform_texts(clip))


@app.post("/api/open-upload/<target>")
def open_upload(target):
    """Abre la pagina de subida de la red elegida en el navegador normal."""
    url = extras.UPLOAD_URLS.get(target)
    if not url:
        abort(404)
    open_browser(url)
    return jsonify(ok=True)


@app.post("/api/projects/<pid>/clips/<name>/reveal")
def reveal_clip(pid, name):
    path = os.path.join(engine.project_dir(pid), os.path.basename(name) + ".mp4")
    if engine.IS_WIN and os.path.exists(path):
        subprocess.Popen(["explorer", "/select,", path])
    elif engine.IS_MAC and os.path.exists(path):
        subprocess.Popen(["open", "-R", path])
    else:
        engine.open_path(engine.project_dir(pid))
    return jsonify(ok=True)


# ------------------------------------------------------------------ marca
BRAND_EXTRA = ("broll_dir", "pexels_key", "giphy_key", "title_rules")
DEFAULT_BROLL = extras.DEFAULT_BROLL


@app.get("/api/brand")
def get_brand():
    b = dict(engine.DEFAULTS)
    b.update(engine.load_brand())
    b["has_logo"] = bool(engine.logo_path())
    b["has_overlay"] = bool(engine.overlay_path())
    b.setdefault("broll_dir", DEFAULT_BROLL)
    b.setdefault("pexels_key", "")
    b["broll_files"] = len(extras.local_broll_index(b["broll_dir"]))
    return jsonify(b)


@app.post("/api/brand")
def set_brand():
    data = request.get_json(force=True)
    b = engine.load_brand()
    for k, v in data.items():
        if k in engine.DEFAULTS or k in BRAND_EXTRA:
            b[k] = v
    if "broll_dir" in data:
        if data["broll_dir"] == DEFAULT_BROLL:
            os.makedirs(DEFAULT_BROLL, exist_ok=True)
        p = resolve_dir(str(data["broll_dir"]))
        if data["broll_dir"] and not p:
            return jsonify(error="No encuentro esa carpeta"), 400
        b["broll_dir"] = p or DEFAULT_BROLL
    if data.get("_manual"):
        b.pop("template", None)  # la marca ya no coincide con la plantilla elegida
    engine.save_brand(b)
    return jsonify(ok=True)


def resolve_dir(text):
    p = os.path.expanduser(text.strip().strip('"').strip("'"))
    return os.path.abspath(p) if p and os.path.isdir(p) else None


@app.post("/api/broll/open")
def open_broll():
    folder = engine.load_brand().get("broll_dir") or DEFAULT_BROLL
    os.makedirs(folder, exist_ok=True)
    readme = os.path.join(folder, "LEEME.txt")
    if not os.path.exists(readme):
        with open(readme, "w", encoding="utf-8") as f:
            f.write("Pon aquí fotos y videos para el B-roll automático.\n"
                    "Nómbralos con el tema: presupuesto.jpg, policia-patrulla.mp4, "
                    "lluvia.mp4...\nCuando una de esas palabras salga en un clip, Master Clip "
                    "mostrará ese archivo unos segundos.\nPuedes usar subcarpetas: "
                    "deportes/gol.mp4 también cuenta.\n")
    engine.open_path(folder)
    return jsonify(ok=True)


# ------------------------------------------------------------------ reacciones
@app.get("/api/reacciones")
def react_list():
    items, added = reacciones.scan_folders()
    b = engine.load_brand()
    return jsonify(items=items, added=added, folder=reacciones.REACT_DIR,
                   emotions={k: v["name"] for k, v in reacciones.EMOTIONS.items()},
                   suggest={k: v["search"] for k, v in reacciones.EMOTIONS.items()},
                   sources=reacciones.SOURCE_NAMES,
                   giphy=bool((b.get("giphy_key") or "").strip()),
                   pexels=bool((b.get("pexels_key") or "").strip()),
                   giphy_key=b.get("giphy_key", ""))


@app.get("/reacciones/<path:fname>")
def react_file(fname):
    return send_from_directory(reacciones.REACT_DIR, fname, conditional=True, max_age=0)


@app.get("/reacciones-raw/<rid>")
def react_raw(rid):
    p = reacciones.raw_path(rid)
    if not p:
        abort(404)
    return send_file(p, conditional=True, max_age=0)


@app.post("/api/reacciones/buscar")
def react_search():
    d = request.get_json(force=True)
    srcs = [s for s in (d.get("sources") or ["youtube", "giphy", "pexels"])
            if s in ("youtube", "giphy", "pexels")]
    res, notes = reacciones.search(d.get("q", ""), d.get("emotion", ""),
                                   bool(d.get("dominicano", True)), srcs)
    return jsonify(results=res, notes=notes)


@app.post("/api/reacciones/traer")
def react_fetch():
    d = request.get_json(force=True)
    url = (d.get("url") or "").strip()
    if not re.match(r"^https?://", url):
        return jsonify(error="Pega un enlace que empiece con http"), 400
    try:
        start = float(d.get("start") or 0)
    except ValueError:
        start = 0
    jid = reacciones.fetch(url, d.get("source", ""), d.get("title", ""), d.get("risk"), start)
    return jsonify(job=jid)


@app.get("/api/reacciones/jobs/<jid>")
def react_job(jid):
    j = reacciones.JOBS.get(jid)
    if not j:
        abort(404)
    return jsonify(j)


@app.post("/api/reacciones/subir")
def react_upload():
    fname = safe_name(os.path.basename(unquote(request.headers.get("X-Filename", "video.mp4"))))
    try:
        return jsonify(reacciones.save_upload(request.stream, fname))
    except Exception as e:  # noqa: BLE001
        return jsonify(error="No se pudo leer ese video: " + str(e)[:150]), 400


@app.post("/api/reacciones/guardar")
def react_save():
    d = request.get_json(force=True)
    try:
        it = reacciones.save_reaction(d.get("raw"), d.get("start", 0), d.get("end", 0),
                                      d.get("emotion"), d.get("title", ""), d.get("source", ""),
                                      d.get("url", ""), d.get("risk"))
    except ValueError as e:
        return jsonify(error=str(e)), 400
    except Exception as e:  # noqa: BLE001
        return jsonify(error="No se pudo guardar: " + str(e)[:150]), 500
    return jsonify(it)


@app.post("/api/reacciones/item/<rid>")
def react_update(rid):
    it = reacciones.update_item(rid, request.get_json(force=True))
    return jsonify(it) if it else abort(404)


@app.delete("/api/reacciones/item/<rid>")
def react_delete(rid):
    reacciones.delete_item(rid)
    return jsonify(ok=True)


@app.post("/api/reacciones/abrir")
def react_open():
    reacciones.scan_folders()
    engine.open_path(reacciones.REACT_DIR)
    return jsonify(ok=True)


@app.post("/api/reacciones/clave")
def react_key():
    b = engine.load_brand()
    b["giphy_key"] = (request.get_json(force=True).get("giphy_key") or "").strip()
    engine.save_brand(b)
    return jsonify(ok=True)


# ------------------------------------------------------------------ resumen con hilo
def _energy(pid):
    f = os.path.join(engine.project_dir(pid), "energia.npy")
    try:
        import numpy as np
        return np.load(f) if os.path.exists(f) else None
    except Exception:  # noqa: BLE001
        return None


@app.post("/api/projects/<pid>/resumen")
def story_plan(pid):
    d = request.get_json(force=True)
    try:
        r = resumen.build(engine.load_words(pid), _energy(pid), str(d.get("topic", ""))[:80],
                          float(d.get("target", 75)), int(d.get("max_segs", 5)), log=lambda m: None)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    return jsonify(r)


@app.get("/api/projects/<pid>/fuente")
def story_source(pid):
    p = engine.load_project(pid)
    src = p.get("source_path")
    if not src or not os.path.exists(src):
        abort(404)
    return send_file(src, conditional=True, max_age=0)


def _segs(raw):
    out = []
    for x in raw or []:
        a, b = (x["start"], x["end"]) if isinstance(x, dict) else x
        a, b = max(0.0, round(float(a), 2)), round(float(b), 2)
        if b - a >= 0.3:
            out.append([a, b])
    return out


def _source_ok(p):
    return bool(p.get("source_path")) and os.path.exists(p["source_path"])


NO_SOURCE = "No encuentro el video original de este proyecto (¿se movió o se borró?)."


@app.post("/api/projects/<pid>/crear")
def create_clips(pid):
    """Clips a pedido: resumen con hilo o cortes con indicaciones ya revisados."""
    d = request.get_json(force=True)
    p = engine.load_project(pid)
    if not _source_ok(p):
        return jsonify(error=NO_SOURCE), 400
    words_all, kind = engine.load_words(pid), "story" if d.get("kind") == "story" else "manual"
    new = []
    for c in d.get("clips") or []:
        segs = _segs(c.get("segments"))
        if not segs:
            continue
        ov = {k: v for k, v in (c.get("overrides") or {}).items() if k in engine.DEFAULTS}
        if kind == "manual":
            ov = engine.exact_overrides(ov, d.get("exacto", True))
        new.append(engine.new_clip("resumen" if kind == "story" else "corte", segs, words_all,
                                   str(c.get("title") or ""), str(c.get("hook") or ""), ov, kind,
                                   str(d.get("topic") or "")[:80]))
    if not new:
        return jsonify(error="No hay ningún fragmento para exportar."), 400
    jid = f"{pid}::nuevos::{next(_SEQ)}"
    start_job({"id": jid, "kind": "render", "project": pid, "new": new,
               "title": p.get("title")}, engine.run_new)
    return jsonify(job=jid)


@app.post("/api/indicaciones")
def orders_check():
    """Lee las indicaciones y dice que entendio (con proyecto: tiempos definitivos)."""
    d = request.get_json(force=True)
    text = str(d.get("text") or "")[:20000]
    words_all = dur = energy = None
    if d.get("project"):
        p = engine.load_project(d["project"])
        words_all, dur = engine.load_words(d["project"]), p.get("duration")
        energy = _energy(d["project"])
    return jsonify(indicaciones.resolve(text, words_all, dur, str(d.get("reloj") or ""),
                                        bool(d.get("unir")), energy))


# ------------------------------------------------------------------ memes
@app.get("/api/memes")
def memes_info():
    return jsonify(layouts=memes.LAYOUTS, fx={k: v[0] for k, v in memes.FX.items()},
                   fx_sfx={k: v[2] for k, v in memes.FX.items()}, sounds=memes.list_sounds(),
                   ai=bool(ia.active()))


@app.post("/api/projects/<pid>/clips/<name>/memes")
def meme_suggest(pid, name):
    p = engine.load_project(pid)
    clip = next((c for c in p["clips"] if c["name"] == name), None)
    if clip is None:
        abort(404)
    ws = engine.clip_words(engine.load_words(pid), clip)
    use_ai = bool((request.get_json(silent=True) or {}).get("ai", True))
    return jsonify(memes.suggest(ws, clip.get("hook", ""), use_ai))


@app.get("/sonidos/<path:sname>")
def sound_file(sname):
    p = memes.sound_path(unquote(sname))
    if not p:
        abort(404)
    return send_file(p, max_age=0)


@app.post("/api/sonidos/abrir")
def sounds_open():
    memes.list_sounds()
    engine.open_path(memes.SOUNDS_DIR)
    return jsonify(ok=True)


# ------------------------------------------------------------------ plantillas
@app.get("/api/templates")
def templates():
    return jsonify(items=extras.list_templates(), active=engine.load_brand().get("template"))


@app.post("/api/templates")
def save_template():
    name = (request.get_json(force=True).get("name") or "").strip()
    if not name:
        return jsonify(error="Ponle un nombre"), 400
    extras.save_template(name)
    b = engine.load_brand()
    b["template"] = name[:40]
    engine.save_brand(b)
    return jsonify(ok=True)


@app.post("/api/templates/<tid>/apply")
def apply_template(tid):
    try:
        extras.apply_template(tid)
    except OSError:
        abort(404)
    return jsonify(ok=True)


@app.delete("/api/templates/<tid>")
def delete_template(tid):
    extras.delete_template(tid)
    return jsonify(ok=True)


# ------------------------------------------------------------------ voz en off
@app.post("/api/voice-preview")
def voice_preview():
    data = request.get_json(force=True)
    text = (data.get("text") or "").strip()[:400] or "Hola, así suena esta voz."
    out = os.path.join(engine.DATA_DIR, "_voz_prueba.wav")
    try:
        extras.synthesize(text, data.get("voice") or "", out, float(data.get("speed") or 1))
    except Exception as e:  # noqa: BLE001
        return jsonify(error="No se pudo generar la voz: " + str(e)[:150]), 500
    return send_file(out, mimetype="audio/wav", max_age=0)


# ------------------------------------------------------------------ IA local
@app.get("/api/ai")
def ai_status():
    return jsonify(extras.ai_status())


@app.post("/api/ai/install")
def ai_install():
    if extras.ollama_exe():
        extras.start_ollama()
        extras.pull_model()
    else:
        extras.install_ollama()
    return jsonify(ok=True)


@app.post("/api/ai/pull")
def ai_pull():
    extras.pull_model((request.get_json(silent=True) or {}).get("model"))
    return jsonify(ok=True)


# ------------------------------------------------------------------ actualizaciones
@app.get("/api/update")
def update_check():
    return jsonify(extras.check_update(request.args.get("force") == "1")
                   | {k: extras.UPDATE[k] for k in ("status", "progress", "msg")})


@app.post("/api/update/download")
def update_download():
    extras.download_update()
    return jsonify(ok=True)


@app.post("/api/update/install")
def update_install():
    if extras.UPDATE["status"] != "ready":
        return jsonify(error="La actualización aún no está descargada"), 409
    if any(j["status"] in ("running", "queued") for j in JOBS.values()):
        return jsonify(error="Espera a que terminen los videos en proceso"), 409
    if extras.install_update():
        threading.Timer(1.5, quit_all).start()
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


# ------------------------------------------------------------------ estilos de subtitulos
@app.get("/api/styles/<sid>/muestra")
def style_preview(sid):
    if sid not in estilos.all_names():
        abort(404)
    with _MUESTRA:
        path = estilos.preview(sid, request.args.get("anim") == "1")
    return send_file(path, conditional=True, max_age=3600)


_MUESTRA = threading.Semaphore(4)


@app.get("/api/titulos/<sid>/muestra")
def title_preview(sid):
    if sid not in titulos.names():
        abort(404)
    c = request.args.get("c", "")
    c = "#" + c if re.fullmatch(r"[0-9a-fA-F]{6}", c) else "#C8FF3D"
    text = request.args.get("t", "").strip()[:70] or "Esto nadie te lo contó"
    o = titulos.options({"title_font": request.args.get("f"), "title_size": request.args.get("z"),
                         "title_ink": "#" + request.args.get("i", ""),
                         "title_box": "#" + request.args.get("b", "")})
    if request.args.get("solo"):  # sin fondo, para la vista de la marca
        b = io.BytesIO()
        Image.fromarray(engine.render_title(text, 540, c, sid, o)).save(b, "PNG")
        b.seek(0)
        return send_file(b, mimetype="image/png", max_age=3600)
    return send_file(titulos.preview(sid, text, c, o), mimetype="image/jpeg", max_age=3600)


@app.post("/api/styles")
def style_save():
    d = request.get_json(force=True)
    if not str(d.get("name") or "").strip():
        return jsonify(error="Ponle un nombre"), 400
    sid = estilos.save_mine(str(d["name"]), {**engine.DEFAULTS, **(d.get("settings") or {})})
    return jsonify(id=sid, styles=estilos.all_names(), mine=list(estilos.my_styles()))


@app.delete("/api/styles/<sid>")
def style_delete(sid):
    estilos.delete_mine(sid)
    return jsonify(styles=estilos.all_names(), mine=list(estilos.my_styles()))


# ------------------------------------------------------------------ organizar clips
@app.post("/api/projects/<pid>/clips/<name>/marcar")
def clip_mark(pid, name):
    p = engine.load_project(pid)
    c = get_clip(p, name)
    d = request.get_json(force=True)
    for k in ("star", "published", "reviewed", "hidden"):
        if k in d:
            c[k] = bool(d[k])
    engine.save_project(p)
    return jsonify(ok=True)


@app.post("/api/projects/<pid>/titulo")
def rename_project(pid):
    title = str((request.get_json(force=True)).get("title") or "").strip()[:120]
    if not title:
        return jsonify(error="Escribe un nombre"), 400
    p = engine.load_project(pid)
    p["title"] = title
    engine.save_project(p)
    if pid in JOBS:
        JOBS[pid]["title"] = title
    return jsonify(ok=True)


@app.post("/api/mirar")
def peek_source():
    """Titulo, duracion y miniatura del enlace o la ruta, antes de empezar."""
    u = str(request.get_json(force=True).get("url") or "").strip()
    local = resolve_local(u)
    if not local and not re.match(r"https?://", u):
        return jsonify(error="No es un enlace ni un archivo"), 400
    try:
        return jsonify(estudio.peek(u, local))
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)[-200:]), 400


@app.delete("/api/projects/<pid>/clips/<name>")
def clip_delete(pid, name):
    p = engine.load_project(pid)
    c = get_clip(p, name)
    p["clips"] = [x for x in p["clips"] if x["name"] != name]
    engine.save_project(p)
    for f in (c.get("file"), c.get("thumb"), c.get("cover_file"), name + ".srt", name + ".txt"):
        try:
            if f:
                os.remove(os.path.join(engine.project_dir(pid), os.path.basename(f)))
        except OSError:
            pass
    return jsonify(ok=True)


# ------------------------------------------------------------------ portadas
def _cover_ctx(pid, name):
    p = engine.load_project(pid)
    if not _source_ok(p):
        raise ValueError(NO_SOURCE)
    c = get_clip(p, name)
    s = engine.settings_for(p, c)
    d = request.get_json(silent=True) or {}
    if d.get("aspect") in engine.ASPECTS:
        s["aspect"] = d["aspect"]
    cfg = portadas.settings(c, s)
    cfg.update({k: v for k, v in (d.get("cover") or {}).items() if k in portadas.KEYS})
    return p, c, s, cfg


@app.get("/api/projects/<pid>/clips/<name>/portada")
def cover_info(pid, name):
    try:
        p, c, s, cfg = _cover_ctx(pid, name)
    except ValueError as e:
        return jsonify(error=str(e)), 400
    if cfg["frame"] is None:
        cfg["frame"] = portadas.best_time(p["source_path"], c)
    return jsonify(cover=cfg, times=portadas.times(c, 8), file=c.get("cover_file"))


@app.post("/api/projects/<pid>/clips/<name>/portada/ver")
def cover_preview(pid, name):
    try:
        p, c, s, cfg = _cover_ctx(pid, name)
        img, _ = portadas.render(p["source_path"], c, s, engine.project_dir(pid), cfg, 0.5)
    except (ValueError, RuntimeError) as e:
        return jsonify(error=str(e)), 400
    import cv2
    return Response(cv2.imencode(".jpg", img)[1].tobytes(), mimetype="image/jpeg")


@app.post("/api/projects/<pid>/clips/<name>/portada")
def cover_save(pid, name):
    try:
        p, c, s, cfg = _cover_ctx(pid, name)
        c["cover"] = cfg
        c["cover_file"], _, _ = portadas.make(p["source_path"], c, s, engine.project_dir(pid))
    except (ValueError, RuntimeError) as e:
        return jsonify(error=str(e)), 400
    c["cover_version"] = int(time.time())
    engine.save_project(p)
    return jsonify(file=c["cover_file"], version=c["cover_version"])


@app.post("/api/projects/<pid>/clips/<name>/portada/fondo")
def cover_bg(pid, name):
    get_clip(engine.load_project(pid), name)
    import cv2
    import numpy as np
    img = cv2.imdecode(np.frombuffer(request.get_data(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return jsonify(error="No pude leer esa imagen"), 400
    fname = f"fondo_{int(time.time())}.jpg"
    portadas.save(img, os.path.join(engine.project_dir(pid), fname))
    return jsonify(image=fname)


# ------------------------------------------------------------------ musica, cierre y marco
MEDIA_DIRS = {"musica": (montaje.MUSIC_DIR, montaje.AUD_EXT, montaje.list_music),
              "cierre": (montaje.OUTRO_DIR, montaje.IMG_EXT + montaje.VID_EXT,
                         montaje.list_outros)}


@app.get("/api/medios")
def media_list():
    return jsonify(musica=montaje.list_music(), cierre=montaje.list_outros())


@app.post("/api/medios/<kind>")
def media_add(kind):
    folder, exts, lister = MEDIA_DIRS.get(kind) or abort(404)
    raw = os.path.basename(unquote(request.headers.get("X-Filename", "")))
    ext = os.path.splitext(raw)[1].lower()
    if ext not in exts:
        return jsonify(error="Ese tipo de archivo no sirve aquí"), 400
    os.makedirs(folder, exist_ok=True)
    fname = safe_name(os.path.splitext(raw)[0]) + ext
    with open(os.path.join(folder, fname), "wb") as f:
        shutil.copyfileobj(request.stream, f, 1024 * 1024)
    return jsonify(name=fname, items=lister())


@app.post("/api/medios/<kind>/abrir")
def media_open(kind):
    folder, _, lister = MEDIA_DIRS.get(kind) or abort(404)
    lister()
    engine.open_path(folder)
    return jsonify(ok=True)


@app.get("/medios/<kind>/<path:fname>")
def media_file(kind, fname):
    folder, _, _ = MEDIA_DIRS.get(kind) or abort(404)
    return send_from_directory(folder, fname, conditional=True, max_age=0)


@app.post("/api/brand/marco")
def set_overlay():
    import io
    from PIL import Image
    try:
        im = Image.open(io.BytesIO(request.get_data())).convert("RGBA")
    except Exception:  # noqa: BLE001
        return jsonify(error="Usa una imagen PNG"), 400
    if im.getchannel("A").getextrema()[0] > 200:
        return jsonify(error="Ese PNG no tiene partes transparentes y taparía el video."), 400
    im.save(os.path.join(engine.DATA_DIR, "marco.png"))
    return jsonify(ok=True)


@app.delete("/api/brand/marco")
def del_overlay():
    p = engine.overlay_path()
    if p:
        os.remove(p)
    return jsonify(ok=True)


@app.get("/brand/marco")
def overlay_file():
    return send_file(engine.overlay_path() or abort(404), max_age=0)


# ------------------------------------------------------------------ IA: proveedor, ideas, traducir
@app.get("/api/ia")
def ia_get():
    return jsonify(ia.status())


@app.post("/api/ia")
def ia_set():
    d = request.get_json(force=True)
    prov = d.get("provider")
    if prov not in ia.PROVIDERS:
        return jsonify(error="Proveedor desconocido"), 400
    if d.get("forget"):
        ia.save_keys({prov: None, prov + "_model": None, "provider": "local"})
        return jsonify(ia.status())
    models = []
    if prov != "local":
        key = str(d.get("key") or "").strip()
        try:
            models = ia.list_models(prov, key or None)
        except Exception as e:  # noqa: BLE001
            return jsonify(error=str(e)[:200]), 400
        if not models:
            return jsonify(error="Pega tu clave primero."), 400
        model = d.get("model") or ia.load_keys().get(prov + "_model")
        ch = {prov: key} if key else {}
        if model in models:
            ch.update({prov + "_model": model, "provider": prov})
        ia.save_keys(ch)
    else:
        ia.save_keys({"provider": "local"})
    return jsonify(ia.status() | {"models": models})


@app.get("/api/hardware")
def hardware():
    return jsonify(extras.hardware())


def _ideas(text, whole, plain=None):
    if len(text.split()) < 5:
        return jsonify(error="No hay texto suficiente."), 400
    if ia.active():
        try:
            return jsonify(ia.ideas(text, whole))
        except Exception as e:  # noqa: BLE001
            return jsonify(ia.ideas_rules(plain or text) | {"note": "La IA falló: " + str(e)[:160]})
    return jsonify(ia.ideas_rules(plain or text) | {
        "note": "Son ideas automáticas. Activa la IA (arriba) para títulos mejores."})


@app.post("/api/projects/<pid>/clips/<name>/ideas")
def clip_ideas(pid, name):
    c = get_clip(engine.load_project(pid), name)
    return _ideas(" ".join(w["w"] for w in engine.clip_words(engine.load_words(pid), c)), False)


@app.post("/api/projects/<pid>/clips/<name>/traducir")
def clip_translate(pid, name):
    p = engine.load_project(pid)
    c = get_clip(p, name)
    if not ia.active():
        return jsonify(error="Para traducir hace falta la IA. Actívala arriba (es gratis)."), 400
    lang = (request.get_json(force=True) or {}).get("lang")
    try:
        ws = ia.translate_words(engine.clip_words(engine.load_words(pid), c), lang)
    except Exception as e:  # noqa: BLE001
        return jsonify(error=str(e)[:200]), 400
    p = engine.load_project(pid)
    c = get_clip(p, name)
    c["word_edits"] = ws
    text = " ".join(w["w"] for w in ws)
    c["keywords"] = engine.auto_keywords(text)
    engine.save_project(p)
    return jsonify(text=text, keywords=c["keywords"])


# ------------------------------------------------------------------ transcripcion
@app.get("/api/projects/<pid>/transcripcion")
def transcript(pid):
    p = engine.load_project(pid)
    ws = engine.load_words(pid)
    if not p.get("chapters"):
        p["chapters"] = transcribir.chapters_rules(ws, p.get("duration") or 0)
    return jsonify(title=p.get("title"), duration=p.get("duration"), chapters=p["chapters"],
                   has_video=p.get("has_video", True), lines=transcribir.lines(ws),
                   ideas=p.get("ideas"))


@app.post("/api/projects/<pid>/capitulos")
def save_chapters(pid):
    p = engine.load_project(pid)
    out = []
    for line in str(request.get_json(force=True).get("text") or "").splitlines()[:60]:
        m = re.match(r"\s*(\d+(?::\d{1,2}){1,2})\s+(.+)", line)
        if m:
            out.append({"t": m.group(1), "title": m.group(2).strip()[:100]})
    p["chapters"] = out
    engine.save_project(p)
    return jsonify(chapters=out)


@app.get("/api/projects/<pid>/exportar/<fmt>")
def transcript_export(pid, fmt):
    if fmt not in transcribir.FORMATS:
        abort(404)
    path = transcribir.export(engine.load_project(pid), engine.load_words(pid), fmt,
                              engine.project_dir(pid))
    return send_file(path, as_attachment=True, download_name=os.path.basename(path), max_age=0)


@app.post("/api/projects/<pid>/ideas")
def project_ideas(pid):
    r = _ideas(transcribir.timed(engine.load_words(pid)), True,
               " ".join(w["w"] for w in engine.load_words(pid)))
    if isinstance(r, tuple):
        return r
    d = r.get_json()
    p = engine.load_project(pid)
    p["ideas"] = d
    if d.get("chapters"):
        p["chapters"] = d["chapters"]
    engine.save_project(p)
    return r


@app.get("/api/projects/<pid>/para-chat")
def chat_prompt(pid):
    """Texto listo para pegar en ChatGPT, Claude o Gemini (gratis, sin clave)."""
    text = transcribir.timed(engine.load_words(pid))
    if request.args.get("que") == "titulos":
        return jsonify(text=ia.ideas_prompt(text, True))
    return jsonify(text=ia.pick_prompt(text, int(request.args.get("n") or 8)))


# ------------------------------------------------------------------ publicaciones
def _tell(fn, *a):
    try:
        return jsonify(fn(*a) or {"ok": True})
    except (ValueError, RuntimeError) as e:
        return jsonify(error=str(e)), 400


@app.get("/api/publicaciones")
def pub_list():
    k = ia.load_keys()
    return jsonify(items=sorted(publicar.load(), key=lambda e: -(e.get("when") or e["created"])),
                   nets=publicar.NETS, zernio=bool(k.get("zernio")),
                   telegram=bool(k.get("telegram_token") and k.get("telegram_chat")))


@app.get("/api/publicaciones/cuentas")
def pub_accounts():
    try:
        return jsonify(accounts=publicar.accounts())
    except RuntimeError as e:
        return jsonify(error=str(e)), 400


@app.post("/api/publicaciones/conectar")
def pub_connect():
    d = request.get_json(force=True)
    old = ia.load_keys()
    ch = {k: str(d[k]).strip() for k in ("zernio", "telegram_token", "telegram_chat") if k in d}
    ia.save_keys(ch)
    if ch.get("zernio"):
        try:
            return jsonify(accounts=publicar.accounts())
        except RuntimeError as e:
            ia.save_keys({"zernio": old.get("zernio")})
            return jsonify(error=str(e)), 400
    return jsonify(ok=True)


@app.post("/api/projects/<pid>/clips/<name>/publicar")
def pub_create(pid, name):
    p = engine.load_project(pid)
    return _tell(publicar.create, p, get_clip(p, name), request.get_json(force=True))


@app.post("/api/projects/<pid>/clips/<name>/telegram")
def pub_telegram(pid, name):
    c = get_clip(engine.load_project(pid), name)
    return _tell(lambda: {"ok": publicar.telegram(
        os.path.join(engine.project_dir(pid), c["file"]), publicar.caption(c))})


@app.post("/api/publicaciones/<eid>/<act>")
def pub_action(eid, act):
    d = request.get_json(silent=True) or {}
    if act == "hora":
        return _tell(publicar.reschedule, eid, float(d.get("when") or 0))
    if act == "reintentar":
        return _tell(publicar.retry, eid)
    if act == "hecho":
        e = publicar.mark(eid, "publicado")
        if e:
            try:
                p = engine.load_project(e["project"])
                get_clip(p, e["clip"])["published"] = True
                engine.save_project(p)
            except Exception:  # noqa: BLE001
                pass
        return jsonify(ok=True)
    abort(404)


@app.delete("/api/publicaciones/<eid>")
def pub_delete(eid):
    return _tell(publicar.remove, eid)


# ------------------------------------------------------------------ vista en vivo del editor
_LIVE = threading.Lock()   # fuera de la cola: no espera a que termine otro video


def _live_base(job, p, clip, s, key):
    with _LIVE:
        if job.get("cancel"):
            job.update(status="cancelled", stage="Cancelado")
            return
        job["status"] = "running"
        try:
            estudio.make_base(p, clip, s, key, engine._logger(job),
                              lambda: job.get("cancel", False),
                              lambda f: job.update(progress=round(100 * f, 1)))
            job.update(status="done", progress=100, stage="Lista")
        except engine.Cancelled:
            job.update(status="cancelled", stage="Cancelado")
        except Exception as e:  # noqa: BLE001
            job.update(status="error", stage="Error", error=str(e)[-300:])


@app.post("/api/projects/<pid>/clips/<name>/vista")
def live_view(pid, name):
    """Vista con los cambios sin exportar. Si hay que rehacer la base devuelve {job}."""
    data = request.get_json(force=True)
    p = engine.load_project(pid)
    if not _source_ok(p):
        return jsonify(error=NO_SOURCE), 400
    clip, s = estudio.draft(p, get_clip(p, name), data)
    key = estudio.base_key(clip, s)
    info = estudio.base_info(pid, name, key)
    prefix = f"{pid}::{name}::vivo::"
    if info is None:
        jid = prefix + key
        for k, j in list(JOBS.items()):   # solo interesa el ultimo cambio
            if k.startswith(prefix) and k != jid and j["status"] in ("queued", "running"):
                j["cancel"] = True
        old = JOBS.get(jid)
        if old and old["status"] == "error":
            JOBS.pop(jid)
            return jsonify(error=old.get("error") or "No se pudo preparar la vista."), 500
        if not old or old["status"] not in ("queued", "running") or old.get("cancel"):
            job = JOBS[jid] = {"id": jid, "kind": "vivo", "project": pid, "clip": name, "log": [],
                               "clips": [], "status": "queued", "progress": 0,
                               "stage": "Preparando la vista"}
            threading.Thread(target=_live_base, args=(job, p, clip, s, key), daemon=True).start()
        return jsonify(job=jid)
    if data.get("warm"):
        return jsonify(ready=True)
    fname, words = estudio.make_view(
        p, clip, s, key, info,
        " ".join(w["w"] for w in engine.clip_words(engine.load_words(pid), clip)))
    out = {k: v for k, v in info.items() if k != "words_at"}
    out["captions_at"] = [{"t": round(c[0]["s"], 2), "e": round(c[-1]["e"], 2),
                           "w": " ".join(x["w"] for x in c)} for c in engine.chunk_words(words, 4)]
    out["words"] = estudio.timed_words(pid, {**clip, "timeline": info["timeline"]}, s)
    return jsonify(url=f"/vivo/{pid}/{name}/{fname}", base=f"{key}.mp4", **out)


@app.get("/vivo/<pid>/<name>/<fname>")
def live_file(pid, name, fname):
    return send_from_directory(estudio.live_dir(pid, name), fname, conditional=True, max_age=0)


def _clip_file(pid, name):
    clip = get_clip(engine.load_project(pid), name)
    b = os.path.basename(request.args.get("base") or "")
    path = os.path.join(estudio.live_dir(pid, name), b) if b else \
        os.path.join(engine.project_dir(pid), clip["file"])
    if not os.path.exists(path):
        abort(404)
    return clip, path


@app.get("/api/projects/<pid>/clips/<name>/onda")
def clip_wave(pid, name):
    return jsonify(estudio.clip_wave(_clip_file(pid, name)[1]))


@app.get("/api/projects/<pid>/clips/<name>/tira")
def clip_strip(pid, name):
    clip, path = _clip_file(pid, name)
    n = max(6, min(60, int(request.args.get("n", 20))))
    f = estudio.strip(path, float(request.args.get("d") or clip.get("final_duration") or 10), n)
    if not f:
        abort(404)
    return send_file(f, max_age=3600)


@app.get("/api/projects/<pid>/onda")
def project_wave(pid):
    w = estudio.source_wave(engine.load_project(pid))
    return jsonify(ready=w is not None, wave=w or [])


@app.get("/letras/<path:fname>")
def ui_font(fname):
    return send_from_directory(engine.FONTS_DIR, fname, max_age=86400)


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
    if os.environ.get("MC_SELFTEST"):
        res = extras.selftest()
        print(json.dumps(res, ensure_ascii=False, indent=1))
        with open(os.path.join(engine.DATA_DIR, "selftest.json"), "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        os._exit(1 if res["fallos"] else 0)
    if already_running():
        if not open_window():
            open_browser()
        return
    print(f"\n  MASTER CLIP {extras.VERSION} listo en {URL}\n")
    threading.Thread(target=extras.start_ollama, daemon=True).start()
    threading.Thread(target=extras.check_update, daemon=True).start()
    threading.Thread(target=publicar.worker, daemon=True).start()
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
