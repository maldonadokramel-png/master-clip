"""Master Clip - quien escribe y elige: IA local (Ollama, gratis) o, opcional, tu propia clave
de Claude, ChatGPT, Gemini u OpenRouter. Con clave solo se envia el texto, nunca el video."""
import json
import os
import re
import urllib.error
import urllib.request

import engine

KEYS_FILE = os.path.join(engine.DATA_DIR, "claves.json")
PROVIDERS = {
    "local": {"name": "IA local (Ollama)", "key": False},
    "claude": {"name": "Claude", "key": True, "url": "https://api.anthropic.com/v1",
               "where": "platform.claude.com"},
    "openai": {"name": "ChatGPT", "key": True, "url": "https://api.openai.com/v1",
               "where": "platform.openai.com/api-keys"},
    "gemini": {"name": "Gemini", "key": True,
               "url": "https://generativelanguage.googleapis.com/v1beta",
               "where": "aistudio.google.com/apikey"},
    "openrouter": {"name": "OpenRouter", "key": True, "url": "https://openrouter.ai/api/v1",
                   "where": "openrouter.ai/keys"},
}


def load_keys():
    try:
        with open(KEYS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_keys(changes):
    k = load_keys()
    for a, b in changes.items():
        if b in (None, ""):
            k.pop(a, None)
        else:
            k[a] = b
    tmp = KEYS_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(k, f)
    os.replace(tmp, KEYS_FILE)
    try:
        os.chmod(KEYS_FILE, 0o600)
    except OSError:
        pass


def _http(url, body=None, headers=None, timeout=180):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json",
                                                          "User-Agent": "MasterClip",
                                                          **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            m = json.loads(raw)
            m = m.get("error", m)
            m = m.get("message", m) if isinstance(m, dict) else m
        except ValueError:
            m = raw
        if e.code in (401, 403):
            raise RuntimeError("La clave no es válida o no tiene permiso.") from e
        if e.code == 429:
            raise RuntimeError("Llegaste al límite o no queda saldo en esa cuenta.") from e
        raise RuntimeError(f"Error {e.code}: {str(m)[:200]}") from e


def _headers(p, key):
    if p == "claude":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if p == "gemini":
        return {"x-goog-api-key": key}
    return {"Authorization": "Bearer " + key}


def list_models(p, key=None):
    """Modelos que ofrece hoy esa cuenta (no se escriben nombres a mano: cambian mucho)."""
    if p == "local":
        try:
            return [m["name"] for m in _http(engine.OLLAMA + "/api/tags", timeout=3)["models"]]
        except Exception:  # noqa: BLE001
            return []
    key = key or load_keys().get(p)
    if not key:
        return []
    d = _http(PROVIDERS[p]["url"] + "/models" + ("?pageSize=200" if p == "gemini" else
              "?limit=100" if p == "claude" else ""), headers=_headers(p, key), timeout=20)
    if p == "gemini":
        return [m["name"].split("/")[-1] for m in d.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])]
    ids = [m["id"] for m in d.get("data", [])]
    if p == "openai":
        ids = [i for i in ids if re.match(r"^(gpt|o\d|chatgpt)", i)
               and not re.search(r"audio|realtime|image|tts|transcribe|search|instruct", i)]
    return ids if p in ("claude", "openrouter") else sorted(ids, reverse=True)


def provider():
    k = load_keys()
    p = k.get("provider") or "local"
    return p if p == "local" or (p in PROVIDERS and k.get(p) and k.get(p + "_model")) else "local"


def active():
    """Nombre legible de la IA activa, o None si no hay ninguna."""
    p = provider()
    if p == "local":
        return engine.ollama_model()
    return f"{PROVIDERS[p]['name']} · {load_keys().get(p + '_model')}"


def ask(prompt, as_json=True, max_tokens=3000, timeout=240):
    p = provider()
    if p == "local":
        model = engine.ollama_model()
        if not model:
            raise RuntimeError("No hay ninguna IA activa. Pulsa «IA» arriba para activarla gratis.")
        body = {"model": model, "prompt": prompt, "stream": False,
                "options": {"temperature": 0.4, "num_ctx": 4096 if len(prompt) < 9000 else 16384}}
        if as_json:
            body["format"] = "json"
        if model.startswith("qwen3"):
            body["think"] = False   # contestar directo, sin "pensar en voz alta"
        return _http(engine.OLLAMA + "/api/generate", body, timeout=timeout)["response"]
    k = load_keys()
    key, model, url = k[p], k[p + "_model"], PROVIDERS[p]["url"]
    msgs = [{"role": "user", "content": prompt}]
    if p == "claude":
        d = _http(url + "/messages", {"model": model, "max_tokens": max_tokens + 5000,
                                      "messages": msgs}, _headers(p, key), timeout)
        return "".join(b.get("text", "") for b in d.get("content", []) if b.get("type") == "text")
    if p == "gemini":
        cfg = {"responseMimeType": "application/json"} if as_json else {}
        d = _http(f"{url}/models/{model}:generateContent",
                  {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg},
                  _headers(p, key), timeout)
        return "".join(x.get("text", "") for x in d["candidates"][0]["content"]["parts"])
    body = {"model": model, "messages": msgs}
    if as_json:
        body["response_format"] = {"type": "json_object"}
    return _http(url + "/chat/completions", body, _headers(p, key),
                 timeout)["choices"][0]["message"]["content"]


def parse_json(text):
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise ValueError("La IA no contestó en el formato esperado. Prueba otra vez.")
    return json.loads(m.group(0))


def ask_json(prompt, **k):
    return parse_json(ask(prompt, True, **k))


