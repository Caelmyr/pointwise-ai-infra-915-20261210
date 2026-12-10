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
