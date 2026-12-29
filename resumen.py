"""Master Clip - "Resumen con hilo".

Toma un programa largo y un tema, busca todos los momentos donde se habla de ese tema
(aunque esten regados por todo el programa) y los ordena como un relato:
planteamiento -> debate -> cierre. Todo local y gratis.
"""
import re
from collections import Counter

import numpy as np

import engine
from engine import bare, norm

OPEN_WORDS = ["el tema", "vamos a hablar", "hablemos", "hoy", "la pregunta", "que paso",
              "que esta pasando", "como es", "por que", "la noticia", "se trata", "resulta que",
              "lo que pasa", "el caso", "les cuento", "imaginen", "primero"]
CLOSE_WORDS = ["por eso", "en conclusion", "al final", "hay que", "tiene que", "tienen que",
               "la realidad es", "en definitiva", "yo creo que", "lo que hay que", "en resumen",
               "finalmente", "la solucion", "lo importante", "ojala", "ese es el punto",
               "esa es la", "ahi esta", "punto", "asi de sencillo", "y punto"]
ROLES = {"apertura": "🎬 Planteamiento", "debate": "💬 Debate", "cierre": "🎯 Cierre"}


def _toks(text):
    return [t for t in re.findall(r"\w+", norm(text)) if len(t) > 3 and t not in engine.COMMON]


def _count(tn, vocab):
    return sum(len(re.findall(r"\b" + re.escape(v) + r"\b", tn)) for v in vocab)


def related_terms(sents, rel, terms, limit=10):
    """Palabras que aparecen mucho junto al tema (sin IA): 'reforma' -> fiscal, impuestos..."""
    hit, bg = Counter(), Counter()
    nhit = 0
    for k, s in enumerate(sents):
        toks = set(_toks(s["text"]))
        bg.update(toks)
        if rel[k]:
            hit.update(toks)
            nhit += 1
    if nhit < 2:
        return []
    stems = {t[:5] for t in terms}
    out = []
    for t, c in hit.most_common(80):
        if t[:5] in stems or c < 2:
            continue
        if c / nhit >= 0.12 and c / bg[t] >= 0.45:
            out.append(t)
        if len(out) >= limit:
            break
    return out


def _energy_bonus(energy, a, b, e_med, e_hi):
    if energy is None or not len(energy):
        return 0.0
    seg = energy[int(a * 10):max(int(a * 10) + 1, int(b * 10))]
    if not len(seg):
        return 0.0
    return max(0.0, min(1.0, (np.percentile(seg, 75) - e_med) / max(1e-3, e_hi - e_med)))


