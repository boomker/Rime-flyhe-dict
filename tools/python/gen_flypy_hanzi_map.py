#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 tools/go/rime/汉字小鹤映射.txt —— Go 词库检查工具的 字->小鹤码 映射。

扫描全部 flypy 词库（base/ext1-5/zhwiki/sghot/stock），按 词内字符与编码音节的
位次对齐，收集每个汉字实际出现过的小鹤码集合。与 dict_diff_dump.py 的
build_syl_map 同源同约定（codec 为 flypy_codec.py，ia→x/in→b/un→y/零声母ee 等）。

产物供 tools/go 的「注音校验」使用：词库中每个字的编码音节必须出现在该字的
已知码集合中，否则报「注音错误 or 字表未包含的汉字及注音」。映射是生成时刻的
静态快照，之后新引入的错码会被检出。

用法:
    python3 tools/python/gen_flypy_hanzi_map.py            # 语料自洽模式（默认）
    python3 tools/python/gen_flypy_hanzi_map.py --dry-run  # 只统计不写盘
    python3 tools/python/gen_flypy_hanzi_map.py --8105 wusong/cn_dicts/8105.dict.yaml
        # 上游基准模式：8105 字表 + 汉字拼音映射.txt 的读音转小鹤作为字级基准；
        # 8105/映射未覆盖的字回落到语料码。用于错音检测（临时依赖）。
"""

import argparse
import collections
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO_ROOT, "tools", "python"))

from flypy_codec import convert_to_flypy, is_valid_flypy_code  # noqa: E402

OUT = os.path.join(REPO_ROOT, "tools", "go", "rime", "汉字小鹤映射.txt")
SUPPLEMENT = os.path.join(REPO_ROOT, "tools", "go", "rime", "汉字拼音映射.txt")
DICTS = [
    "flypy_base.dict.yaml",
    *[f"flypy_ext{i}.dict.yaml" for i in range(1, 6)],
    "flypy_zhwiki.dict.yaml",
    "flypy_sghot.dict.yaml",
    "flypy_stock.dict.yaml",
]


def iter_entries(path):
    """产出 (词, 小鹤码) 二元组；跳过头、注释、空行与音节数不符的行。"""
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
            if len(p) < 2 or not p[0] or p[0].startswith("#"):
                continue
            yield p[0], p[1].strip()


def corpus_map():
    """语料对齐：字 -> 实际出现过的小鹤码集合。"""
    char_codes = collections.defaultdict(set)
    total, aligned, skipped = 0, 0, 0
    for name in DICTS:
        path = os.path.join(REPO_ROOT, name)
        if not os.path.exists(path):
            print(f"[跳过] {name} 不存在")
            continue
        for word, code in iter_entries(path):
            total += 1
            if not is_valid_flypy_code(code):
                skipped += 1
                continue
            chars = [c for c in word if c not in " ·-"]  # 与 Go checkLine 的对齐规则一致（剥 · 与 ASCII 连字符）
            syls = code.split()
            if len(chars) != len(syls):
                skipped += 1
                continue
            aligned += 1
            for ch, syl in zip(chars, syls):
                char_codes[ch].add(syl)
    print(f"词条 {total} | 对齐 {aligned} | 跳过(音节数不符/码非法) {skipped}")
    return char_codes


def curated_map(path_8105):
    """上游基准：8105 字表 + 汉字拼音映射.txt + 读音裁决.txt 的读音转小鹤。"""
    char_codes = collections.defaultdict(set)
    n8105 = nsupp = nadj = nbad = 0
    in_hdr = False
    with open(path_8105, encoding="utf-8") as f:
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
            if len(p) < 2 or not p[0] or p[0].startswith("#"):
                continue
            code = convert_to_flypy(p[1])
            if not is_valid_flypy_code(code):
                nbad += 1
                continue
            char_codes[p[0]].add(code)
            n8105 += 1
    in_filter = False
    with open(SUPPLEMENT, encoding="utf-8") as f:
        for line in f:
            s = line.strip()
            if s.startswith("# -_-"):
                in_filter = True
                continue
            if not s or s.startswith("#"):
                continue
            if in_filter:
                continue
            parts = s.split()
            code = convert_to_flypy(" ".join(parts[1:]))
            if not is_valid_flypy_code(code):
                nbad += 1
                continue
            char_codes[parts[0]].update(code.split())
            nsupp += 1
    # [裁决] 读音裁决.txt 为直接的小鹤码（错音检测人工裁决沉淀）
    adj_path = os.path.join(os.path.dirname(SUPPLEMENT), "读音裁决.txt")
    if os.path.exists(adj_path):
        with open(adj_path, encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = s.split()
                if len(parts) >= 2:
                    char_codes[parts[0]].update(parts[1:])
                    nadj += 1
    print(f"8105 读音行 {n8105} | 补充表行 {nsupp} | 裁决行 {nadj} | 转换失败 {nbad}")
    return char_codes


def main():
    parser = argparse.ArgumentParser(description="生成 字->小鹤码 映射供 Go 检查工具使用")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写盘")
    parser.add_argument("--8105", dest="use8105", metavar="PATH",
                        help="8105 字表路径：以上游基准读音为主（临时依赖模式），未覆盖字回落语料码")
    args = parser.parse_args()

    if args.use8105:
        curated = curated_map(args.use8105)
        corpus = corpus_map()
        fallback = {ch: codes for ch, codes in corpus.items() if ch not in curated}
        char_codes = collections.defaultdict(set)
        for ch, codes in curated.items():
            char_codes[ch] |= codes
        for ch, codes in fallback.items():
            char_codes[ch] |= codes
        print(f"基准字 {len(curated)} | 回落字(基准未覆盖) {len(fallback)}")
    else:
        char_codes = corpus_map()

    print(f"字数 {len(char_codes)} | 多码字 {sum(1 for v in char_codes.values() if len(v) > 1)}")

    if args.dry_run:
        print("[演练] 未写盘")
        return

    lines = ["# 字 -> 小鹤码 映射（生成产物，勿手改）",
             "# 来源: tools/python/gen_flypy_hanzi_map.py 扫描全部 flypy 词库按位对齐",
             "# 用途: tools/go 注音校验（词库中每个字的编码音节必须在此字的码集合内）",
             ""]
    for ch in sorted(char_codes):
        lines.append(ch + " " + " ".join(sorted(char_codes[ch])))
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"[落盘] {OUT} ({len(char_codes)} 字)")


if __name__ == "__main__":
    main()
