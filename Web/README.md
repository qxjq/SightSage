# SightSage 管理端

面向景区运营人员的 Vue 3 管理后台，使用 Element Plus 与 ECharts，通过 `/api` 连接 FastAPI 服务。

## 页面模块

| 模块 | 功能 |
| --- | --- |
| 数据总览 | 账号、服务人次、满意度与趋势图 |
| 知识库管理 | 维护讲解词、文史资料、常见问题与景点知识 |
| 数字人形象 | 查看数字人形象与本地模型配置 |
| 游客感受度 | 采集公开评论并分析关注点与情感趋势 |
| 数据大屏 | 投屏展示服务人次、热门问答与满意度 |
| 系统设置 | 主题、密码策略、模型与采集参数 |

## 环境要求

- Node.js 18+、npm 9+
- Python 3.10+（管理端后端）

## 安装与运行

后端：

```powershell
cd Web
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8001
```

前端：

```powershell
cd Web
npm install
npm run dev
```

访问 `http://localhost:5173`。生产构建：

```powershell
npm run build
```

## 代理配置

`vite.config.ts` 中 `/api` 默认代理到 `http://127.0.0.1:8001`（管理端后端），如调整端口请同步修改 `server.proxy['/api'].target`。

管理端后端复用 Android 端的 Agent 代码，需先安装 `../Android/backend/requirements.txt` 中的依赖。

## 数据共享

管理端与 Android 端共用同一套数据：

- SQLite 数据库：`../Android/backend/data/app.db`
- 知识库：`../Android/backend/data/agent/scenic_index.json`
- 数字人资源目录（如本地已放置模型）：`../Android/app/src/main/assets/duix_models/`

数据库与运行数据由后端自动创建，不纳入版本库。
