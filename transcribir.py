"""Master Clip - Transcribir: texto, tiempos, SRT, VTT, Word y capitulos de un video o audio."""
import os
import re
import zipfile
from xml.sax.saxutils import escape

import engine

FORMATS = {"txt": "TXT", "tiempos": "TXT con tiempos", "srt": "SRT", "vtt": "VTT", "docx": "Word",
           "capitulos": "Capítulos de YouTube"}


def lines(words):
    """Frases con su tiempo (partidas si son muy largas)."""
    return [{"s": round(x["s"], 2), "e": round(x["e"], 2), "text": x["text"]}
            for x in engine.build_sentences(words)]


def paragraphs(words):
    out, cur = [], []
    for ln in lines(words):
        if cur and (ln["s"] - cur[-1]["e"] > 1.6 or sum(len(x["text"]) for x in cur) > 520):
            out.append(cur)
            cur = []
        cur.append(ln)
    if cur:
        out.append(cur)
    return [{"s": p[0]["s"], "text": " ".join(x["text"] for x in p)} for p in out]


def timed(words):
    return "\n".join(f"{engine.fmt_time(x['s'])}  {x['text']}" for x in lines(words))


def _stamp(x, sep):
    ms = int(round(x * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d}{sep}{ms % 1000:03d}"


def _subs(words, sep):
    chunks = engine.chunk_words(words, 9)
    out = []
    for i, ch in enumerate(chunks):
        end = ch[-1]["e"] + 0.15
        if i + 1 < len(chunks):
            end = min(end, chunks[i + 1][0]["s"])
        out.append(f"{_stamp(ch[0]['s'], sep)} --> {_stamp(max(end, ch[0]['s'] + 0.2), sep)}\n"
                   + " ".join(w["w"] for w in ch))
    return out


def srt(words):
    return "\n\n".join(f"{i}\n{x}" for i, x in enumerate(_subs(words, ","), 1)) + "\n"


def vtt(words):
    return "WEBVTT\n\n" + "\n\n".join(_subs(words, ".")) + "\n"


def chapters_rules(words, duration):
    """Capitulos sin IA: cambia de tema donde hay pausas largas, y lo titula con sus palabras."""
    ls = lines(words)
    if not ls:
        return []
    n = max(3, min(14, int(duration / 240) + 2))
    gap = max(20.0, duration / n * 0.55)
    if duration < 90:
        return []
    pauses = sorted(range(1, len(ls)), key=lambda i: ls[i]["s"] - ls[i - 1]["e"], reverse=True)
    cuts = [0]
    for i in pauses:
        if len(cuts) >= n:
            break
        if all(abs(ls[i]["s"] - ls[j]["s"]) >= gap for j in cuts) and duration - ls[i]["s"] > gap / 2:
            cuts.append(i)
    cuts.sort()
    out, seen = [], set()
    for k, i in enumerate(cuts):
        end = cuts[k + 1] if k + 1 < len(cuts) else len(ls)
        text = " ".join(x["text"] for x in ls[i:end])
        kws = [x for x in engine.auto_keywords(text, 15) if x not in seen][:3]
        seen.update(kws)
        orig = {}
        for w in re.findall(r"[\wáéíóúñü]+", text, flags=re.I):
            orig.setdefault(engine.bare(w), w)
        title = ", ".join(orig.get(x, x) for x in kws) or engine.make_title(ls[i]["text"], text)
        out.append({"t": engine.fmt_time(0 if k == 0 else ls[i]["s"]),
                    "title": title[:1].upper() + title[1:]})
    return out


def chapters_text(ch):
    return "\n".join(f"{c['t']} {c['title']}" for c in ch) + "\n"


def docx(path, title, words):
    def p(text, bold=False, size=22, color=None):
        pr = ("<w:b/>" if bold else "") + (f'<w:color w:val="{color}"/>' if color else "") \
            + f'<w:sz w:val="{size}"/>'
        return (f'<w:p><w:pPr><w:spacing w:after="120"/></w:pPr><w:r><w:rPr>{pr}</w:rPr>'
                f'<w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>')
    body = p(title, True, 34)
    for x in paragraphs(words):
        body += p(engine.fmt_time(x["s"]), True, 18, "888888") + p(x["text"])
    ns = "http://schemas.openxmlformats.org"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",
                   f'<?xml version="1.0" encoding="UTF-8"?><Types xmlns="{ns}/package/2006/'
                   'content-types"><Default Extension="rels" ContentType="application/vnd.'
                   'openxmlformats-package.relationships+xml"/><Default Extension="xml" '
                   'ContentType="application/xml"/><Override PartName="/word/document.xml" '
                   'ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.'
                   'document.main+xml"/></Types>')
        z.writestr("_rels/.rels",
                   f'<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="{ns}/package/2006/'
                   f'relationships"><Relationship Id="rId1" Type="{ns}/officeDocument/2006/'
                   'relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml",
                   f'<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="{ns}/'
                   f'wordprocessingml/2006/main"><w:body>{body}<w:sectPr><w:pgSz w:w="12240" '
                   'w:h="15840"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" '
                   'w:left="1134"/></w:sectPr></w:body></w:document>')


def export(project, words, fmt, folder):
    name = re.sub(r"[^\w\- ]+", "", project.get("title") or "transcripcion",
                  flags=re.UNICODE).strip()[:60] or "transcripcion"
    ext = {"txt": ".txt", "tiempos": "_tiempos.txt", "srt": ".srt", "vtt": ".vtt",
           "docx": ".docx", "capitulos": "_capitulos.txt"}[fmt]
    path = os.path.join(folder, name + ext)
    if fmt == "docx":
        docx(path, project.get("title") or "Transcripción", words)
        return path
    text = {"txt": lambda: "\n\n".join(x["text"] for x in paragraphs(words)) + "\n",
            "tiempos": lambda: timed(words) + "\n", "srt": lambda: srt(words),
            "vtt": lambda: vtt(words),
            "capitulos": lambda: chapters_text(project.get("chapters") or chapters_rules(
                words, project.get("duration") or 0))}[fmt]()
    with open(path, "w", encoding="utf-8-sig" if fmt in ("txt", "tiempos", "capitulos") else "utf-8",
              newline="\r\n" if engine.IS_WIN and fmt != "vtt" else "\n") as f:
        f.write(text)
    return path
