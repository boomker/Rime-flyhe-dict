#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""词库 diff 终裁应用工具。

输入 diff 文件（每行: 词条\\t参考码A|目标码B），按规则计算每词真值后：
1. 修补目标词典：词条命中真值表、现码恰为 diff 中 B 码且异于真值的行 -> 替换为真值（保留词频）；
   精确匹配 B 码是为了不误伤文件中其他异读行（如 口角/回调 这类合法双读对）；
2. 可选 --zhwiki: 按第一列去重，删除目标词典已收录的词条（zhwiki 为纯补充库）。

真值规则（与 2026-11 各轮裁决一致）:
    SPECIAL 命中   -> B 音节替换后为真值
    ADOPT_W 命中   -> 整词采 A
    ADOPT_PAT 命中 -> 整词采 A
    其余           -> 默认保留 B（目标文件惯例优先）

内置规则见 dict_rules.py（历轮沉淀）；本轮新增裁决经 dict_diff_dump.py 复核后
用 --rules 传入（格式见 load_rules）:
    {
      "adopt_words":  ["词1", "词2"],
      "adopt_patterns": [["字", "A音节", "B音节"], ...],
      "special": {"词条": ["错音节", "真音节"]}
    }

用法:
    # 先演练（不写文件），核对将修正/去重的条数与清单
    python3 tools/python/dict_diff_apply.py wiki_ext5-diff \\
        --target flypy_ext5.dict.yaml --zhwiki flypy_zhwiki.dict.yaml --dry-run
    # 确认无误后去掉 --dry-run 正式落盘
    python3 tools/python/dict_diff_apply.py wiki_ext5-diff \\
        --target flypy_ext5.dict.yaml --zhwiki flypy_zhwiki.dict.yaml \\
        --rules round_overrides.json
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dict_rules import ADOPT_PAT, ADOPT_W, SPECIAL


def read_yaml_lines(path):
    """读 Rime 词典全部行（保留文件头）。"""
    with open(path, encoding="utf-8") as f:
        return f.read().split("\n")


def read_pairs(path):
    """读 diff: [(词, 参考码A, 目标码B)]。"""
    pairs = []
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
            pairs.append((word, a, b))
    return pairs


def load_rules(path):
    """加载 --rules JSON 覆盖项，返回 (adopt_pat, adopt_w, special)。"""
    if not path:
        return set(), set(), {}
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    adopt_pat = {(str(p[0]), str(p[1]), str(p[2])) for p in data.get("adopt_patterns", [])}
    adopt_w = {str(w) for w in data.get("adopt_words", [])}
    special = {str(k): (str(v[0]), str(v[1])) for k, v in data.get("special", {}).items()}
    return adopt_pat, adopt_w, special


def compute_truth(pairs, adopt_pat, adopt_w, special):
    truth = {}
    for w, a, b in pairs:
        if w in special:
            bad, good = special[w]
            truth[w] = " ".join(good if t == bad else t for t in b.split())
            continue
        if len(a.split()) != len(b.split()):
            truth[w] = b
            continue
        pat = None
        for i, (ta, tb) in enumerate(zip(a.split(), b.split())):
            if ta != tb:
                ch = w[i] if i < len(w) else "?"
                pat = (ch, ta, tb)
                break
        if w in adopt_w or pat in adopt_pat:
            truth[w] = a
        else:
            truth[w] = b
    return truth


def patch_target(path, pairs, truth, dry_run):
    """修补目标词典中 现码==diff B码 且异于真值 的行（保留词频）。"""
    b_map = {w: b for w, _, b in pairs}
    lines = read_yaml_lines(path)
    out, fixed, changed = [], 0, []
    for s in lines:
        p = s.split("\t")
        if len(p) == 3 and p[0] in truth and p[1] == b_map.get(p[0]) and p[1] != truth[p[0]]:
            changed.append(f"{p[0]}\t{p[1]} -> {truth[p[0]]}\t{p[2]}")
            fixed += 1
            if not dry_run:
                s = f"{p[0]}\t{truth[p[0]]}\t{p[2]}"
        out.append(s)
    if not dry_run:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    return fixed, changed


def dict_words(path):
    """词典收录的词条集合（第一列）。"""
    words = set()
    in_hdr = False
    for s in read_yaml_lines(path):
        if s == "---":
            in_hdr = True
            continue
        if in_hdr:
            if s == "...":
                in_hdr = False
            continue
        p = s.split("\t")
        if len(p) >= 2 and p[0]:
            words.add(p[0])
    return words


def dedup_zhwiki(path, covered_words, dry_run):
    """按第一列去重：删除 zhwiki 中已被目标词典收录的词。"""
    lines = read_yaml_lines(path)
    out, removed = [], 0
    in_hdr = False
    for s in lines:
        if s == "---":
            in_hdr = True
            out.append(s)
            continue
        if in_hdr:
            if s == "...":
                in_hdr = False
            out.append(s)
            continue
        p = s.split("\t")
        if len(p) >= 2 and p[0] in covered_words:
            removed += 1
            continue
        out.append(s)
    if not dry_run:
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(out))
    return removed, len(out)


def main():
    parser = argparse.ArgumentParser(description="词库 diff 终裁应用工具")
    parser.add_argument("diff", help="diff 文件 (词条\\tA|B)")
    parser.add_argument("--target", required=True, help="待修补的目标词典 .yaml")
    parser.add_argument("--zhwiki", help="补充词典, 按第一列对目标词集去重")
    parser.add_argument("--rules", help="本轮特例 JSON (adopt_words/adopt_patterns/special)")
    parser.add_argument("--dry-run", action="store_true", help="演练: 只报告不写盘")
    args = parser.parse_args()

    pairs = read_pairs(args.diff)
    extra_pat, extra_w, extra_special = load_rules(args.rules)
    adopt_pat = ADOPT_PAT | extra_pat
    adopt_w = ADOPT_W | extra_w
    special = dict(SPECIAL)
    special.update(extra_special)

    truth = compute_truth(pairs, adopt_pat, adopt_w, special)
    fixed, changed = patch_target(args.target, pairs, truth, args.dry_run)

    mode = "[演练]" if args.dry_run else "[落盘]"
    print(f"{mode} {args.target}: 命中真值词 {len(truth)} | 修正 {fixed} 行")
    for c in changed[:20]:
        print("   ", c)
    if len(changed) > 20:
        print(f"    …共 {fixed} 行")

    if args.zhwiki:
        covered = dict_words(args.target)
        removed, remain = dedup_zhwiki(args.zhwiki, covered, args.dry_run)
        print(f"{mode} {args.zhwiki}: 去重删除 {removed} 条 | 剩余行 {remain}")


if __name__ == "__main__":
    main()
