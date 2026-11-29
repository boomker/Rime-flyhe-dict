#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""应用错音裁决：按 .tmp/adjudication.json + .tmp/wrong_code_words.json 修正词库编码。

- keep_combo：8105 缺载的真实读音 -> 写入 tools/go/rime/读音裁决.txt（字 小鹤码），
  供 gen_flypy_hanzi_map.py --8105 模式合并进字级基准。
- char_fix：整组合修正（把错音节的读音改为指定全拼，经 flypy_codec 转换）。
- word_fix：按词修正（单字位修正 / full 整词重编码）。
- 拆分组合（射干/栝楼/挟/辗/嗲）内建逐词规则。
"""
import collections
import json
import os
import sys

REPO = "/Users/cyzhu/gitrepos/rime-dicts/flyhe-fast"
sys.path.insert(0, os.path.join(REPO, "tools", "python"))
from flypy_codec import convert_to_flypy, is_valid_flypy_code  # noqa: E402

DICTS = [
    "flypy_base.dict.yaml",
    *[f"flypy_ext{i}.dict.yaml" for i in range(1, 6)],
    "flypy_zhwiki.dict.yaml",
    "flypy_sghot.dict.yaml",
]
STRIP = " ·-"


def norm_chars(word):
    return [c for c in word if c not in STRIP]


def load():
    adj = json.load(open(f"{REPO}/.tmp/adjudication.json", encoding="utf-8"))
    combos = json.load(open(f"{REPO}/.tmp/wrong_code_words.json", encoding="utf-8"))
    return adj, combos


def iter_dict(path):
    in_hdr = False
    for i, line in enumerate(open(path, encoding="utf-8").read().split("\n")):
        if line == "---":
            in_hdr = True
            yield i, line, False
            continue
        if in_hdr:
            if line == "...":
                in_hdr = False
            yield i, line, False
            continue
        yield i, line, True


def main():
    adj, combos = load()

    # ---- 1. 裁决表 ----
    keep = []
    seen = set()
    for entry in adj["keep_combo"]:
        parts = entry.split("|")
        if len(parts) != 2 or parts[1] == "none" or entry.endswith("KEEPNO"):
            continue
        ch, code = parts
        if not is_valid_flypy_code(code):
            print(f"[跳过非法] {entry}")
            continue
        if (ch, code) not in seen:
            seen.add((ch, code))
            keep.append((ch, code))
    with open(f"{REPO}/tools/go/rime/读音裁决.txt", "w", encoding="utf-8") as f:
        f.write("# 字 -> 小鹤码 裁决补充（8105 缺载的真实读音；2026-11-29 逐组合裁决）\n")
        f.write("# 来源: 错音检测人工裁决（详见 .tmp/adjudication.json 流程）\n")
        for ch, code in sorted(keep):
            f.write(f"{ch} {code}\n")
    print(f"裁决表: {len(keep)} 条 -> tools/go/rime/读音裁决.txt")

    # ---- 2. 词库行索引 ----
    data = {}
    for name in DICTS:
        path = f"{REPO}/{name}"
        lines = open(path, encoding="utf-8").read().split("\n")
        data[name] = lines
    word_rows = collections.defaultdict(list)  # word -> [(dict, line_idx, code, freq)]
    for name in DICTS:
        for i, (idx, line, body) in enumerate(iter_dict(f"{REPO}/{name}")):
            if not body:
                continue
            p = line.split("\t")
            if len(p) >= 2 and p[0] and not p[0].startswith("#"):
                data.setdefault("_rows", True)
                word_rows[p[0]].append((name, idx, p[1] if len(p) > 1 else "", p[2] if len(p) > 2 else ""))

    changes = collections.Counter()
    detail = []

    def replace_syl(name, idx, word, char, wrong_syl, new_py):
        """把 word 行中 错码音节(位于 char 对齐位) 替换为 new_py 转换后的码。"""
        lines = data[name]
        p = lines[idx].split("\t")
        code = p[1]
        syls = code.split()
        chars = norm_chars(word)
        new_code = convert_to_flypy(new_py)
        if not is_valid_flypy_code(new_code):
            detail.append(f"[非法目标码] {word} {new_py}")
            return False
        hit = False
        for pos, ch in enumerate(chars):
            if ch == char and pos < len(syls) and syls[pos] == wrong_syl:
                syls[pos] = new_code
                hit = True
        if hit:
            p[1] = " ".join(syls)
            lines[idx] = "\t".join(p)
            changes[name] += 1
        return hit

    def reencode(name, idx, word, pys):
        chars = norm_chars(word)
        codes = [convert_to_flypy(py) for py in pys]
        if len(chars) != len(codes) or not all(is_valid_flypy_code(c) for c in codes):
            detail.append(f"[重编码失败] {word} {pys}")
            return False
        lines = data[name]
        p = lines[idx].split("\t")
        p[1] = " ".join(codes)
        lines[idx] = "\t".join(p)
        changes[name] += 1
        return True

    # ---- 3. char_fix（整组合）----
    for key, spec in adj["char_fix"].items():
        if spec is None or "|" not in key:
            continue
        ch, wrong_syl = key.split("|")
        keep_words = set(spec.get("keep_words", []))
        for word, code in combos.get(key, []):
            if word in keep_words:
                continue
            for (name, idx, c, fr) in word_rows.get(word, []):
                replace_syl(name, idx, word, ch, wrong_syl, spec["to"])

    # ---- 4. 拆分组合 ----
    def fix_words_matching(key, patterns, to):
        for word, code in combos.get(key, []):
            if any(ptn in word for ptn in patterns):
                for (name, idx, c, fr) in word_rows.get(word, []):
                    ch, wrong_syl = key.split("|")
                    replace_syl(name, idx, word, ch, wrong_syl, to)

    fix_words_matching("射|ye", ["射干"], "she")
    fix_words_matching("栝|ko", ["栝楼", "栝蒌", "栝子"], "gua")
    fix_words_matching("挟|jx", ["挟藏", "挟义", "挟主行令", "暴力挟持", "胆火挟痰", "肝火挟痰", "头挟施泽", "暑多挟湿", "正挟朱选", "阴虚挟湿", "打挟"], "xie")
    fix_words_matching("辗|nm", ["转辗", "辗顾"], "zhan")
    fix_words_matching("嗲|dp", ["装嗲"], "dia")

    # ---- 5. word_fix ----
    for word, spec in adj["word_fix"].items():
        rows = word_rows.get(word, [])
        if not rows:
            detail.append(f"[词条缺失] {word}")
            continue
        if "full" in spec:
            for (name, idx, c, fr) in rows:
                reencode(name, idx, word, spec["full"])
        else:
            ch = spec["char"]
            # 找该词对应的 (char, wrong_syl) 组合
            wrong_syl = None
            for key in combos:
                c0, s0 = key.split("|")
                if c0 != ch:
                    continue
                if any(w == word for w, _ in combos[key]):
                    wrong_syl = s0
                    break
            if wrong_syl is None:
                detail.append(f"[无组合] {word} {ch}")
                continue
            for (name, idx, c, fr) in rows:
                replace_syl(name, idx, word, ch, wrong_syl, spec["to"])

    # ---- 6. 落盘 ----
    for name in DICTS:
        with open(f"{REPO}/{name}", "w", encoding="utf-8") as f:
            f.write("\n".join(data[name]))

    print("修正行数:", dict(changes), "| 合计", sum(changes.values()))
    for d in detail[:20]:
        print(" ", d)


if __name__ == "__main__":
    main()
