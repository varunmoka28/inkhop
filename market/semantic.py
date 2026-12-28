"""Search by meaning: works out ahead of time which icons suit each everyday English word.

    uv run --no-project --with fastembed==0.10.0 python3 -B market/semantic.py    writes semantic.json

The model (all-MiniLM-L6-v2, Apache-2.0, free, runs on this computer) is used only here.
The page gets a plain table, word -> icons, so a phone runs no model and calls no service.
Run again after icons or keywords change; an icon missing from the table is still found by keyword.
"""
import json
import re
from pathlib import Path

import numpy as np
from fastembed import TextEmbedding

HERE = Path(__file__).resolve().parent
MODEL = "sentence-transformers/all-MiniLM-L6-v2"
FLOOR, KEEP, SHARE, TOP = 0.32, 0.24, 0.6, 24   # best match needed; other matches; share of best; most per word
STOP = set("""a an and are as at be been but by can did do does for from had has have he her him his how i if in
into is it its me my no not of off on or our out she so some such than that the their them then there these they
this those to too up us was we were what when where which who whom why will with would you your""".split())


def units(model, texts):
    v = np.array(list(model.embed(texts, batch_size=256)))
    return v / np.linalg.norm(v, axis=1, keepdims=True)


def main():
    model = TextEmbedding(MODEL)
    entries = {p.stem: json.loads(p.read_text()) for p in sorted((HERE / "entries").glob("*.json"))}
    names = list(entries)
    # The meaning of an icon: its title with its keywords, and its title alone, half each.
    icons = (units(model, [f"{e['title']}: {', '.join(e['words'])}" for e in entries.values()])
             + units(model, [e["title"] for e in entries.values()])) / 2
    # Everyday words: the whole words the model's own tokenizer knows, plus every keyword.
    vocab = set(model.model.tokenizer.get_vocab()) | {w for e in entries.values() for w in e["words"]}
    words = sorted(w for w in vocab if re.fullmatch(r"[a-z][a-z0-9-]+", w) and w not in STOP)
    monogram = np.array([n.startswith(("letter-", "letters-")) and n != "letter-hop" for n in names])
    table = {}
    for start in range(0, len(words), 4096):
        part = words[start:start + 4096]
        for word, scores in zip(part, units(model, part) @ icons.T):
            scores[monogram] = 0                              # letter icons stand for a name, not a meaning
            order = np.argsort(-scores, kind="stable")[:TOP]
            best = scores[order[0]]
            if best >= FLOOR:
                table[word] = [x for i in order if scores[i] >= max(KEEP, SHARE * best)
                               for x in (int(i), int(round(float(scores[i]) * 100)))]
    out = {"model": MODEL, "licence": "Apache-2.0", "icons": names, "stop": sorted(STOP), "words": table}
    (HERE / "semantic.json").write_text(json.dumps(out, separators=(",", ":")) + "\n")
    print(len(names), "icons,", len(words), "words read,", len(table), "with a match")


if __name__ == "__main__":
    main()
