"""Master Clip - publicar y programar.

- Calendario gratis: a la hora elegida Master Clip avisa y deja el texto y el video a mano.
- Zernio (opcional, con la cuenta y la clave del usuario): publica o programa de verdad en
  Instagram, TikTok, YouTube y Facebook. Solo se sube el clip que el usuario envia.
- Telegram (opcional): manda el clip a un chat con el bot del usuario.
"""
import datetime as dt
import json
import os
import threading
import time
import urllib.error
import urllib.request
import uuid

import engine
import ia

FILE = os.path.join(engine.DATA_DIR, "publicaciones.json")
API = "https://api.zernio.com/v2"
NETS = {"instagram": "Instagram", "tiktok": "TikTok", "youtube": "YouTube", "facebook": "Facebook"}
_LOCK = threading.RLock()


def load():
    with _LOCK:
        try:
            with open(FILE, encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return []


def _save(items):
    with _LOCK:
        tmp = FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=1)
        os.replace(tmp, FILE)


def _update(eid, **k):
    with _LOCK:
        items = load()
        for x in items:
            if x["id"] == eid:
                x.update(k)
                _save(items)
                return x
    return None


# ============================================================== Zernio
def _z(method, path, body=None, timeout=60):
    key = ia.load_keys().get("zernio")
    if not key:
        raise RuntimeError("Falta tu clave de Zernio (Publicaciones › Conectar).")
    h = {"Authorization": "Bearer " + key, "User-Agent": "MasterClip"}
    if method == "POST":
        h["Idempotency-Key"] = str(uuid.uuid4())
    data = None
    if body is not None:
        data, h["Content-Type"] = json.dumps(body).encode(), "application/json"
    req = urllib.request.Request(API + path, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            m = json.loads(raw)
            m = m.get("error") or m.get("message") or m.get("detail") or m
            m = m.get("message", m) if isinstance(m, dict) else m
        except (ValueError, AttributeError):
            m = raw
        if e.code == 401:
            raise RuntimeError("Zernio no reconoce la clave. Revísala.") from e
        raise RuntimeError(f"Zernio respondió {e.code}: {str(m)[:200]}") from e
    except urllib.error.URLError as e:
        raise RuntimeError("No se pudo conectar con Zernio (¿sin internet?).") from e


def accounts():
    d = _z("GET", "/accounts?limit=100", timeout=20)
    return [{"id": a["id"], "platform": a.get("platform"),
             "name": a.get("username") or a.get("displayName") or a["id"],
             "ok": a.get("isActive", True) and not a.get("needsReconnection")}
            for a in d.get("data", []) if a.get("platform") in NETS]


def _upload(path, progress):
    size = os.path.getsize(path)
    ctype = "image/jpeg" if path.lower().endswith(".jpg") else "video/mp4"
    up = _z("POST", "/media/uploads", {"filename": os.path.basename(path), "contentType": ctype,
                                       "size": size})

    class Reader:
        def __init__(self):
            self.f, self.n = open(path, "rb"), 0

        def read(self, k=-1):
            b = self.f.read(k)
            self.n += len(b)
            progress(self.n / max(1, size))
            return b
    r = Reader()
    try:
        req = urllib.request.Request(up["uploadUrl"], data=r, method="PUT",
                                     headers={"Content-Type": ctype, "Content-Length": str(size)})
        with urllib.request.urlopen(req, timeout=900):
            pass
    finally:
        r.f.close()
    done = _z("POST", f"/media/uploads/{up['id']}/complete")
    return done.get("url") or up["url"]


def _body(e, video_url):
    c = e["texts"]
    plats = []
    for n in e["targets"]:
        o = {}
        if n["platform"] == "tiktok":
            # el usuario vio el clip y acepto en la app (texto junto al boton)
            o = {"draft": True} if e.get("tiktok_inbox") else {
                "privacyLevel": "PUBLIC_TO_EVERYONE", "allowComment": True, "allowDuet": True,
                "allowStitch": True, "contentPreviewConfirmed": True,
                "expressConsentGiven": True}
        elif n["platform"] == "youtube":
            o = {"title": c["title"][:100], "visibility": "public",
                 "madeForKids": False}
        elif n["platform"] == "facebook":
            o = {"contentType": "reel", "title": c["title"][:100]}
        plats.append({"platform": n["platform"], "accountId": n["id"],
                      **({"platformOptions": o} if o else {})})
    b = {"content": c["caption"], "title": c["title"][:100],
         "mediaItems": [{"type": "video", "url": video_url}], "platforms": plats}
    if e["mode"] == "borrador":
        b["isDraft"] = True
    elif e["mode"] == "ahora":
        b["publishNow"] = True
    else:
        b["scheduledFor"] = dt.datetime.fromtimestamp(e["when"]).astimezone().isoformat(
            timespec="seconds")
    return b


def _send(eid):
    e = next((x for x in load() if x["id"] == eid), None)
    if not e:
        return
    try:
        if e["mode"] == "programar" and e["when"] < time.time() + 60:
            raise RuntimeError("Esa hora ya pasó.")
        last = [0.0]

        def prog(f):
            if f - last[0] >= 0.02 or f >= 1:
                last[0] = f
                _update(eid, progress=round(100 * f))
        url = _upload(e["file"], prog)
        r = _z("POST", "/posts", _body(e, url))
        post = r.get("data") or r.get("post") or r
        _update(eid, zernio_id=post.get("id") or post.get("_id") or r.get("id"), progress=100,
                status={"ahora": "enviado", "programar": "programado",
                        "borrador": "borrador"}[e["mode"]], error="")
    except Exception as ex:  # noqa: BLE001
        _update(eid, status="error", error=str(ex)[:300])


def caption(clip):
    s = engine.load_brand()
    parts = [clip.get("title"), clip.get("description") if clip.get("description") !=
             clip.get("title") else "", " ".join(clip.get("hashtags") or []), s.get("footer")]
    return "\n\n".join(str(x).strip() for x in parts if x and str(x).strip())


def create(project, clip, d):
    """Nueva publicacion desde el editor. `via`: zernio o calendario."""
    path = os.path.join(engine.project_dir(project["id"]), clip.get("file") or "")
    if not clip.get("file") or not os.path.exists(path):
        raise ValueError("Primero exporta el clip.")
    mode = d.get("mode") if d.get("mode") in ("ahora", "programar", "borrador") else "programar"
    when = float(d.get("when") or 0)
    if mode == "programar" and when < time.time() + 60:
        raise ValueError("Elige una hora que no haya pasado.")
    via = "zernio" if d.get("via") == "zernio" else "calendario"
    e = {"id": uuid.uuid4().hex[:12], "via": via, "mode": mode, "when": when,
         "created": time.time(), "project": project["id"], "clip": clip["name"], "file": path,
         "thumb": clip.get("cover_file") or clip.get("thumb"), "progress": 0, "error": "",
         "tiktok_inbox": bool(d.get("tiktok_inbox")),
         "texts": {"title": str(d.get("title") or clip.get("title") or "")[:200],
                   "caption": str(d.get("caption") or caption(clip))[:2200]}}
    if via == "zernio":
        ids = set(d.get("accounts") or [])
        e["targets"] = [a for a in accounts() if a["id"] in ids]
        if not e["targets"]:
            raise ValueError("Elige al menos una red.")
        e["status"] = "subiendo"
    else:
        e["targets"] = [{"platform": n, "id": n, "name": NETS[n]} for n in d.get("nets") or []
                        if n in NETS]
        if not e["targets"]:
            raise ValueError("Elige al menos una red.")
        if mode != "programar":
            raise ValueError("El calendario gratis necesita día y hora.")
        e["status"] = "pendiente"
    with _LOCK:
        _save(load() + [e])
    if via == "zernio":
        threading.Thread(target=_send, args=(e["id"],), daemon=True).start()
    return e


def reschedule(eid, when):
    e = next((x for x in load() if x["id"] == eid), None)
    if not e:
        raise ValueError("No encuentro esa publicación.")
    if when < time.time() + 60:
        raise ValueError("Elige una hora que no haya pasado.")
    if e["via"] == "zernio" and e.get("zernio_id"):
        _z("PATCH", f"/posts/{e['zernio_id']}",
           {"scheduledFor": dt.datetime.fromtimestamp(when).astimezone().isoformat(
               timespec="seconds")})
        return _update(eid, when=when, status="programado", mode="programar")
    return _update(eid, when=when, mode="programar",
                   status="pendiente" if e["via"] == "calendario" else e["status"])


def remove(eid):
    e = next((x for x in load() if x["id"] == eid), None)
    if e and e["via"] == "zernio" and e.get("zernio_id") and e["status"] in ("programado",
                                                                             "borrador"):
        _z("DELETE", f"/posts/{e['zernio_id']}")
    with _LOCK:
        _save([x for x in load() if x["id"] != eid])


def retry(eid):
    e = next((x for x in load() if x["id"] == eid), None)
    if not e or e["status"] != "error":
        raise ValueError("Esa publicación no falló.")
    if e.get("zernio_id"):
        _z("POST", f"/posts/{e['zernio_id']}/retries")
        return _update(eid, status="enviado", error="")
    _update(eid, status="subiendo", error="", progress=0)
    threading.Thread(target=_send, args=(eid,), daemon=True).start()
    return e


def mark(eid, status):
    if status not in ("publicado", "pendiente"):
        raise ValueError("Estado desconocido")
    return _update(eid, status=status)


def _refresh(e):
    r = _z("GET", f"/posts/{e['zernio_id']}", timeout=20)
    p = r.get("data") or r.get("post") or r
    st = {"published": "publicado", "failed": "error", "partial": "error"}.get(p.get("status"))
    if st:
        _update(e["id"], status=st, error="Una o más redes fallaron. Pulsa Reintentar."
                if st == "error" else "")


def worker():
    """Marca lo que ya toca publicar y pregunta a Zernio como quedo lo enviado."""
    for e in load():   # subidas cortadas al cerrar la app
        if e["status"] == "subiendo":
            _update(e["id"], status="error", error="La app se cerró durante la subida.")
    n = 0
    while True:
        now = time.time()
        for e in load():
            try:
                if e["status"] == "pendiente" and e["when"] <= now:
                    _update(e["id"], status="toca")
                elif n % 4 == 0 and e.get("zernio_id") and now - max(e["created"], e["when"]) \
                        < 86400 and (e["status"] == "enviado" or
                                     e["status"] == "programado" and e["when"] < now):
                    _refresh(e)
            except Exception:  # noqa: BLE001
                pass
        n += 1
        time.sleep(15)


# ============================================================== Telegram
def telegram(path, text):
    k = ia.load_keys()
    token, chat = k.get("telegram_token"), k.get("telegram_chat")
    if not token or not chat:
        raise RuntimeError("Falta conectar tu bot de Telegram (Publicaciones › Conectar).")
    if os.path.getsize(path) > 49 * 1024 * 1024:
        raise RuntimeError("Telegram solo acepta videos de hasta 50 MB por esta vía.")
    b = uuid.uuid4().hex
    head = "".join(f'--{b}\r\nContent-Disposition: form-data; name="{n}"\r\n\r\n{v}\r\n'
                   for n, v in (("chat_id", chat), ("caption", text[:1000]),
                                ("supports_streaming", "true")))
    head += (f'--{b}\r\nContent-Disposition: form-data; name="video"; filename="clip.mp4"\r\n'
             "Content-Type: video/mp4\r\n\r\n")
    with open(path, "rb") as f:
        data = head.encode() + f.read() + f"\r\n--{b}--\r\n".encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendVideo", data=data,
                                 headers={"Content-Type": f"multipart/form-data; boundary={b}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            return json.loads(r.read()).get("ok")
    except urllib.error.HTTPError as e:
        try:
            m = json.loads(e.read()).get("description")
        except ValueError:
            m = str(e.code)
        raise RuntimeError(f"Telegram respondió: {m}") from e
    except urllib.error.URLError as e:   # el mensaje podria llevar el token: no mostrarlo
        raise RuntimeError("No se pudo conectar con Telegram.") from None
