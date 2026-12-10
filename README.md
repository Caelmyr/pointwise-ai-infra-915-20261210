# 教学织带提经工作台

## 本机纯 Python 测试与 CLI 探测

从项目根目录运行。需 Python 3.11 及标准库。演示建立三拍书签带，扫描示范纹样、手工打卡、签发并收回正确的开口迹。

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
python3 -m unittest discover -s tests -p 'test_*.py' -v
work=$(mktemp -d)
python3 -m pickcard --ledger "$work/loom.log" demo
python3 -m pickcard --ledger "$work/loom.log" work job-card fixtures/job.json
python3 -m pickcard --ledger "$work/loom.log" work density fixtures/density.json
python3 -m pickcard bench --size 101 --trials 4
python3 -m pickcard fuzz --rounds 128 --seed 44
```

## 扫描小格到开口板提经卡的自动交机示例

纯标准库、可从本机重跑的完整叙事（A/B 两轮各 8 个有效小格/位置、双向预算、
两种工艺策略、A 轮真实签卡、正确回传结案、守恒破坏被拒收、换新回件号结案、
证据护栏与四种接入方式一致性矩阵）：

```sh
python3 examples/auto_handover.py            # 每次运行新建临时账本，结束打印 AUTO_HANDOVER_EXAMPLE_OK
# 或固定账本路径，便于事后用 CLI/HTTP 核对：
python3 examples/auto_handover.py --ledger /tmp/pickcard-demo/loom.log --fresh
# 等价 shell 包装器（可在任意目录执行）：
examples/run_auto_handover.sh --ledger /tmp/pickcard-demo/loom.log --fresh
```

脚本的每个工作台动作都以独立 `python3 -m pickcard work <操作> -` 子进程执行，
即每步都经过账本持久化与重启重读；完整请求/响应保存在账本同目录的
`auto-handover-transcript.json`。关键新入口：

```sh
# 只读规划：候选卡、精确误差、切换数与选定卡（strategy=pattern|motion）
echo '{"draft":"sample-band","run":"A","strategy":"pattern","frame":"sample-board"}' \
  | python3 -m pickcard --ledger "$work/loom.log" work auto-plan -
# 自动签卡：内部沿既有 punch-file 路径落标准卡，并写 autocards 工艺凭证
echo '{"card":"sample-a-pattern","draft":"sample-band","run":"A","frame":"sample-board",
       "maker":"weave-teacher","strategy":"pattern"}' \
  | python3 -m pickcard --ledger "$work/loom.log" work auto-card -
# 逐拍实发/实收对照
echo '{"job":"job-a-correct"}' | python3 -m pickcard --ledger "$work/loom.log" work job-beats -
```

自动交机的规划规则、`beat_mismatch` 拒收与待验流程见 [字段契约](docs/SPEC.md)
与 [工作流记录](docs/DESIGN.md)；对应回归在 `tests/test_autocard.py` 与
`tests/test_swatches.py`。

## 开口板接口

`work <操作> <请求文件>` 执行工作台动作，文件名为 `-` 时从标准输入读 JSON。开口板可通过 HTTP 取提经卡，以下命令在两个终端运行。使用与演示相同的账本路径。

```sh
python3 -m pickcard --ledger "$work/loom.log" serve --port 19350
curl -fsS http://127.0.0.1:19350/healthz
curl -fsS http://127.0.0.1:19350/routes
curl -fsS -H 'Content-Type: application/json' --data-binary @fixtures/job.json \
  http://127.0.0.1:19350/api/job-card
```

[字段契约](docs/SPEC.md)列出样件、经片和提经卡的字段。[工作流记录](docs/DESIGN.md)说明如何读取卡、回件及账本。

## 可选 Docker Compose

使用本机已有的 `python:3.11-slim` 镜像，容器端口映射到本机 19350，具名卷保存账本。

```sh
docker compose up --build -d
curl -fsS http://127.0.0.1:19350/healthz
docker compose down
```
