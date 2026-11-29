package rime

import (
	"bufio"
	"flag"
	"fmt"
	mapset "github.com/deckarep/golang-set/v2"
	"log"
	"os"
	"path"
	"path/filepath"
	"strconv"
	"strings"
	"time"
)

// 一个词的组成部分
type lemma struct {
	text   string // 汉字
	code   string // 编码
	weight int    // 权重
}

// [flypy] flyhe-fast 适配层：词库不再固定为 rime-ice 的 cn_dicts 四件套，
// 而是 base + ext1-5 + zhwiki/sghot/stock，全部位于仓库根目录。
// 同时保留 rime-ice 双模式：存在 cn_dicts/8105.dict.yaml 时按上游路径工作。
var (
	mark = "# +_+" // 词库中的标记符号，表示从这行开始进行检查或排序（rime-ice 惯例）

	RimeDir      string
	EmojiMapPath string
	EmojiPath    string
	HanziPath    string // 字表；flypy 模式下为空
	BasePath     string
	Exts         []string // [flypy] flypy_ext1-5
	Extras       []string // [flypy] flypy_zhwiki / flypy_sghot / flypy_stock（仅排序，不做跨库去重）
	TencentPath  string
	HanziSet     mapset.Set[string]
	BaseSet      mapset.Set[string]
	ExtSet       mapset.Set[string] // [flypy] ext1-5 的并集
	TencentSet   mapset.Set[string]
	需要注音TXT     string
	错别字TXT       string
	汉字拼音映射TXT    string
	汉字小鹤映射TXT    string // [flypy] flypy 模式的 字->小鹤码 映射，由 tools/python/gen_flypy_hanzi_map.py 生成
	AutoConfirm  bool
	QuanpinMode  bool   // [flypy] true = rime-ice 全拼模式（存在 8105 字表）
	Subcommand   string // [flypy] check/sort/s/t/tp；允许出现在 flag 之前
	Excludes     []string // [flypy] --exclude 指定的词库基名，检查/排序时跳过
)

func init() {
	// [flypy] 摘出子命令再解析 flag，使 `flypy-dict-check check --rime_path ...` 与
	// `--rime_path ... check` 两种顺序都能工作（flag 包遇到首个非 flag 参数会停止）
	var excludeArg string
	for i := 1; i < len(os.Args); i++ {
		switch os.Args[i] {
		case "check", "sort", "s", "t", "tp":
			Subcommand = os.Args[i]
			os.Args = append(os.Args[:i], os.Args[i+1:]...)
			i-- // 补偿删除造成的索引左移
		}
	}

	// 定义命令行参数
	flag.StringVar(&RimeDir, "rime_path", "", "Specify the Rime configuration directory")
	flag.StringVar(&excludeArg, "exclude", "", "[flypy] Comma-separated dict basenames to skip, e.g. flypy_stock.dict.yaml")
	flag.BoolVar(&AutoConfirm, "auto_confirm", false, "Automatically confirm the prompt")
	flag.Parse()

	for _, e := range strings.Split(excludeArg, ",") {
		if e = strings.TrimSpace(e); e != "" {
			Excludes = append(Excludes, e)
		}
	}

	RimeDir = getRimeDir(RimeDir) // Rime 配置目录

	// [flypy] 数据文件位置：flypy 模式在 tools/go/rime/，rime-ice 模式在 others/script/rime/
	dataDir := filepath.Join(RimeDir, "tools/go/rime")
	需要注音TXT = filepath.Join(dataDir, "需要注音.txt")
	错别字TXT = filepath.Join(dataDir, "错别字.txt")
	汉字拼音映射TXT = filepath.Join(dataDir, "汉字拼音映射.txt")
	汉字小鹤映射TXT = filepath.Join(dataDir, "汉字小鹤映射.txt")

	// [flypy] 双模式探测：优先 rime-ice 布局（cn_dicts/8105），否则 flyhe-fast 布局（根目录 flypy_*.dict.yaml）
	if _, err := os.Stat(filepath.Join(RimeDir, "cn_dicts/8105.dict.yaml")); err == nil {
		QuanpinMode = true
		dataDir = filepath.Join(RimeDir, "others/script/rime")
		需要注音TXT = filepath.Join(dataDir, "需要注音.txt")
		错别字TXT = filepath.Join(dataDir, "错别字.txt")
		汉字拼音映射TXT = filepath.Join(dataDir, "汉字拼音映射.txt")
		EmojiMapPath = filepath.Join(RimeDir, "others/emoji-map.txt")
		EmojiPath = filepath.Join(RimeDir, "opencc/emoji.txt")
		HanziPath = filepath.Join(RimeDir, "cn_dicts/8105.dict.yaml")
		BasePath = filepath.Join(RimeDir, "cn_dicts/base.dict.yaml")
		Exts = []string{filepath.Join(RimeDir, "cn_dicts/ext.dict.yaml")}
		TencentPath = filepath.Join(RimeDir, "cn_dicts/tencent.dict.yaml")
	} else {
		BasePath = filepath.Join(RimeDir, "flypy_base.dict.yaml")
		for i := 1; i <= 5; i++ {
			Exts = append(Exts, filepath.Join(RimeDir, fmt.Sprintf("flypy_ext%d.dict.yaml", i)))
		}
		Extras = []string{
			filepath.Join(RimeDir, "flypy_zhwiki.dict.yaml"),
			filepath.Join(RimeDir, "flypy_sghot.dict.yaml"),
			filepath.Join(RimeDir, "flypy_stock.dict.yaml"),
		}
	}

	HanziSet = readToSet(HanziPath)
	BaseSet = readToSet(BasePath)
	ExtSet = mapset.NewSet[string]() // [flypy] ext1-5 的并集
	for _, p := range Exts {
		for w := range readToSet(p).Iter() {
			ExtSet.Add(w)
		}
	}
	TencentSet = readToSet(TencentPath)

	initCheck()
	initSchemas()
	if QuanpinMode {
		initPinyin()
	}
}