def build(words, energy, topic, target=75.0, max_segs=5, log=print):
    sents = engine.build_sentences(words)
    terms = engine.topic_terms(topic)
    if not terms:
        raise ValueError("Escribe de qué tema quieres el resumen.")
    rel = [engine.topic_hits(s["text"], terms) for s in sents]
    if sum(1 for r in rel if r) == 0:
        raise ValueError(f"No encontré a nadie hablando de «{topic}» en este programa. "
                         "Prueba con otra palabra (por ejemplo un nombre o lugar).")
    extra = related_terms(sents, rel, terms)
    score = []
    for k, s in enumerate(sents):
        sc = 2.0 * rel[k] + 0.6 * (engine.topic_hits(s["text"], extra) if extra else 0)
        score.append(sc)
    # suavizar: una frase al lado de otra del tema tambien cuenta un poco
    sm = [score[k] + 0.35 * ((score[k - 1] if k else 0) + (score[k + 1] if k + 1 < len(score) else 0))
          for k in range(len(score))]

    e_med = float(np.median(energy)) if energy is not None and len(energy) else 0
    e_hi = float(np.percentile(energy, 95)) if energy is not None and len(energy) else 1

    # pasajes: arrancan en una frase que nombra el tema y siguen mientras se hable de eso
    passages = []
    for k in range(len(sents)):
        if not rel[k]:
            continue
        a = k
        if a > 0 and (bare(words[sents[a]["i0"]]["w"]) in engine.BAD_START or sm[a - 1] > 1) \
                and sents[a]["s"] - sents[a - 1]["s"] < 14:
            a -= 1
        b = k
        while b + 1 < len(sents) and sents[b + 1]["e"] - sents[a]["s"] <= 24 and \
                (sm[b + 1] >= 0.6 or sents[b]["e"] - sents[a]["s"] < 7):
            b += 1
        passages.append([a, b])
    merged = []
    for a, b in passages:
        if merged and a <= merged[-1][1] + 1 and sents[b]["e"] - sents[merged[-1][0]]["s"] <= 30:
            merged[-1][1] = max(merged[-1][1], b)
        elif not merged or a > merged[-1][1]:
            merged.append([a, b])

    cands = []
    for a, b in merged:
        start, end = sents[a]["s"], sents[b]["e"]
        dur = end - start
        if dur < 4:
            continue
        text = " ".join(s["text"] for s in sents[a:b + 1])
        tn = norm(text)
        first = norm(sents[a]["text"])
        last = sents[b]["text"].strip()
        sc = sum(score[a:b + 1])
        sc *= 1 + 0.5 * _energy_bonus(energy, start, end, e_med, e_hi)
        sc /= max(1.0, dur / 12) ** 0.5   # densidad: mejor corto y al grano
        opening = (3 * _count(first, OPEN_WORDS) + 2 * ("?" in sents[a]["text"])
                   + 2 * engine.topic_hits(sents[a]["text"], terms))
        closing = 3 * _count(norm(" ".join(s["text"] for s in sents[max(a, b - 1):b + 1])),
                             CLOSE_WORDS) + 2 * bool(re.search(r"[.!]$", last))
        ws0 = words[sents[a]["i0"]]
        if bare(ws0["w"]) in engine.BAD_START and sents[a]["i1"] > sents[a]["i0"]:
            start = words[sents[a]["i0"] + 1]["s"]   # no empezar con "y", "pero"...
        cands.append({"start": round(start, 2), "end": round(end, 2), "text": text,
                      "score": sc, "open": opening, "close": closing,
                      "hits": engine.topic_hits(tn, terms)})

    if not cands:
        raise ValueError("Encontré el tema, pero solo en frases sueltas muy cortas.")

    # elegir: los mejores, separados entre si, hasta llenar la duracion deseada
    chosen, total = [], 0.0
    for c in sorted(cands, key=lambda c: -c["score"]):
        d = c["end"] - c["start"]
        if len(chosen) >= max_segs:
            break
        if any(c["start"] < o["end"] + 8 and o["start"] < c["end"] + 8 for o in chosen):
            continue
        if total + d > target * 1.2 and total >= target * 0.6:
            continue
        chosen.append(c)
        total += d
        if total >= target * 0.9:
            break

    # ordenar como relato: apertura, debate (en orden del programa), cierre
    chosen.sort(key=lambda c: c["start"])
    if len(chosen) >= 3:
        op = max(chosen[:max(2, len(chosen) // 2)], key=lambda c: c["open"])
        chosen.remove(op)
        cl = max(chosen, key=lambda c: (c["close"], c["start"]))
        chosen.remove(cl)
        chosen = [op] + chosen + [cl]
    for k, c in enumerate(chosen):
        c["role"] = ("apertura" if k == 0 else "cierre" if k == len(chosen) - 1 and len(chosen) > 1
                     else "debate")
        c["role_name"] = ROLES[c["role"]]
        c["score"] = round(float(c["score"]), 1)
    name = topic.strip()
    name = name[:1].upper() + name[1:]
    title = f"{name}: todo lo que se dijo"
    log(f"Resumen sobre «{topic}»: {len(chosen)} fragmentos, {total:.0f} s"
        + (f" (temas relacionados: {', '.join(extra[:6])})" if extra else ""))
    return {"segments": chosen, "duration": round(sum(c["end"] - c["start"] for c in chosen), 1),
            "related": extra, "found": len(cands), "title": title,
            "hook": engine.make_hook(f"Todo sobre: {name}")}
