package main

import (
	"fmt"
	"log"
	"os"
	"path/filepath"
	"script/rime"
	"strings"
)

func main() {
	log.SetFlags(log.LstdFlags | log.Lshortfile)

	switch rime.Subcommand {
	case "check": // [flypy] 显式检查子命令（只读）
		checkFlow()
		return
	case "s", "sort": // [flypy] 显式排序子命令（会改写词库，默认流程不执行）
		sortFlow()
		return
	case "t":
		rime.Temp()
		return
	case "tp":
		if !rime.QuanpinMode {
			log.Fatalln("tp 依赖全拼模式的临时注音流程，flypy 词库不适用")
		}
		rime.Pinyin(filepath.Join(rime.RimeDir, "cn_dicts/temp.txt"))
		return
	}

	// 默认：只读检查
	checkFlow()
}

// checkFlow 只读检查流程
// [flypy] 相比上游默认流程的改动：
//   1. Emoji / 中英混输按文件存在性自动跳过（flyhe-fast 无 others/、opencc/）
//   2. 半自动注音、统一权重仅全拼模式执行（flypy 词库注入全拼会破坏编码）
//   3. 不再自动排序 —— 排序改用显式 sort 子命令（会改写词库 + 版本行）
func checkFlow() {
	// Emoji 检查和更新
	if fileExists(rime.EmojiMapPath) && fileExists(rime.EmojiPath) {
		rime.CheckAndGenerateEmoji()
		fmt.Println("--------------------------------------------------")
	}

	// 从 others/cn_en.txt 更新中英混输词库
	if fileExists(filepath.Join(rime.RimeDir, "others/cn_en.txt")) {
		rime.CnEn()
		fmt.Println("--------------------------------------------------")
	}

	if rime.QuanpinMode {
		// 为没注音的词汇半自动注音
		for _, p := range rime.Exts {
			rime.Pinyin(p)
		}
		fmt.Println("--------------------------------------------------")

		// 为 ext、tencent 没权重的词条加上权重，有权重的改为下面设置的权重
		for _, p := range rime.Exts {
			rime.AddWeight(p, 100)
		}
		rime.AddWeight(rime.TencentPath, 100)
		fmt.Println("--------------------------------------------------")
	}

	// 检查
	// _type: 1 只有汉字 2 汉字+注音 3 汉字+注音+权重 4 汉字+权重
	// [flypy] --exclude 指定的词库跳过
	if rime.HanziPath != "" && !rime.IsExcluded(rime.HanziPath) {
		rime.Check(rime.HanziPath, 3)
	}
	if !rime.IsExcluded(rime.BasePath) {
		rime.Check(rime.BasePath, 3)
	}
	for _, p := range rime.Exts {
		if !rime.IsExcluded(p) {
			rime.Check(p, 3)
		}
	}
	for _, p := range rime.Extras {
		if !rime.IsExcluded(p) {
			rime.Check(p, 3)
		}
	}
	if rime.TencentPath != "" && !rime.IsExcluded(rime.TencentPath) {
		rime.Check(rime.TencentPath, 4)
	}
	fmt.Println("--------------------------------------------------")

	// 检查同义多音字
	if !rime.IsExcluded(rime.BasePath) {
		rime.CheckPolyphone(rime.BasePath)
	}
	for _, p := range rime.Exts {
		if !rime.IsExcluded(p) {
			rime.CheckPolyphone(p)
		}
	}
}

// sortFlow 排序 + 去重（改写词库文件，版本行更新为当天）
// [flypy] flypy 词库需显式触发；排序键为 编码升序 -> 权重降序 -> 词序
// zhwiki/sghot/stock 由各自生成管线维护顺序，不在本流程内
func sortFlow() {
	areYouOK()

	if rime.HanziPath != "" && !rime.IsExcluded(rime.HanziPath) {
		rime.Sort(rime.HanziPath, 3)
	}
	if !rime.IsExcluded(rime.BasePath) {
		rime.Sort(rime.BasePath, 3)
	}
	for _, p := range rime.Exts {
		if !rime.IsExcluded(p) {
			rime.Sort(p, 3)
		}
	}
	if rime.TencentPath != "" && !rime.IsExcluded(rime.TencentPath) {
		rime.Sort(rime.TencentPath, 4)
	}

	// rime-ice 专属词库
	if rime.QuanpinMode {
		rime.Sort(filepath.Join(rime.RimeDir, "cn_dicts/41448.dict.yaml"), 2)
		rime.Sort(filepath.Join(rime.RimeDir, "en_dicts/en.dict.yaml"), 2)
	}
}

func areYouOK() {
	if rime.AutoConfirm {
		fmt.Println("Auto confirm enabled. Skipping prompt.")
		return
	}

	fmt.Println("Are you OK:")
	var isOK string
	_, _ = fmt.Scanf("%s", &isOK)
	isOK = strings.ToLower(isOK)
	if isOK != "ok" && isOK != "y" && isOK != "yes" {
		os.Exit(123)
	}
}

func fileExists(p string) bool {
	if p == "" {
		return false
	}
	_, err := os.Stat(p)
	return err == nil
}
