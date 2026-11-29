#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""错字修正候选生成器。

输入：Go 检查的错别字报告（.tmp/typos.txt，格式 "词 - 错词"）+ 全量词库 + 错词表。
输出：修正候选表 .tmp/typo_fixes.tsv（TSV: 类型\\t错词\\t建议修正\\t证据\\t候选明细）
      - 整词错形：同码同长、非错词表内的语料候选，按语料频次排序
      - 包含式：在错子串跨度上同码同长替换的候选
候选唯一或显著占优者标 auto；其余留人工裁决。proper-noun 保护清单单独输出。
"""

import collections
import json
import os
import re
import sys

REPO_ROOT = "/Users/cyzhu/gitrepos/rime-dicts/flyhe-fast"
TYPOS = os.path.join(REPO_ROOT, ".tmp", "typos.txt")
OUT = os.path.join(REPO_ROOT, ".tmp", "typo_fixes.tsv")
WRONGLIST = os.path.join(REPO_ROOT, "tools/go/rime/错别字.txt")
DICTS = [
    "flypy_base.dict.yaml",
    *[f"flypy_ext{i}.dict.yaml" for i in range(1, 6)],
    "flypy_zhwiki.dict.yaml",
    "flypy_sghot.dict.yaml",
]

STRIP = re.compile(r"[ ·-]")


def iter_entries(path):
    in_hdr = False
    with open(path, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if s == "---":
                in_hdr = True
                continue
            if in_hdr:
                if s == "...":
                    in_hdr = False
                continue
            p = s.split("\t")
            if len(p) < 3 or not p[0] or p[0].startswith("#"):
                continue
            yield p[0], p[1].strip(), int(p[2]) if p[2].isdigit() else 0


def load_wronglist():
    wrong, exact_mark, filt = set(), set(), set()
    in_filter = False
    for line in open(WRONGLIST, encoding="utf-8"):
        s = line.rstrip("\n")
        if s.startswith("# -_-"):
            in_filter = True
            continue
        if not s or s.startswith("#"):
            continue
        if in_filter:
            filt.add(s)
        elif s.startswith("="):
            exact_mark.add(s.lstrip("= "))
        else:
            wrong.add(s)
    return wrong, exact_mark, filt


def load_findings():
    exact, contain = {}, {}
    for s in open(TYPOS, encoding="utf-8"):
        s = s.rstrip("\n")
        t, _, w = s.partition(" - ")
        if t == w:
            exact.setdefault(t, w)
        else:
            contain.setdefault(t, w)
    return exact, contain


def main():
    wrong, exact_mark, filt = load_wronglist()
    findings_exact, findings_contain = load_findings()

    # 词库索引
    entries = []  # (word, code, freq)
    word_rows = collections.defaultdict(list)  # word -> [(code, freq)]
    code_index = collections.defaultdict(list)  # normalized(code) -> [(word, freq)]
    for name in DICTS:
        path = os.path.join(REPO_ROOT, name)
        if not os.path.exists(path):
            continue
        for w, c, fr in iter_entries(path):
            entries.append((w, c, fr))
            word_rows[w].append((c, fr))
            code_index[c].append((w, fr))

    norm = lambda s: STRIP.sub("", s)

    rows = []  # (类型, 错词, 建议, 证据, 明细)
    keep_proper = []  # 疑似专名，不自动修

    # ---- 整词错形 ----
    for w in sorted(findings_exact):
        rows_list = word_rows.get(w) or []
        if not rows_list:
            rows.append(("exact-lost", w, "", "词条不在词库?", ""))
            continue
        code = rows_list[0][0]
        nlen = len(norm(w))
        cands = []
        for w2, fr in code_index.get(code, []):
            if w2 == w or w2 in wrong or w2 in exact_mark:
                continue
            if len(norm(w2)) != nlen:
                continue
            cands.append((w2, fr))
        cands.sort(key=lambda x: -x[1])
        # 合并同候选频次（双读行会重复计数）
        agg = collections.Counter()
        for w2, fr in cands:
            agg[w2] += fr
        ranked = agg.most_common()
        if not ranked:
            rows.append(("exact-nocand", w, "", f"code={code}", ""))
        elif len(ranked) == 1 or ranked[0][1] >= 3 * max(ranked[1][1], 1):
            rows.append(("exact-auto", w, ranked[0][0], f"code={code} ev={ranked[0][1]}", str(ranked[:3])))
        else:
            rows.append(("exact-ambig", w, ranked[0][0], f"code={code} ev={ranked[0][1]}", str(ranked[:4])))

    # ---- 包含式 ----
    for w, sub in sorted(findings_contain.items()):
        rows_list = word_rows.get(w) or []
        if not rows_list:
            rows.append(("contain-lost", w, "", f"子串={sub}", ""))
            continue
        code = rows_list[0][0]
        raw = w
        spans = [m.start() for m in re.finditer(re.escape(sub), raw)]
        if not spans:
            rows.append(("contain-spanerr", w, "", f"子串={sub} 不在词中(含·-)", ""))
            continue
        s, e = spans[0], spans[0] + len(sub)
        nlen = len(norm(raw))
        cands = collections.Counter()
        for w2, fr in code_index.get(code, []):
            if w2 == raw or w2 in wrong or w2 in exact_mark:
                continue
            if len(norm(w2)) != nlen:
                continue
            # 替换跨度后须与候选一致：候选去掉子串跨度后 == 原词去掉后
            if len(w2) == len(raw) and w2[:s] == raw[:s] and w2[e:] == raw[e:]:
                cands[w2[s:e]] += fr
        ranked = cands.most_common()
        if not ranked:
            rows.append(("contain-nocand", w, "", f"子串={sub} code={code}", ""))
        elif len(ranked) == 1 or ranked[0][1] >= 3 * max(ranked[1][1], 1):
            rows.append(("contain-auto", w, ranked[0][0], f"子串={sub} ev={ranked[0][1]}", str(ranked[:3])))
        else:
            rows.append(("contain-ambig", w, ranked[0][0], f"子串={sub} ev={ranked[0][1]}", str(ranked[:4])))

    with open(OUT, "w", encoding="utf-8") as f:
        for r in rows:
            f.write("\t".join(r) + "\n")

    stat = collections.Counter(r[0] for r in rows)
    print("候选分布:", dict(stat))
    print(f"写盘 {OUT} ({len(rows)} 行)")


if __name__ == "__main__":
    main()
