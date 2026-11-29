#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词库 diff 模式分组查看工具。

输入 diff 文件（每行: 词条\\t参考码A|目标码B，# 与空行忽略），按首个错位
(字符, A音节, B音节) 分组统计，输出各组词数与样例，供人工逐组裁决。

用法:
    python3 tools/python/dict_diff_dump.py wiki_ext5-diff
    python3 tools/python/dict_diff_dump.py wiki_ext5-diff --top 30
    python3 tools/python/dict_diff_dump.py wiki_ext5-diff --syl logs/zhwiki.dict.yaml
        # --syl: 用源词典构建 码->拼音 反查，把两音节原码还原成拼音候选便于判读
"""

import argparse
import collections
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def read_pairs(path):
    """读 diff: 返回 [(词, A码, B码)]；音节数不等与同码行单独归类。"""
    same, lendiff, pairs = [], [], []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            word = parts[0]
            a, b = [c.strip() for c in parts[1].split("|")]
            if len(a.split()) != len(b.split()):
                lendiff.append((word, a, b))
            elif a == b:
                same.append(word)
            else:
                pairs.append((word, a, b))
    return pairs, lendiff, same


def first_pattern(word, a, b):
    """首个错位 -> (词中字符, A音节原码, B音节原码)。"""
    for i, (ta, tb) in enumerate(zip(a.split(), b.split())):
        if ta != tb:
            ch = word[i] if i < len(word) else "?"
            return (ch, ta, tb)
    return None


def build_syl_map(dict_path):
    """从源词典构建 码->拼音候选集（仅用于判读展示，不参与裁决）。"""
    import io

    from flypy_codec import convert_to_flypy, normalize_pinyin_text

    code2syl = collections.defaultdict(set)
    in_hdr = False
    with open(dict_path, encoding="utf-8") as f:
        for line in f:
            s = line.rstrip("\n")
            if s == "---":
                in_hdr = True
                continue
            if in_hdr:
                if s == "...":
                    in_hdr = False
                continue
            parts = s.split("\t")
            if len(parts) != 3:
                continue
            pt = normalize_pinyin_text(parts[1]).split()
            ct = convert_to_flypy(parts[1]).split()
            if len(pt) == len(ct):
                for x, y in zip(pt, ct):
                    code2syl[y].add(x)
    return code2syl


def main():
    parser = argparse.ArgumentParser(description="词库 diff 模式分组查看工具")
    parser.add_argument("diff", help="diff 文件 (词条\\tA|B)")
    parser.add_argument("--top", type=int, default=15, help="每组展示词数上限 (默认 15)")
    parser.add_argument("--syl", help="源词典路径, 反查音节拼音辅助判读")
    args = parser.parse_args()

    pairs, lendiff, same = read_pairs(args.diff)
    syl = build_syl_map(args.syl) if args.syl else None

    groups = collections.defaultdict(list)
    for w, a, b in pairs:
        pat = first_pattern(w, a, b)
        if pat:
            groups[pat].append((w, a, b))

    def show(tok):
        if not syl:
            return tok
        return "/".join(sorted(syl.get(tok, {"?"})))

    print(f"共 {len(pairs)} 对异码 | {len(same)} 对同码(冗余) | 音节数不等 {len(lendiff)}")
    for w, a, b in lendiff[:10]:
        print(f"  [音节数不等] {w}\t{a} | {b}")
    print()
    for pat, lst in sorted(groups.items(), key=lambda x: -len(x[1])):
        ch, ta, tb = pat
        words = [w for w, _, _ in lst]
        head = f"{ch}  {show(ta)}({ta}) -> {show(tb)}({tb})"
        print(f"### {head}   {len(words)} 词")
        print("    " + " ".join(words[: args.top]) + (" …" if len(words) > args.top else ""))
        print()


if __name__ == "__main__":
    main()
