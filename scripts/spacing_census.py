"""Spacing census over a VCP source snapshot (issue #29).

Issue #29 records two spacing classes in the Sanskrit text: "space where none
exists" and "no space where one exists".  Both are decisions about word
boundaries inside letter runs, which no whitespace regex can see.  What CAN be
measured without proofreading is separated here into three layers:

  M  mechanical whitespace  - double spaces, punctuation glued to letters;
                              an error here is unambiguous;
  S1 split-word proxy       - adjacent tokens `x y` where `xy` is a VCP
                              headword/alternate and neither `x` nor `y` is
                              one: candidates for a wrongly inserted space;
  S2 joined-word proxy      - tokens of 16+ unbroken letters, split into those
                              that are a plain compound of two known
                              headwords and the rest.

S1/S2 are CANDIDATE COUNTS, not error counts: every hit needs the scan before
any correction is filed (csl-corrections workflow).  S2 has no discriminating
power by design - its examples are ordinary sandhi compounds - and is reported
only to show that lexicon lookup cannot find a missing space.  Read-only; exit
0 always unless an input cannot be read.

  python scripts/spacing_census.py                         # snapshot in repo
  python scripts/spacing_census.py path/to/vcp.txt --json
  python scripts/spacing_census.py --examples 20

Evidence for https://github.com/sanskrit-lexicon/VCP/issues/29 (H9312).
"""

import argparse
import collections
import io
import json
import re
import sys

DEFAULT = "vac-vcp-cmp1a/vcp.txt"
STRUCTURAL = ("<L>", "<LEND>", "<H>", "<P>", "<pc>")
ENTRY_RE = re.compile(r"^<L>\d+<pc>[^<]*<k1>(.*?)<k2>(.*)$")
TAG_RE = re.compile(r"<[^>]*>")
HEADWORD_SEP_RE = re.compile(r"\s*¦\s*")
LONG_TOKEN = 16  # letters
SHORT_FRAGMENT = 2  # letters


def load(path):
    with io.open(path, encoding="utf-8") as handle:
        return [line.rstrip("\r\n") for line in handle]


def headwords(lines):
    known = set()
    for line in lines:
        match = ENTRY_RE.match(line)
        if match:
            known.update(w.strip() for w in match.groups() if w.strip())
    return known


def body_lines(lines):
    out = []
    for number, line in enumerate(lines, 1):
        if line.startswith(STRUCTURAL) or "https://" in line:
            # structural tag lines and provenance lines (contributor | URL) are
            # not dictionary text: 'github.com' is not a glued period.
            continue
        # '¦' separates headword from gloss: collapse it WITH its surrounding
        # spaces, otherwise every entry line counts as a double space.
        text = HEADWORD_SEP_RE.sub(" ", TAG_RE.sub("", line))
        if text.strip():
            out.append((number, text))
    return out


def strip_punct(token):
    """Bare leading/trailing letters of a token, or None when it has none."""
    match = re.fullmatch(r"[^A-Za-z]*([A-Za-z]+)[^A-Za-z]*", token)
    return match.group(1) if match else None


def split_word_proxy(body, known):
    """`x y` adjacent letter tokens whose concatenation is a known headword."""
    hits = collections.defaultdict(list)
    for number, text in body:
        words = text.split()
        for first, second in zip(words, words[1:]):
            left, right = strip_punct(first), strip_punct(second)
            if not (left and right):
                continue
            if len(left) > SHORT_FRAGMENT and len(right) > SHORT_FRAGMENT:
                continue
            joined = left + right
            if joined in known and left not in known and right not in known:
                hits[joined].append((number, f"{left} {right}"))
    return hits


def joined_word_proxy(body, known):
    """16+ letter tokens: plain compound of two known headwords, or unresolved."""
    compounds, unresolved = 0, []
    for number, text in body:
        for token in text.split():
            bare = strip_punct(token)
            if not bare or len(bare) < LONG_TOKEN or not bare.isalpha():
                continue
            cut = next(
                (
                    i
                    for i in range(3, len(bare) - 2)
                    if bare[:i] in known and bare[i:] in known
                ),
                None,
            )
            if cut is None:
                unresolved.append((number, bare))
            else:
                compounds += 1
    return compounds, unresolved


def census(path, examples):
    lines = load(path)
    known = headwords(lines)
    body = body_lines(lines)
    text = " ".join(t for _, t in body)
    tokens = text.split()

    split = split_word_proxy(body, known)
    compounds, unresolved = joined_word_proxy(body, known)

    return {
        "file": path,
        "lines": len(lines),
        "entries": sum(1 for line in lines if line.startswith("<L>")),
        "distinct_headwords_k1_k2": len(known),
        "body_lines": len(body),
        "body_chars": len(text),
        "whitespace_tokens": len(tokens),
        "M1_body_lines_with_double_space": sum(1 for _, t in body if re.search(r"\S  +\S", t)),
        "M2_letter_comma_or_semicolon_letter": len(re.findall(r"[A-Za-z][,;][A-Za-z]", text)),
        "M3_letter_period_letter": len(re.findall(r"[A-Za-z]\.[A-Za-z]", text)),
        "M4_spaced_danda": len(re.findall(r" \. ", text)),
        "S1_split_word_candidates": sum(len(v) for v in split.values()),
        "S1_split_word_distinct": len(split),
        "S1_top": [
            {"joined": k, "hits": len(v), "first_line": v[0][0], "as": v[0][1]}
            for k, v in sorted(split.items(), key=lambda kv: -len(kv[1]))[:examples]
        ],
        "S2_long_tokens_16plus": compounds + len(unresolved),
        "S2_two_part_compound_of_known_headwords": compounds,
        "S2_everything_else_upper_bound_only": len(unresolved),
        "S2_examples": [{"line": n, "token": t} for n, t in unresolved[:examples]],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", nargs="?", default=DEFAULT, help="VCP source snapshot (default: repo copy)")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a text report")
    parser.add_argument("--examples", type=int, default=12, help="examples to list per proxy")
    args = parser.parse_args()

    result = census(args.file, args.examples)
    s1_top, s2_ex = result.pop("S1_top"), result.pop("S2_examples")
    if args.json:
        print(json.dumps({**result, "S1_top": s1_top, "S2_examples": s2_ex}, ensure_ascii=False, indent=2))
        return 0
    for key, value in result.items():
        print(f"{key:44s} {value}")
    print("S1 top (joined headword, hits, first line, as printed):")
    for row in s1_top:
        print(f"  {row['joined']:<24s} x{row['hits']:<3d} line {row['first_line']:<7d} {row['as']}")
    print("S2 examples (line, token) - ordinary compounds, listed to show the proxy cannot discriminate:")
    return 0


if __name__ == "__main__":
    sys.exit(main())
