.DEFAULT_GOAL := check

REPO_ROOT := $(abspath $(dir $(abspath $(lastword $(MAKEFILE_LIST))))/../..)

.PHONY: default check sort build clean

# 默认：只读检查全部词库
default: check

check:
	go run . check --rime_path "$(REPO_ROOT)"

# 排序 + 去重（会改写 flypy_base / flypy_ext1-5 并更新 version 行，需人工确认）
sort:
	go run . sort --rime_path "$(REPO_ROOT)"

build:
	go version || (echo "请先安装 Go"; exit 1)
	go build -o flypy-dict-check .

clean:
	rm -f flypy-dict-check
