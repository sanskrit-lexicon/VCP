"""Census of vac-vcp-cmp1a/picturedata.txt against vac2.txt / vcp2.txt (issue #19).

picturedata.txt holds the 195 meld lines that vac00a.py replaced by '?' in
vac2.txt on 18-03-2021 (commit 1bc92c7).  The selection rule in vac00a.py is
`vcp == '<Picture>' or len(te) >= 300`.  This script answers, from the data
alone, what those two criteria actually caught:

  * how many records each criterion accounts for (and both);
  * what the TE side looks like where Cologne has '<Picture>';
  * what the Cologne counterpart of a "long" TE line is (a table row of
    numbers, ordinary text, ...);
  * whether the prose swallowed by a long TE line is unique, or a copy of the
    text that follows it on ordinary lines (shingle coverage).

Read-only.  Nothing is written.  Exit status is 0 when every canary holds.

  python scripts/picturedata_census.py            # text report
  python scripts/picturedata_census.py --json     # machine-readable
  python scripts/picturedata_census.py --dir vac-vcp-cmp1a

Evidence for https://github.com/sanskrit-lexicon/VCP/issues/19 (H9312).
"""

import argparse
import collections
import io
import json
import re
import statistics
import sys

TE_RE = re.compile(r"^(\d+):(\S):\s+te: ?(.*)$")
VCP_RE = re.compile(r"^(\d+):(\S):\s+vcp: ?(.*)$")
LINE_RE = re.compile(r"^(\d+):(\S):\s+(\w+): ?(.*)$")
NUMERIC_ROW_RE = re.compile(r"^<>\s*[\d\s.,/]*$")
TABLE_CELL_RE = re.compile(r"<C\d+>")  # <C1>30 <C2>31 ... : a tagged table cell
NUMBER_FIRST_RE = re.compile(r"^<>\s*\d")  # a number, then a page marker or a word
TAG_RE = re.compile(r"</?([A-Za-z]+)[0-9]?>")

LONG_LEN = 300  # vac00a.py: lt >= 300
BIG_LEN = 8000  # a blob this size spans hundreds of ordinary lines
SHINGLE = 40  # letters per shingle
STRIDE = 11  # sampling stride over the blob
WINDOW_MIN = 400  # ordinary lines looked at after a blob, at minimum
CHARS_PER_LINE = 40  # conservative: lines carry ~52 letters


def load(path):
    with io.open(path, encoding="utf-8") as handle:
        return [line.rstrip("\r\n") for line in handle]


def text_of(line):
    match = LINE_RE.match(line)
    return match.group(4) if match else None


def read_records(path):
    """picturedata.txt: triples <te line> / <vcp line> / ';'."""
    raw = load(path)
    if len(raw) % 3:
        raise SystemExit(f"{path}: {len(raw)} lines, not a multiple of 3")
    records = []
    for idx in range(0, len(raw), 3):
        te, vcp, sep = raw[idx], raw[idx + 1], raw[idx + 2]
        m_te, m_vcp = TE_RE.match(te), VCP_RE.match(vcp)
        if not (m_te and m_vcp and sep == ";"):
            raise SystemExit(f"{path}: malformed record at line {idx + 1}")
        if m_te.group(1) != m_vcp.group(1):
            raise SystemExit(f"{path}: line-number mismatch at record {idx // 3 + 1}")
        records.append((int(m_te.group(1)), m_te.group(3), m_vcp.group(3)))
    return records


def letters(text):
    """Normalise a TE line to bare letters so spacing/tag noise drops out."""
    return re.sub(r"[^A-Za-z]+", "", re.sub(r"<[^>]*>", "", text))


def vcp_kind(vcp):
    """What Cologne put on the line: vac00a.py matches '<Picture>' exactly, so a
    picture line that carries a page marker is caught by the length rule only."""
    if vcp.startswith("<Picture>"):
        return "picture" if vcp == "<Picture>" else "picture+page-marker"
    if NUMERIC_ROW_RE.match(vcp):
        return "numeric-row"
    if TABLE_CELL_RE.search(vcp):
        return "table-cell"
    if NUMBER_FIRST_RE.match(vcp):
        return "number+text"
    return "text"


def coverage(blob, window_text):
    """Share of the blob's sampled shingles found in `window_text`."""
    body = letters(blob)
    shingles = [body[i : i + SHINGLE] for i in range(0, len(body) - SHINGLE + 1, STRIDE)]
    if not shingles:
        return 1.0, -1
    seen = {window_text[i : i + SHINGLE] for i in range(len(window_text) - SHINGLE + 1)}
    hit = sum(1 for sh in shingles if sh in seen)
    return hit / len(shingles), window_text.find(body[-SHINGLE:])


