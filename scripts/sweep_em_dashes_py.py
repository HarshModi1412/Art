"""Find, and optionally replace, em dashes inside Python string literals that
can reach a seller: error messages, insight text, reasons, captions.

The JavaScript twin (sweep_em_dashes.py) covers smart.js. This one covers the
server, which writes much of what the app shows. Like the JS sweep it never
touches comments, and it also leaves alone:

  * docstrings (a string that is a whole statement on its own)
  * strings used to MATCH text someone else wrote: arguments to .split(),
    .replace(), .startswith(), .endswith(), .strip(), .index(), .find(), .count()
    and any line that names a separator ("sep"), because changing those
    changes what the code recognises, not what the seller reads

How text is rewritten (only with --write):
  * " — " between words becomes ", "
  * "— " at the start of a string becomes ""   (a leading dash in a fragment)
  * " —" at the end of a string becomes ","
  * a lone "—" (a "no value" marker) becomes the en dash "–"
  * "word—word" becomes "word, word"

Run:  python scripts/sweep_em_dashes_py.py FILE...            report only
      python scripts/sweep_em_dashes_py.py FILE... --write    rewrite
"""
from __future__ import annotations

import io
import re
import sys
import tokenize

EM = "\u2014"
_MATCH_CALL = re.compile(r"\.(split|rsplit|replace|startswith|endswith|strip|lstrip|rstrip|"
                         r"index|find|rfind|count|partition|rpartition)\(\s*$")
_SKIP_LINE = re.compile(r"\bsep\b|\bseps\b|_SEPS|for sep in")


def _fix(text: str) -> str:
    if text.strip() == EM:
        return text.replace(EM, "\u2013")
    text = re.sub(r"\s+" + EM + r"\s+", ", ", text)
    text = re.sub(r"^" + EM + r"\s+", "", text)
    text = re.sub(r"\s+" + EM + r"$", ",", text)
    text = re.sub(r"(?<=\w)" + EM + r"(?=\w)", ", ", text)
    text = text.replace(EM, "\u2013")
    # ", ," or ",," can appear where a comma already stood before the dash
    text = re.sub(r",\s*,", ",", text)
    return text


def process(path: str, write: bool) -> tuple[int, list[str]]:
    src = open(path, encoding="utf-8").read()
    if EM not in src:
        return 0, []
    lines = src.splitlines(keepends=True)
    offsets = [0]
    for ln in lines:
        offsets.append(offsets[-1] + len(ln))

    def pos(rc):
        return offsets[rc[0] - 1] + rc[1]

    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    edits, notes = [], []
    prev_sig = None          # last significant token before this one
    for i, tok in enumerate(toks):
        kind = tok.type
        is_str = kind == tokenize.STRING or kind == getattr(tokenize, "FSTRING_MIDDLE", -1)
        if is_str and EM in tok.string:
            line = lines[tok.start[0] - 1]
            before = line[:tok.start[1]]
            # a docstring: a plain string that is a statement by itself
            nxt = next((t for t in toks[i + 1:] if t.type not in (tokenize.NL, tokenize.COMMENT)), None)
            docstring = (kind == tokenize.STRING and before.strip() == ""
                         and (prev_sig is None or prev_sig.type in (tokenize.NEWLINE, tokenize.INDENT,
                                                                    tokenize.DEDENT)
                              or prev_sig.string == ":")
                         and nxt is not None and nxt.type in (tokenize.NEWLINE, tokenize.ENDMARKER))
            if docstring:
                pass
            elif (_MATCH_CALL.search(before) or _SKIP_LINE.search(line)
                  or re.match(r"\s*(not\s+)?in\b", line[tok.end[1]:] if tok.end[0] == tok.start[0] else "")):
                notes.append(f"{path}:{tok.start[0]}: left alone, used for matching")
            else:
                new = _fix(tok.string)
                if new != tok.string:
                    edits.append((pos(tok.start), pos(tok.end), new))
        if kind not in (tokenize.NL, tokenize.COMMENT):
            prev_sig = tok
    if write and edits:
        out = src
        for a, b, new in sorted(edits, reverse=True):
            out = out[:a] + new + out[b:]
        compile(out, path, "exec")
        open(path, "w", encoding="utf-8").write(out)
    return len(edits), notes


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--write"]
    write = "--write" in sys.argv
    total = 0
    for p in args:
        n, notes = process(p, write)
        total += n
        for x in notes:
            print(x)
        if n:
            print(f"{p}: {n} string(s) {'rewritten' if write else 'to rewrite'}")
    print(f"total: {total}")