def status():
    k = load_keys()
    return {"provider": k.get("provider") or "local", "active": active(),
            "providers": {p: {"name": v["name"], "needs_key": v["key"], "where": v.get("where", ""),
                              "has_key": bool(k.get(p)), "model": k.get(p + "_model", "")}
                          for p, v in PROVIDERS.items()}}


# ============================================================== titulos y descripcion
def rules():
    return (engine.load_brand().get("title_rules") or "").strip()


def _rules_txt():
    r = rules()
    return f"\nReglas del usuario (obligatorias):\n{r}\n" if r else ""


IDEAS = """Eres editor de redes sociales. Con esta transcripción{kind}, escribe en el idioma del texto.
No inventes datos: usa solo lo que se dice.{rules}
Responde SOLO un objeto JSON con:
"titles": lista de 6 títulos distintos, de máximo 70 caracteres.
"hooks": lista de 4 frases cortas para poner encima del video, de máximo 45 caracteres.
"description": descripción para publicar, de 1 a 3 frases.
"hashtags": lista de 5 a 8 hashtags.{extra}

Transcripción:
\"\"\"{text}\"\"\""""
CHAPTERS = ('\n"chapters": lista de 4 a 12 objetos {"t": "MM:SS", "title": "..."} con los temas en '
            'orden; el primero en 00:00. Usa los tiempos que aparecen en la transcripción.')


def _shrink(text, limit):
    if len(text) <= limit:
        return text
    lines, step = text.split("\n"), len(text) / limit
    if len(lines) > 40:   # repartir por todo el video en vez de cortar el final
        return "\n".join(lines[int(i * step)] for i in range(int(len(lines) / step)))
    return text[:limit]


def ideas_prompt(text, whole=False, limit=None):
    return IDEAS.format(kind=" de un video completo" if whole else " de un clip corto",
                        rules=_rules_txt(), extra=CHAPTERS if whole else "",
                        text=_shrink(text, limit or 10 ** 9))


def _strs(v, n, size):
    return [str(x).strip()[:size] for x in v if str(x).strip()][:n] if isinstance(v, list) else []


def ideas(text, whole=False):
    d = ask_json(ideas_prompt(text, whole, 24000 if provider() == "local" else 300000))
    return {"titles": _strs(d.get("titles"), 8, 120), "hooks": _strs(d.get("hooks"), 6, 60),
            "description": str(d.get("description") or "").strip()[:1500],
            "hashtags": [("#" + h.lstrip("#")).replace(" ", "")
                         for h in _strs(d.get("hashtags"), 10, 40)],
            "chapters": [{"t": str(c.get("t", "")), "title": str(c.get("title", ""))[:90]}
                         for c in d.get("chapters") or [] if isinstance(c, dict)][:20],
            "ai": active()}


def ideas_rules(text):
    """Sin IA: varias opciones sacadas del propio texto."""
    sents = [x.strip() for x in re.split(r"(?<=[.!?…])\s+", text) if len(x.split()) >= 4]
    sc = sorted(sents, key=lambda x: (engine._count(engine.norm(x), engine.HOOK_WORDS) * 2
                                      + engine._count(engine.norm(x), engine.EMO_WORDS)
                                      + ("?" in x) - abs(len(x) - 55) / 60), reverse=True)
    titles = []
    for x in sc:
        t = engine.make_title(x, text)
        if t not in titles:
            titles.append(t)
        if len(titles) >= 6:
            break
    return {"titles": titles, "hooks": [engine.make_hook(t) for t in titles[:4]],
            "description": (sents[0] if sents else text)[:280],
            "hashtags": engine.auto_hashtags(text, engine.load_brand().get("hashtags", "")),
            "chapters": [], "ai": None}


# ============================================================== traducir subtitulos
LANGS = {"en": "inglés", "es": "español", "pt": "portugués", "fr": "francés", "it": "italiano",
         "de": "alemán", "ht": "criollo haitiano"}


def translate_words(words, lang):
    """Traduce por lineas y reparte cada traduccion en el tiempo de su linea."""
    if lang not in LANGS:
        raise ValueError("Elige un idioma.")
    chunks = engine.chunk_words(words, 7)
    out = []
    for i in range(0, len(chunks), 24):
        part = chunks[i:i + 24]
        src = {str(k): " ".join(w["w"] for w in ch) for k, ch in enumerate(part)}
        d = ask_json(f"Traduce al {LANGS[lang]} estos subtítulos seguidos de un video. Mantén el "
                     "tono hablado y que cada línea ocupe algo parecido. Responde SOLO un objeto "
                     "JSON con las mismas claves y la traducción de cada línea:\n"
                     + json.dumps(src, ensure_ascii=False))
        for k, ch in enumerate(part):
            new = str(d.get(str(k)) or src[str(k)]).split()
            a, b = ch[0]["s"], ch[-1]["e"]
            tot = sum(len(x) + 1 for x in new) or 1
            pos = a
            for x in new:
                q = pos + (b - a) * (len(x) + 1) / tot
                out.append({"w": x, "s": round(pos, 3), "e": round(q, 3)})
                pos = q
    return out


PICK = """Lee esta transcripción con tiempos y elige los {n} mejores momentos para clips virales de TikTok, Reels y Shorts{topic}. Cada uno debe durar entre {a} y {b} segundos, enganchar en los primeros 3 segundos, entenderse sin contexto y cerrar la idea.{rules}
Responde SOLO con una línea por clip, exactamente así (inicio a fin, y un título corto):
Clip 1: 5:10 a 6:20 Título del clip
Clip 2: 12:00 a 12:45 Título del clip

Transcripción:
{text}"""


def pick_prompt(text, n=8, a=25, b=75, topic=""):
    return PICK.format(n=n, a=int(a), b=int(b), topic=f' sobre "{topic}"' if topic else "",
                       rules=_rules_txt(), text=text)