def census(directory):
    records = read_records(f"{directory}/picturedata.txt")
    vac2 = load(f"{directory}/vac2.txt")
    vcp2 = load(f"{directory}/vcp2.txt")
    placeholders = sorted(
        int(LINE_RE.match(line).group(1))
        for line in vac2
        if text_of(line) == "?" and LINE_RE.match(line)
    )
    picture_lines = sorted(
        int(LINE_RE.match(line).group(1))
        for line in vcp2
        if text_of(line) == "<Picture>" and LINE_RE.match(line)
    )

    # --- canaries: the ledger must agree with the files it describes --------
    record_lines = [r[0] for r in records]
    canaries = {
        # cross-file: every '?' in vac2.txt is one record, and only those
        "placeholder_lines_equal_records": placeholders == record_lines,
        # cross-file: every '<Picture>' of vcp2.txt was captured
        "picture_lines_all_in_records": set(picture_lines) <= set(record_lines),
        "records_sorted_ascending": all(a < b for a, b in zip(record_lines, record_lines[1:])),
        "vac2_vcp2_same_length": len(vac2) == len(vcp2),
    }

    by_picture = [r for r in records if r[2] == "<Picture>"]
    by_length = [r for r in records if len(r[1]) >= LONG_LEN]
    both = [r for r in by_picture if len(r[1]) >= LONG_LEN]
    picture_only = [r for r in by_picture if len(r[1]) < LONG_LEN]
    length_only = [r for r in by_length if r[2] != "<Picture>"]

    # --- the picture cases: what does TE carry where Cologne has <Picture>? -
    picture_only_empty = sum(1 for r in picture_only if r[1] == "")

    # --- the long cases: one TE line repeated over consecutive Cologne rows --
    regions = []
    for lnum, te, vcp in sorted(length_only):
        if regions and regions[-1]["last"] == lnum - 1 and regions[-1]["te"] == te:
            regions[-1]["rows"] += 1
            regions[-1]["last"] = lnum
        else:
            regions.append({"te": te, "len": len(te), "rows": 1, "first": lnum, "last": lnum, "vcp": vcp})
    repeated = [g for g in regions if g["rows"] > 1]

    tags = collections.Counter()
    for group in regions:
        tags.update(TAG_RE.findall(group["te"]))

    # --- redundancy: is the swallowed prose a copy of the following lines? --
    long_lines = {r[0] for r in by_length}
    seen, redundancy = set(), []
    for lnum, te, _vcp in sorted(by_length):
        if te in seen:
            continue
        seen.add(te)
        window = max(WINDOW_MIN, len(te) // CHARS_PER_LINE)
        chunk = "".join(
            letters(text_of(vac2[i]))
            for i in range(lnum, min(len(vac2), lnum + window))
            if (i + 1) not in long_lines and text_of(vac2[i]) is not None
        )
        share, tail_at = coverage(te, chunk)
        redundancy.append({"line": lnum, "len": len(te), "coverage": round(share, 3), "tail_offset": tail_at})

    def med(rows):
        return round(statistics.median([r["coverage"] for r in rows]), 3) if rows else None

    big = [r for r in redundancy if r["len"] >= BIG_LEN]
    small = [r for r in redundancy if r["len"] < BIG_LEN]
    weakest = sorted(redundancy, key=lambda r: r["coverage"])[:8]

    return {
        "records": len(records),
        "criterion_picture": len(by_picture),
        "criterion_length": len(by_length),
        "both": len(both),
        "picture_only": len(picture_only),
        "picture_only_te_empty": picture_only_empty,
        "length_only": len(length_only),
        "length_only_vcp_kind": dict(collections.Counter(vcp_kind(r[2]) for r in length_only)),
        "picture_lines_in_vcp2": len(picture_lines),
        "distinct_long_te_lines": len(regions),
        "table_regions_repeated": len(repeated),
        "records_in_repeated_regions": sum(g["rows"] for g in repeated),
        "rows_per_region_max": max((g["rows"] for g in regions), default=0),
        "long_line_len": {
            "min": min((g["len"] for g in regions), default=0),
            "median": statistics.median([g["len"] for g in regions]) if regions else 0,
            "max": max((g["len"] for g in regions), default=0),
        },
        "markup_tags_in_long_lines": dict(tags.most_common(8)),
        "redundancy_median_coverage_big": med(big),
        "redundancy_median_coverage_small": med(small),
        "redundancy_weakest": weakest,
        "largest_regions": sorted(regions, key=lambda g: -g["len"])[:6],
        "canaries": canaries,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dir", default="vac-vcp-cmp1a", help="folder holding the three input files")
    parser.add_argument("--json", action="store_true", help="print JSON instead of a text report")
    args = parser.parse_args()

    result = census(args.dir)
    regions, canaries = result.pop("largest_regions"), result.pop("canaries")

    if args.json:
        print(json.dumps({**result, "canaries": canaries}, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        for key, value in result.items():
            print(f"{key:34s} {value}")
        print("largest regions (first..last meld line, rows, TE length, first Cologne row):")
        for g in regions:
            print(f"  {g['first']}..{g['last']:<7d} rows={g['rows']:<3d} len={g['len']:<7d} {g['vcp'][:40]!r}")
        print("canaries:")
        for key, value in canaries.items():
            print(f"  {'PASS' if value else 'FAIL'}  {key}")

    if not all(canaries.values()):
        print("FAIL: a canary broke - picturedata.txt and vac2.txt disagree", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
