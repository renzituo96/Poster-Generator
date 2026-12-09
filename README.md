# 校园活动海报自动生成系统（海报工坊）

面向校园活动海报场景构建的前后端分离 AIGC Web 服务系统。后端基于 **FastAPI + asyncio.Queue + SD1.5 (DPM++ 2M Karras) + SQLite + Redis/内存降级缓存 + Prometheus + pynvml**；前端基于 **Vite + React + TypeScript + HTML5 Canvas**，支持生成工作台、提示词模板市场、历史记录复现、暗黑模式与同屏实时监控。

## 目录结构

```text
F:\cui\
├── backend/                  # FastAPI 后端服务
│   ├── config.py             # 路径、模型、LoRA 与队列配置
│   ├── schemas.py            # Pydantic 请求/响应契约与 8 倍数校验
│   ├── database.py           # SQLite 持久化与四状态机单向流转控制
│   ├── cache.py              # Redis 参数哈希缓存（自动降级内存 LRU）
│   ├── gpu_monitor.py        # pynvml 采集 GPU 温度/显存/利用率
│   ├── metrics.py            # Prometheus 指标埋点与 5 条告警规则评估
│   ├── ws_manager.py         # WebSocket 连接管理与进度推送
│   ├── sd_engine.py          # SD1.5 单例 + DPM++ 2M Karras + LoRA 加载
│   ├── queue_worker.py       # maxsize=8 有界队列与唯一 GPU Worker
│   ├── logging_config.py     # TimedRotatingFileHandler 按天切割 JSON 日志
│   └── main.py               # REST/WS/Metrics 路由入口
├── frontend/                 # React + TypeScript 前端
├── deploy/                   # Nginx / Gunicorn(-w 1) / Prometheus / Grafana / Docker Compose
├── scripts/                  # 资源生成、并发压测与实验报告自动回填脚本
├── outputs/                  # 模板封面、候选图、压测数据与系统截图
├── logs/                     # 按天轮转的结构化 JSON 日志
└── README.md
```

## 快速启动

### 1. 启动后端（单进程模式）

```powershell
cd F:\cui
F:\webui\project\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

生产环境使用 Linux Gunicorn 单 Worker（严禁多 Worker 重复占满显存）：

```bash
bash deploy/start_gunicorn.sh
```

### 2. 启动前端开发服务

```powershell
cd F:\cui\frontend
npm install
npm run dev
```

访问 `http://127.0.0.1:5173`，API 文档地址 `http://127.0.0.1:8000/docs`，Prometheus 指标地址 `http://127.0.0.1:8000/metrics`。

### 3. 运行并发压测

```powershell
F:\webui\project\.venv\Scripts\python.exe F:\cui\scripts\benchmark.py
```