// [flypy] 判断一行是否为"词条开始"标记：
// rime-ice 词库用 "# +_+"；flyhe-fast 词库是标准 yaml 头，以 "..." 行结束。
func isMarkLine(line string) bool {
	return strings.HasPrefix(line, mark) || line == "..."
}

// [flypy] 词库是否被 --exclude 排除（按文件基名匹配）
func IsExcluded(dictPath string) bool {
	base := path.Base(dictPath)
	for _, e := range Excludes {
		if e == base {
			return true
		}
	}
	return false
}

func getRimeDir(rimePath string) string {
	if rimePath != "" {
		absPath, err := filepath.Abs(rimePath)
		if err != nil {
			log.Fatalf("Failed to get absolute path: %v", err)
		}
		// 使用传入的路径
		return absPath
	}

	return getRimeDirForPlatform()
}

// 将所有词库读入 set，供检查或排序使用
// [flypy] 允许词库缺失（如 flypy 模式没有字表/tencent），缺失时返回空集
func readToSet(dictPath string) mapset.Set[string] {
	set := mapset.NewSet[string]()
	if dictPath == "" {
		return set
	}

	file, err := os.Open(dictPath)
	if err != nil {
		if !QuanpinMode {
			return set // [flypy] 缺失的词库按空集处理
		}
		log.Fatalln(err)
	}
	defer file.Close()

	sc := bufio.NewScanner(file)
	isMark := false
	for sc.Scan() {
		line := sc.Text()
		if !isMark {
			if isMarkLine(line) {
				isMark = true
			}
			continue
		}
		parts := strings.Split(line, "\t")
		set.Add(parts[0])
	}

	return set
}

// 打印耗时时间
func printlnTimeCost(content string, start time.Time) {
	// fmt.Printf("%s：\t%.2fs\n", content, time.Since(start).Seconds())
	printfTimeCost(content, start)
	fmt.Println()
}

// 打印耗时时间
func printfTimeCost(content string, start time.Time) {
	fmt.Printf("%s：\t%.2fs", content, time.Since(start).Seconds())
}

// slice 是否包含 item
func contains(arr []string, item string) bool {
	for _, x := range arr {
		if item == x {
			return true
		}
	}
	return false
}

// AddWeight  为 ext、tencent 没权重的词条加上权重，有权重的改为 weight
func AddWeight(dictPath string, weight int) {
	// 控制台输出
	printlnTimeCost("加权重\t"+path.Base(dictPath), time.Now())

	// 读取到 lines 数组
	file, err := os.ReadFile(dictPath)
	if err != nil {
		log.Fatal(err)
	}
	lines := strings.Split(string(file), "\n")

	isMark := false
	for i, line := range lines {
		if !isMark {
			if isMarkLine(line) {
				isMark = true
			}
			continue
		}
		// 过滤空行
		if line == "" {
			continue
		}
		// 修改权重为传入的 weight，没有就加上
		parts := strings.Split(line, "\t")
		_, err := strconv.Atoi(parts[len(parts)-1])
		if err != nil {
			lines[i] = line + "\t" + strconv.Itoa(weight)
		} else {
			lines[i] = strings.Join(parts[:len(parts)-1], "\t") + "\t" + strconv.Itoa(weight)
		}
	}

	// 写入
	resultString := strings.Join(lines, "\n")
	err = os.WriteFile(dictPath, []byte(resultString), 0644)
	if err != nil {
		log.Fatal(err)
	}
}
