"""Master Clip - cortes con indicaciones escritas (opcional).

Lee un texto como el que manda un productor y saca los cortes exactos:
    Clip 1: 5:10 a 6:20  La reforma fiscal
    Clip 2: 12:00 - 12:30 + 15:05 - 15:40
    Del minuto 20 al 22, quita de 20:30 a 20:45
    Desde que dice "buenas tardes" hasta que dice "gracias"
    Desde 30:00 por 45 segundos
    Resumir de 40:00 a 50:00 en 60 segundos
    Un clip de 60 segundos donde hablan de la reforma
Todo por reglas, local y gratis. Lo que no entiende lo dice, no lo inventa.
"""
import difflib
import re
import unicodedata

import numpy as np

import engine
from engine import bare, fmt_time, norm


def _fold(text):
    """Minusculas sin acentos, con la MISMA longitud que el original."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[0].lower()
        out.append(base if len(base) == 1 else ch)
    return "".join(out)


def _clock_secs(text):
    """'8:00', '8:00:12 pm' -> segundos del dia."""
    m = re.search(r"(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([ap])?\.?\s*m?", _fold(text or ""))
    if not m:
        return None
    h, mi, s = int(m[1]), int(m[2]), int(m[3] or 0)
    if h > 23 or mi > 59 or s > 59:
        return None
    if m[4] == "p" and h < 12:
        h += 12
    if m[4] == "a" and h == 12:
        h = 0
    return h * 3600 + mi * 60 + s


# ---------------------------------------------------------------- piezas de una linea
_UNIT = {"h": 3600, "m": 60, "s": 1}
_HEAD = re.compile(r"^\s*(?:[-•*]\s*)?(?:clip|reel|video|short|historia)\s*(?:n[o°º.]*\s*)?#?(\d+)?\s*"
                   r"(?:[:.)\-–—]\s*|$)")
_BULLET = re.compile(r"^\s*(?:[-•*–]\s+|\d{1,2}\s*[.)]\s+|\d{1,2}\s*-\s+|"
                     r"(?:corte|parte|fragmento|tramo)\s*\d+\s*[:.)\-–—]?\s*)")
_DROP = re.compile(r"(?:quit\w*|elimin\w*|borr\w*|sac(?:a|ar|ale|as)|omit\w*|menos|excepto|salvo|sin)\s+"
                   r"(?:(?:el|la|lo|los|las|parte|pedazo|trozo|tramo|segmento|fragmento|que|va|"
                   r"de|del|desde)\s+)*$")
_SEP = (r"\s*,?\s*(?:-+>?|–|—|→|(?:y\s+)?(?:hasta|termina\w*|acaba\w*|fin(?:al)?)\b\s*:?|al?\b|to\b)"
        r"\s*(?:(?:el|la|las|los|en)\s+)?")
_TOK = r"⟦([TDQ])(\d+)⟧"
_RANGE = re.compile(_TOK + _SEP + _TOK)
_FROM_FOR = re.compile(_TOK + r"\s*,?\s*(?:\(|\+|por|durante|dura\w*|de|con|x)?\s*(?:unos\s+)?⟦(D)(\d+)⟧")
_TO_END = re.compile(_TOK + r"\s*,?\s*(?:-+|–|—|y\s+)?\s*(?:hasta\s+(?:el\s+|que\s+)?(?:final|fin|termin\w*|acab\w*)|"
                     r"en\s+adelante|(?:al|el)?\s*final\b)")
_TOPIC = re.compile(r"(?:habl\w+\s+(?:sobre|acerca\s+de|del?)|sobre|acerca\s+de|(?:el\s+)?tema(?:\s+del?)?\s*:?|"
                    r"resumen\s+del?)\s+(.+)")


class _Line:
    """Cambia tiempos, duraciones y frases por fichas para leer la linea facil."""

    def __init__(self, raw):
        self.vals = []
        t, orig = _fold(raw), raw

        def put(kind, val):
            self.vals.append(val)
            return f"⟦{kind}{len(self.vals) - 1}⟧"

        def sub(rx, fn):
            nonlocal t, orig
            pos, o2, t2 = 0, "", ""
            for m in re.finditer(rx, t):
                rep = fn(m)
                if rep is None:
                    continue
                o2 += orig[pos:m.start()] + rep
                t2 += t[pos:m.start()] + rep
                pos = m.end()
            t, orig = t2 + t[pos:], o2 + orig[pos:]

        self.aspect = None
        m = re.search(r"\b16\s*:\s*9\b|\bhorizontal\b", t)
        if m:
            self.aspect = "16:9"
        elif re.search(r"\b4\s*:\s*5\b(?!\d)", t):
            self.aspect = "4:5"
        elif re.search(r"\b1\s*:\s*1\b(?!\d)|\bcuadrado\b", t):
            self.aspect = "1:1"
        elif re.search(r"\bvertical\b|formato\s+9:16", t):
            self.aspect = "9:16"
        sub(r"(?:(?:en\s+)?formato\s+|en\s+)?(?:vertical|horizontal|cuadrado)(?:\s*\(?\s*(?:9:16|16:9|1:1)\)?)?|"
            r"formato\s+9:16|\b16:9\b|\b4:5\b|\b1:1\b", lambda m: " ")

        # frases dichas: desde que dice "..." hasta donde dice "..."
        sub(r"(?:(?:que|donde|cuando)\s+)?(?:(?:el|ella|se|la|los|las|yo)\s+)?"
            r"(?:dice|dicen|diga|digan|dijo|menciona\w*|empieza\s+con|termina\s+con)\s*:?\s*"
            r"[\"“”«'‘]([^\"“”»'’]{3,})[\"“”»'’]", lambda m: put("Q", m[1].strip()))
        # titulo entre comillas o con "titulo:"
        self.title = None
        m = re.search(r"\b(?:titulo|gancho)\s*:\s*[\"“«]?([^\"”»|⟦]+)[\"”»]?", t)
        m = m or re.search(r"[\"“”«]([^\"“”»⟦]{3,})[\"“”»]", t)
        if m:
            self.title = orig[m.start(1):m.end(1)].strip(" .,-–")
            t, orig = t[:m.start()] + " " + t[m.end():], orig[:m.start()] + " " + orig[m.end():]

        # posiciones: 1:02:03, 5:10, minuto 5, segundo 40
        sub(r"(?:(?:minutos?|min\.?|segundos?|hora|las?)\s+)?(?<![\d:])(\d{1,3}):(\d{2})(?::(\d{2}))?"
            r"([.,]\d{1,3}(?!\d))?(?!\d)\s*(?:([ap])\.?\s?m\b\.?)?(?:\s*(?:min(?:utos?)?|hrs?|horas?)\b)?",
            lambda m: put("T", (int(m[1]), int(m[2]), None if m[3] is None else int(m[3]),
                                float((m[4] or "0").replace(",", ".")), m[5]))
            if int(m[2]) < 60 and int(m[3] or 0) < 60 else None)
        sub(r"\bminutos?\s+(\d{1,3})\s*(?:-|–|al?|hasta(?:\s+el)?)\s*(?:minuto\s+)?(\d{1,3})\b(?!\s*(?:seg|s\b|:))",
            lambda m: put("T", float(m[1]) * 60) + " a " + put("T", float(m[2]) * 60))
        sub(r"\bminuto\s+(\d{1,3})(?:\s*(?:con|y)\s*(\d{1,2})(?:\s*(?:segundos?|seg|s)\b)?)?",
            lambda m: put("T", float(m[1]) * 60 + float(m[2] or 0)))
        sub(r"\bsegundo\s+(\d{1,4})\b", lambda m: put("T", float(m[1])))
        # cantidades: 1 hora 5 minutos, 45 segundos, 5m30s, minuto y medio
        num = r"(\d+(?:[.,]\d+)?)\s*"
        h, mi, s = r"(?:horas?|hrs?|h)", r"(?:minutos?|mins?|m)", r"(?:segundos?|segs?|s)"
        f = lambda x: float((x or "0").replace(",", "."))  # noqa: E731
        sub(rf"\b{num}{h}(?![a-z])(?:\s*(?:,|y|con)?\s*{num}{mi}(?![a-z]))?(?:\s*(?:,|y|con)?\s*{num}{s}(?![a-z]))?",
            lambda m: put("D", f(m[1]) * 3600 + f(m[2]) * 60 + f(m[3])))
        sub(rf"\b{num}{mi}(?![a-z])\.?(?:\s*(?:,|y|con)?\s*{num}{s}(?![a-z])|(\s+y\s+medio))?",
            lambda m: put("D", f(m[1]) * 60 + f(m[2]) + (30 if m[3] else 0)))
        sub(r"\b(?:un\s+)?minuto(\s+y\s+medio)?\b", lambda m: put("D", 90.0 if m[1] else 60.0))
        sub(rf"\b{num}{s}(?![a-z])\.?", lambda m: put("D", f(m[1])))
        sub(r"\bmedia\s+hora\b", lambda m: put("D", 1800.0))
        sub(r"(?:desde\s+)?(?:el\s+)?(?:principio|inicio|comienzo)\b(?!\s*:)", lambda m: put("T", 0.0))
        self.t, self.orig = t, orig


def _flags(t):
    """Ordenes sueltas -> ajustes del clip. Devuelve (ajustes, texto sin esas ordenes)."""
    ov = {}
    rules = [
        (r"(?:sin|quit\w*|elimin\w*)\s+(?:las?\s+|los\s+|el\s+)?(?:pausas?|silencios?|aires?|respiracion\w*|muletillas?)"
         r"(?:\s*(?:,|ni|y|o)\s*(?:las?\s+|los\s+|el\s+)?(?:pausas?|silencios?|aires?|respiracion\w*|muletillas?))*",
         {"remove_silence": True, "remove_fillers": True}),
        (r"(?:con|dej\w*|manten\w*)\s+(?:las?\s+|los\s+)?(?:pausas?|silencios?)|tal\s+cual|sin\s+tocar",
         {"remove_silence": False, "remove_fillers": False}),
        (r"(?:sin|quit\w*)\s+(?:los\s+)?subtitulos?", {"captions": False}),
        (r"(?:sin|quit\w*)\s+(?:el\s+)?(?:titulo|gancho)", {"title_on": False}),
        (r"(?:sin|quit\w*)\s+(?:las\s+)?reacciones", {"reacts": False}),
        (r"(?:sin|quit\w*)\s+(?:los\s+)?emojis?", {"emojis": False}),
        (r"(?:sin|quit\w*)\s+(?:el\s+)?b-?\s?roll", {"broll": False}),
        (r"(?:sin|quit\w*)\s+(?:el\s+)?logo", {"logo_on": False}),
    ]
    spans = []
    for rx, val in rules:
        for m in re.finditer(rx, t):
            ov.update(val)
            spans.append(m.span())
    return ov, spans


_JOIN = re.compile(r"\b(?:un[ae]?(?:n|r|los|las|lo)?|junt\w+|peg\w+)\b.*\b(?:todo|todos|todas|solo|mismo)\b|"
                   r"\ben\s+un\s+(?:solo|mismo)\s+(?:clip|video|reel)\b|\btodo\s+junto\b")
_NOISE = re.compile(r"⟦[TDQ]\d+⟧|\b(?:de|del|desde|hasta|al?|el|la|los|las|y|en|por|durante|un|una|clip|reel|video|"
                    r"corte|cortes|corta\w*|cort\w+|haz\w*|hac\w+|quier\w+|saca\w*|pon\w*|resum\w+|minutos?|dura\w*|que|"
                    r"dure|unos|final|adelante|luego|despues|tambien|quit\w*|elimin\w*|sin|parte|inicio|fin|"
                    r"termina\w*|solo|junt\w*|un\w{0,3}|todo|favor|porfa\w*|mas|con)\b|[^\w\s]")


def parse(text, join=False):
    """Texto -> lista de clips pedidos (todavia sin buscar en el video)."""
    lines = [ln for ln in unicodedata.normalize("NFC", text or "").splitlines() if ln.strip()]
    # "Inicio: 5:10" / "Fin: 6:20" en dos lineas
    joined = []
    for ln in lines:
        f = _fold(ln).strip()
        if joined and re.match(r"(?:hasta|fin|final|termina)\b.*\d", f) and \
                len(re.findall(r"\d{1,3}:\d{2}(?::\d{2})?", joined[-1])) == 1:
            joined[-1] += " hasta " + re.sub(r"^\s*\w+\s*:?\s*", "", ln)
        else:
            joined.append(re.sub(r"^\s*(?:inicio|empieza|comienza)\s*:?\s*(?=\d)", "", ln, flags=re.I))
    clips, warns, glob = [], [], {}
    cur, headed = None, False

    def new(title=None):
        c = {"title": title, "items": [], "drops": [], "ov": {}}
        clips.append(c)
        return c

    for raw in joined:
        f = _fold(raw)
        head = _HEAD.match(f)
        bullet = None if head else _BULLET.match(f)
        body = raw[(head or bullet).end():] if (head or bullet) else raw
        if head:
            cur, headed = new(), True
            if not body.strip():
                continue
        ln = _Line(body)
        t = ln.t
        ov, spans = _flags(t)
        if ln.aspect:
            ov["aspect"] = ln.aspect
        if _JOIN.search(t):
            join = True
        items, drops, used, last_drop = [], [], list(spans), False
        summary = bool(re.search(r"\bresum", t))
        pos = 0
        prev_end = 0
        while True:
            ms = [m for m in (_RANGE.search(t, pos), _FROM_FOR.search(t, pos),
                              _TO_END.search(t, pos)) if m]
            if not ms:
                break
            m = min(ms, key=lambda m: (m.start(), 0 if m.re is _RANGE else 1 if m.re is _TO_END else 2))
            a = (m[1], ln.vals[int(m[2])])
            if m.re is _RANGE:
                b = (m[3], ln.vals[int(m[4])])
            elif m.re is _TO_END:
                b = ("END", None)
            else:
                if m[1] == "D":      # "45 segundos 30 segundos": no es un corte
                    pos = m.end()
                    continue
                b = ("FOR", ln.vals[int(m[4])])
            before = t[prev_end:m.start()]
            is_drop = bool(_DROP.search(before)) or (
                last_drop and bool(re.fullmatch(r"\s*(?:,|y|e|\+)?\s*(?:tambien\s+)?(?:del?\s+|desde\s+)?", before)))
            (drops if is_drop else items).append({"kind": "range", "a": a, "b": b})
            last_drop = is_drop
            used.append(m.span())
            pos = prev_end = m.end()
        rest_d = [ln.vals[int(m[1])] for m in re.finditer(r"⟦D(\d+)⟧", t)
                  if not any(x <= m.start() < y for x, y in used)]
        if summary and items:
            for it in items:
                it["target"] = (rest_d[0] if rest_d else 60.0) / len(items)
        if not items and not drops:
            tm = _TOPIC.search(t)
            if tm and not re.search(r"⟦[TQ]", t):
                topic = re.sub(r"⟦D\d+⟧|\b(?:en|de|por|que|dure|unos)\s*(?=⟦D)", " ", ln.orig[tm.start(1):])
                topic = re.sub(r"\s+", " ", topic).strip(" .,;:-\"")
                if topic:
                    items.append({"kind": "topic", "topic": topic, "target": rest_d[0] if rest_d else 60.0})
        # titulo: comillas, "titulo:" o lo que sobra en la linea
        title = ln.title
        if not title and not (items and items[0]["kind"] == "topic") and (items or head):
            o = list(ln.orig)
            for x, y in used:
                o[x:y] = [" "] * (y - x)
            left = re.sub(r"⟦[TDQ]\d+⟧", " ", "".join(o))
            left = re.sub(r"\s+", " ", left).strip(" .,;:-–—+|()/")
            words = _NOISE.sub(" ", _fold(left)).split()
            if len(words) >= 1 and len(left.split()) <= 16 and not re.search(
                    r"\b(?:quit|elimin|resum|junt|cort[ae]|haz|quier|necesit)", _fold(left)):
                title = re.sub(r"^(?:de|del|desde|el|y)\s+(?=$|\W)", "", left, flags=re.I)
        if items:
            # "Clip 1:" solo en su linea agrupa las de abajo; si ya traia tiempos, no
            plus = cur is not None and re.match(r"\s*(?:\+|y\s|mas\s|luego\s|despues\s)", f)
            if head or plus or (headed and cur is not None):
                target = cur
            else:
                target = cur = new()
            if head:
                headed = False
            target["items"] += items
            target["drops"] += drops
            target["ov"].update(ov)
            target["title"] = target["title"] or title
        elif drops:
            if cur is None:
                warns.append(f"«{raw.strip()[:70]}»: dice qué quitar, pero no de qué clip.")
            else:
                cur["drops"] += drops
                cur["ov"].update(ov)
        elif head:
            cur["title"] = title
            cur["ov"].update(ov)
        elif title and ln.title and cur is not None:
            cur["title"] = title
            cur["ov"].update(ov)
        elif ov:
            (cur["ov"] if headed and cur is not None and cur["items"] else glob).update(ov)
        elif re.search(r"⟦[TQ]\d+⟧", t):
            warns.append(f"«{raw.strip()[:70]}»: falta dónde empieza o dónde termina "
                         "(ej: 5:10 a 6:20, o 5:10 por 45 segundos).")
        elif _JOIN.search(t) or re.fullmatch(r"\W*(?:cortes?|indicaciones|instrucciones|clips?|hola|gracias)\W*", f):
            pass
        else:
            warns.append(f"No entendí: «{raw.strip()[:70]}»")
    for c in [c for c in clips if not c["items"]]:
        warns.append(f"El clip «{c['title'] or 'sin nombre'}» no tiene tiempos.")
    clips = [c for c in clips if c["items"]]
    if join and len(clips) > 1:
        one = {"title": next((c["title"] for c in clips if c["title"]), None), "items": [], "drops": [], "ov": {}}
        for c in clips:
            one["items"] += c["items"]
            one["drops"] += c["drops"]
            one["ov"].update(c["ov"])
        clips = [one]
    for c in clips:
        c["ov"] = {**glob, **c["ov"]}
    return clips, warns


# ---------------------------------------------------------------- buscar en el video
def _pos(val, clock, dur, after=None):
    """Tiempo escrito -> segundo del video."""
    if isinstance(val, float):
        return val
    a, b, c, frac, ap = val
    if clock is not None:
        t = _clock_secs(f"{a}:{b:02d}:{c or 0:02d} {ap + 'm' if ap else ''}")
        if t is None:
            return -1.0
        d = (t - clock) % 86400
        if not ap and dur and d > dur:      # 8:15 puede ser de la manana o de la noche
            d2 = (t + 43200 - clock) % 86400
            d = d2 if d2 <= dur else d
        return d + frac
    if c is not None:
        return a * 3600 + b * 60 + c + frac
    t = a * 60 + b + frac
    hm = a * 3600 + b * 60
    if after is not None and after >= 3600 and t <= after:    # "1:20:00 a 25:30" o "1:20:00 a 1:25"
        t2 = int(after // 3600) * 3600 + t
        if t2 > after:
            return t2
        if hm > after:
            return float(hm)
    if dur and t > dur + 1 >= hm:
        return float(hm)
    return t


def find_phrase(words, phrase, after=0.0):
    """Donde se dice una frase (aguanta errores de transcripcion). -> (inicio, fin) o None"""
    q = [bare(x) for x in phrase.split() if bare(x)]
    if not q:
        return None
    toks = [(bare(w["w"]), w) for w in words if w["s"] >= after - 0.01 and bare(w["w"])]
    n, best = len(q), (0.0, None)
    qs, joined = set(q), " ".join(q)
    for i in range(max(0, len(toks) - n) + 1):
        win = [t for t, _ in toks[i:i + n]]
        if not win or sum(1 for t in win if t in qs) < max(1, n * 0.4):
            continue
        r = difflib.SequenceMatcher(None, joined, " ".join(win)).ratio()
        if r > best[0] + 0.02:
            best = (r, i)
            if r > 0.99:
                break
    if best[1] is None or best[0] < 0.72:
        return None
    i = best[1]
    return toks[i][1]["s"], toks[min(i + n, len(toks)) - 1][1]["e"]


def _snap(a, b, words):
    """Respeta el tiempo pedido; solo se mueve si cae en medio de una palabra."""
    for w in words or ():
        if w["e"] - w["s"] > 1.2:
            continue
        if w["s"] < a < w["e"]:
            a = w["s"]
        if w["s"] < b < w["e"]:
            b = w["e"]
    return a, b


def condense(words, energy, a, b, target):
    """Lo mejor de un tramo largo, en orden, hasta llegar a la duracion pedida."""
    sents = [s for s in engine.build_sentences(words) if s["s"] >= a - 0.5 and s["e"] <= b + 0.5]
    if b - a <= target * 1.1 or not sents:
        return [[a, b]]
    has_e = energy is not None and len(energy)
    med = float(np.median(energy)) if has_e else 0.0

    def val(s):
        tn = norm(s["text"])
        v = 1 + 2 * engine._count(tn, engine.HOOK_WORDS) + 1.5 * engine._count(tn, engine.EMO_WORDS)
        if has_e:
            seg = energy[int(s["s"] * 10):int(s["e"] * 10) + 1]
            v += max(0.0, min(3.0, (float(np.percentile(seg, 75)) - med) / 3)) if len(seg) else 0
        return v * (s["e"] - s["s"]) ** 0.5

    parts = 1 if target <= 18 else 2 if target <= 35 else 3 if target <= 75 else 4
    out, left = [], target
    for k in range(parts):
        lo, hi = a + (b - a) * k / parts, a + (b - a) * (k + 1) / parts
        ss = [s for s in sents if lo <= s["s"] < hi and (not out or s["s"] >= out[-1][1])]
        want, best = left / (parts - k), None
        for i in range(len(ss)):
            tot = 0.0
            for j in range(i, len(ss)):
                d = ss[j]["e"] - ss[i]["s"]
                if d > want * 1.25 and j > i:
                    break
                tot += val(ss[j])
                pen = 2.5 if bare(ss[i]["text"].split()[0]) in engine.BAD_START else 0
                sc = tot - pen - abs(d - want) * 0.6
                if best is None or sc > best[0]:
                    best = (sc, ss[i]["s"], ss[j]["e"])
        if best:
            out.append([best[1], best[2]])
            left -= best[2] - best[1]
    return out or [[a, min(b, a + target)]]


def _minus(segs, a, b):
    out = []
    for x, y in segs:
        if b <= x or a >= y:
            out.append([x, y])
            continue
        if a - x > 0.3:
            out.append([x, a])
        if y - b > 0.3:
            out.append([b, y])
    return out


def resolve(text, words=None, duration=None, clock="", join=False, energy=None):
    """-> {"clips": [{title, segments, overrides, notes}], "warnings": [...]}
    Sin `words` (antes de transcribir) las frases y temas quedan pendientes."""
    specs, warns = parse(text, join)
    ck = _clock_secs(clock) if clock else None
    if clock and ck is None:
        warns.append(f"No entendí la hora del reloj «{clock}» (ej: 8:00 am).")
    dur = float(duration) if duration else None

    def point(e, after, is_end):
        kind, v = e
        if kind == "Q":
            if words is None:
                return "pend"
            hit = find_phrase(words, v, after or 0.0)
            if hit is None:
                raise ValueError(f"no encontré la frase «{v[:50]}»")
            return hit[1 if is_end else 0]
        return _pos(v, ck, dur, after)

    def rng(it):
        a = point(it["a"], None, False)
        num = a if a != "pend" else None
        k, v = it["b"]
        if k == "END":
            b = dur if dur else "pend"
        elif k == "FOR":
            b = "pend" if a == "pend" else a + v
        else:
            b = point(it["b"], num, True)
        if a == "pend" or b == "pend":
            return None
        if a < 0 or (dur and a >= dur):
            raise ValueError(f"empieza en {fmt_time(max(0, a))} y el video dura {fmt_time(dur or 0)}"
                             + ("" if ck is not None else ". ¿Son horas del reloj en pantalla? "
                                "Pon a qué hora empieza el video"))
        if b <= a:
            raise ValueError(f"termina ({fmt_time(max(0, b))}) antes de empezar ({fmt_time(a)})")
        if dur and b > dur:
            if b > dur + 2:
                notes.append(f"El video termina en {fmt_time(dur)}: corté ahí.")
            b = dur
        return [a, b]

    clips = []
    for n, c in enumerate(specs, 1):
        segs, notes, pending = [], [], []
        for it in c["items"]:
            try:
                if it["kind"] == "topic":
                    if words is None:
                        pending.append(f"busca donde hablan de «{it['topic']}» ({it['target']:.0f} s)")
                        continue
                    import resumen
                    r = resumen.build(words, energy, it["topic"], it["target"], log=lambda m: None)
                    segs += [[s["start"], s["end"]] for s in r["segments"]]
                    c["title"] = c["title"] or r["title"]
                    continue
                r = rng(it)
                if r is None:
                    pending.append("busca la frase en el video" if "Q" in (it["a"][0], it["b"][0])
                                   else f"desde {fmt_time(point(it['a'], None, False))} hasta el final")
                    continue
                a, b = _snap(*r, words)
                if it.get("target"):
                    if words is None:
                        pending.append(f"resume de {fmt_time(a)} a {fmt_time(b)} en {it['target']:.0f} s")
                    else:
                        segs += condense(words, energy, a, b, it["target"])
                else:
                    segs.append([a, b])
            except ValueError as e:
                warns.append(f"Clip {n}: {e}")
        for it in c["drops"]:
            try:
                r = rng(it)
                if r is None:
                    pending.append("quita la parte indicada")
                    continue
                a, b = _snap(*r, words)
                after = _minus(segs, a, b)
                if after == segs and segs:
                    warns.append(f"Clip {n}: lo que pides quitar ({fmt_time(a)} a {fmt_time(b)}) "
                                 "no está dentro del clip.")
                segs = after
            except ValueError as e:
                warns.append(f"Clip {n}: {e}")
        segs = [[round(x, 2), round(y, 2)] for x, y in segs if y - x >= 0.3]
        if not segs and not pending:
            continue
        clips.append({"title": c["title"] or "", "segments": segs, "overrides": c["ov"],
                      "notes": notes, "pending": pending,
                      "duration": round(sum(y - x for x, y in segs), 1)})
    return {"clips": clips, "warnings": warns}
