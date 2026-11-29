#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""错字修正落盘。三层策略：
1. 整词错形：exact-auto（ev≥10 直接采纳；ev<10 除 overrides 外采纳）+ ambig 终审表
   + nocand 人工映射。修正=改词文本（同码保码，变码按 overrides/full 指定）；
   修正后若与既有词条同词同码重复 -> 删除本行。
2. 包含式：skip-list 保护专名/两可词 -> 人工子串映射表 -> 强佐证唯一证据（≥2词或频次≥20）。
   跨度替换后按字级基准重算变音字码（多音字保原码）。
"""
import collections
import json
import re
import sys, os

REPO = "/Users/cyzhu/gitrepos/rime-dicts/flyhe-fast"
sys.path.insert(0, os.path.join(REPO, "tools", "python"))
from flypy_codec import convert_to_flypy, is_valid_flypy_code  # noqa: E402

DICTS = ["flypy_base.dict.yaml", *[f"flypy_ext{i}.dict.yaml" for i in range(1, 6)],
         "flypy_zhwiki.dict.yaml", "flypy_sghot.dict.yaml"]
STRIP = " ·-"

# ---------- 裁决数据 ----------
# auto 垃圾候选覆盖（词 -> (正确词, full码拼音 或 None=保码)）
AUTO_OVERRIDES = {
    "一摸一样": ("一模一样", ["yi", "mu", "yi", "yang"]),
    "一语成箴": ("一语成谶", ["yi", "yu", "cheng", "chen"]),
    "䦶䦷": ("挣揣", None),
    "乾儿子": ("干儿子", ["gan", "er", "zi"]),
    "乾脆": ("干脆", ["gan", "cui"]),
    "了望": ("瞭望", ["liao", "wang"]),
    "二人传": ("二人转", ["er", "ren", "zhuan"]),
    "五棓子": ("五倍子", ["wu", "bei", "zi"]),
    "三味真火": ("三昧真火", ["san", "mei", "zhen", "huo"]),
    "不得己": ("不得已", None),
    "保险杆": ("保险杠", ["bao", "xian", "gang"]),
    "冰激淋": ("冰淇淋", ["bing", "qi", "lin"]),
    "准格尔盆地": ("准噶尔盆地", ["zhun", "ga", "er", "pen", "di"]),
    "哨子面": ("臊子面", ["sao", "zi", "mian"]),
    "天平座": ("天秤座", ["tian", "cheng", "zuo"]),
    "天枰座": ("天秤座", ["tian", "cheng", "zuo"]),
    "娇柔做作": ("矫揉造作", ["jiao", "rou", "zao", "zuo"]),
    "弗罗里达": ("佛罗里达", None),
    "朴资茅斯": ("朴茨茅斯", ["pu", "ci", "mao", "si"]),
    "橡皮檫": ("橡皮擦", ["xiang", "pi", "ca"]),
    "毫州": ("亳州", ["bo", "zhou"]),
    "海参威": ("海参崴", ["hai", "shen", "wai"]),
}
AUTO_SKIP = {"泌之战", "大量地", "安纽夜蛾"}

# ambig 终审采纳表
AMBIG_ADOPT = {
    "䦆头": "镢头", "一只铅笔": "一支铅笔", "上簇": "上蔟", "上贡": "上供",
    "东胜神州": "东胜神洲", "之迷": "之谜", "乌呼": "呜呼", "云版": "云板",
    "伏侍": "服侍", "伏帖": "服帖", "伏罪": "服罪", "作伴": "做伴",
    "作动员": "做动员", "作标记": "做标记", "作派": "做派", "作辅导": "做辅导",
    "侮谩": "侮慢", "保利龙": "保丽龙", "保力龙": "保丽龙", "倢伃": "婕妤",
    "做证": "作证", "傅会": "附会", "僇力": "勠力", "凋弊": "凋敝",
    "刨妇产": "剖腹产", "刨腹产": "剖腹产", "刬除": "铲除", "刻丝": "缂丝",
    "劈啪": "噼啪", "勾拳": "钩拳", "化淤": "化瘀", "华陀": "华佗",
    "卑词": "卑辞", "博君一肖": "博君一笑", "印钮": "印纽", "厨柜": "橱柜",
    "句践": "勾践", "叫劲": "较劲", "合叶": "合页", "告戒": "告诫",
    "呼蚩": "呼哧", "唐吉可德": "堂吉诃德", "唱工": "唱功", "唿扇": "呼扇",
    "喀吧": "咔吧", "嗑睡": "瞌睡",
}
# ambig/nocand 里明确不修（专名/两可/语料自洽）
SKIP_EXACT = {
    "作主", "做脸", "仁丹", "克尽", "印鱼", "厉致诚", "励志篇", "喜子", "咋唬",
    "乌漆墨黑", "厌胜之术", "厌胜术", "嘿然", "南礤镇", "及裸靴", "体恤衫",
    "哈利波特", "玛卡龙",
}
# nocand 人工映射
NOCAND_MAP = {
    "上串下跳": "上蹿下跳", "不卑不吭": "不卑不亢", "不还意思": "不好意思",
    "主弦律": "主旋律", "义正言辞": "义正词严", "乐此不彼": "乐此不疲",
    "京津翼": "京津冀", "侩子手": "刽子手", "内达华州": "内华达州",
    "出生名门": "出身名门", "刨宫产": "剖宫产", "前开叉": "前开衩",
    "加利福利亚": "加利福尼亚", "味增汤": "味噌汤", "因特尔": "英特尔",
    "国名老公": "国民老公", "天真无暇": "天真无瑕", "四两拔千斤": "四两拨千斤",
    "先吾著鞭": "先我著鞭", "大路椎轮": "大辂椎轮", "喷张": "贲张",
    "哈尔滕斯泰因": "哈尔滕施泰因", "乾女儿": "干女儿",
}

# 包含式 skip-list（子串级）
SUB_SKIP = {
    "玛丽亚", "玛莉亚", "马丽亚", "马里亚", "朱利亚", "菲利浦", "西格玛", "格登",
    "迷之", "哈利波特", "龙蟠", "鸿运", "鸿福", "呦", "得象", "雷峰", "建康",
    "作报告", "作会议", "作总结", "作交流", "作指导", "作出", "作主", "份子",
    "风传", "叙文", "色青", "联结", "弗兰西斯", "诺贝尔", "朱丽叶",
}
# 人工子串映射（优先级最高）
SUB_MAP = {
    "披萨": "比萨", "机率": "几率", "希奇": "稀奇", "秘笈": "秘籍", "瑜珈": "瑜伽",
    "连结": "连接", "联接": "连接", "鱼网": "渔网", "罗卜": "萝卜", "桂鱼": "鳜鱼",
    "真珠": "珍珠", "灯心": "灯芯", "成份": "成分", "座垫": "坐垫", "钮扣": "纽扣",
    "综合症": "综合征", "订制": "定制", "订做": "定做", "定单": "订单", "身分": "身份",
    "菜子": "菜籽", "碳烤": "炭烤", "软颚": "软腭", "木犀": "木樨",
    "德克萨斯": "得克萨斯", "波西米亚": "波希米亚", "年青": "年轻", "鸿图": "宏图",
    "惟一": "唯一", "惟有": "唯有", "诺大": "偌大", "心型": "心形", "水气": "水汽",
    "桑那": "桑拿", "高梁": "高粱", "蓝子": "篮子", "咖哩": "咖喱", "罗纹": "螺纹",
    "石南": "石楠", "粘度": "黏度", "粘合": "黏合", "粘土": "黏土", "粘液": "黏液",
    "粘性": "黏性", "粘胶": "黏胶", "粘结": "黏结", "起动": "启动", "义大利": "意大利",
}


def norm(word):
    return [c for c in word if c not in STRIP]


def load_dicts():
    data = {}
    for name in DICTS:
        data[name] = open(f"{REPO}/{name}", encoding="utf-8").read().split("\n")
    word_rows = collections.defaultdict(list)
    for name in DICTS:
        in_hdr = False
        for idx, line in enumerate(data[name]):
            if line == "---":
                in_hdr = True
                continue
            if in_hdr:
                if line == "...":
                    in_hdr = False
                continue
            p = line.split("\t")
            if len(p) >= 3 and p[0] and not p[0].startswith("#"):
                word_rows[p[0]].append((name, idx, p[1], p[2]))
    return data, word_rows


def existing_words(word_rows):
    ew = collections.defaultdict(set)
    for w, rows in word_rows.items():
        for (_, _, c, _) in rows:
            ew[w].add(c)
    return ew


def code_for(pinyin_list):
    codes = [convert_to_flypy(py) for py in pinyin_list]
    if not all(is_valid_flypy_code(c) for c in codes):
        return None
    return " ".join(codes)


def rename_word(data, word_rows, ew, old, new, new_code=None):
    """整词改名：同码重复则删除旧行；否则改词（可指定新码）。"""
    rows = word_rows.get(old, [])
    n_del = n_ren = 0
    for (name, idx, c, fr) in rows:
        target_code = new_code if new_code else c
        if target_code in ew.get(new, set()):
            p = data[name][idx].split("\t")
            p[0] = "#" + p[0]  # 注释掉重复行（保留痕迹）
            data[name][idx] = "\t".join(p)
            n_del += 1
        else:
            p = data[name][idx].split("\t")
            p[0] = new
            if new_code:
                p[1] = new_code
            data[name][idx] = "\t".join(p)
            ew[new].add(target_code)
            n_ren += 1
    return n_ren, n_del


def main():
    data, word_rows = load_dicts()
    ew = existing_words(word_rows)

    # 字级基准（变音跨度重算用）
    charmap = {}
    for line in open(f"{REPO}/tools/go/rime/汉字小鹤映射.txt", encoding="utf-8"):
        if line.startswith("#"):
            continue
        p = line.split()
        if len(p) >= 2:
            charmap[p[0]] = p[1:]

    n_ren = n_del = 0
    skipped = []
    for line in open(f"{REPO}/.tmp/typo_fixes.tsv", encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) < 3 or p[0] not in ("exact-auto", "exact-ambig", "exact-nocand"):
            continue
        kind, w, cand = p[0], p[1], p[2]
        if kind == "exact-auto":
            if w in AUTO_SKIP:
                skipped.append(w)
                continue
            if w in AUTO_OVERRIDES:
                neww, full = AUTO_OVERRIDES[w]
                nc = None
                if full and "skip" not in full:
                    nc = code_for(full) or None
                r, d = rename_word(data, word_rows, ew, w, neww, nc)
            else:
                r, d = rename_word(data, word_rows, ew, w, cand)
        elif kind == "exact-ambig":
            if w in AMBIG_ADOPT:
                neww = AMBIG_ADOPT[w]
                nc = None
                if w in ("句践",):  # 勾践变音
                    nc = code_for(["gou", "jian"])
                r, d = rename_word(data, word_rows, ew, w, neww, nc)
            else:
                skipped.append(w)
                continue
        else:  # nocand
            if w in NOCAND_MAP:
                neww = NOCAND_MAP[w]
                nc = None
                if w in ("喷张", "哈尔滕斯泰因", "乾女儿"):
                    py = {"喷张": ["ben", "zhang"], "哈尔滕斯泰因": ["ha", "er", "teng", "shi", "tai", "yin"],
                          "乾女儿": ["gan", "er", "zi"]}[w]
                    nc = code_for(py)
                r, d = rename_word(data, word_rows, ew, w, neww, nc)
            else:
                skipped.append(w)
                continue
        n_ren += r
        n_del += d

    print(f"整词: 改名 {n_ren} | 注释去重 {n_del} | 跳过 {len(set(skipped))}")

    # ---------- 包含式 ----------
    evidence = json.load(open(f"{REPO}/.tmp/sub_evidence.json", encoding="utf-8"))
    # 强佐证唯一证据
    strong = {}
    for sub, spans in evidence.items():
        if len(spans) == 1:
            span, n = next(iter(spans.items()))
            if len(span) == len(sub):
                strong[sub] = span
        else:
            ranked = sorted(spans.items(), key=lambda x: -x[1])
            if ranked and ranked[0][1] >= 20 and ranked[0][1] >= 3 * max(ranked[1][1], 1):
                strong[sub] = ranked[0][0]

    sub_map = {}
    for s, c in SUB_MAP.items():
        sub_map[s] = c
    for s, c in strong.items():
        if s not in SUB_SKIP and s not in sub_map:
            sub_map[s] = c

    # 逐词做跨度替换
    contain_words = set()
    for line in open(f"{REPO}/.tmp/typo_fixes.tsv", encoding="utf-8"):
        p = line.rstrip("\n").split("\t")
        if len(p) >= 4 and p[0].startswith("contain"):
            sub = p[3].split("子串=")[1].split(" ")[0] if "子串=" in p[3] else ""
            if sub and sub in sub_map and sub not in SUB_SKIP:
                contain_words.add(p[1])

    n_span = n_span_del = 0
    span_skipped = set()
    for w in contain_words:
        applied = False
        for (name, idx, c, fr) in word_rows.get(w, []):
            p = data[name][idx].split("\t")
            text = p[0]
            if text.startswith("#"):
                continue
            newtext, changed = text, False
            for sub, corr in sub_map.items():
                if sub in newtext and len(sub) == len(corr):
                    newtext = newtext.replace(sub, corr)
                    changed = True
            if not changed or newtext == text:
                continue
            syls = c.split()
            chars = norm(text)
            newchars = norm(newtext)
            if len(newchars) != len(chars):
                continue  # 长度变了的跨度（·-插入）跳过
            # 变音字重算
            for i, (oc, nc_) in enumerate(zip(chars, newchars)):
                if oc != nc_ and nc_ in charmap and len(charmap[nc_]) == 1 and i < len(syls):
                    syls[i] = charmap[nc_][0]
            newc = " ".join(syls)
            if newtext in ew and c in ew[newtext]:
                p[0] = "#" + p[0]
                n_span_del += 1
            else:
                p[0] = newtext
                p[1] = newc
                ew[newtext].add(newc)
                n_span += 1
            data[name][idx] = "\t".join(p)
            applied = True
        if not applied:
            span_skipped.add(w)

    print(f"包含式: 跨度修正 {n_span} | 注释去重 {n_span_del} | 未应用词 {len(span_skipped)}")

    for name in DICTS:
        with open(f"{REPO}/{name}", "w", encoding="utf-8") as f:
            f.write("\n".join(data[name]))
    print("落盘完成")


if __name__ == "__main__":
    main()
