# SightSage 智慧景区导览

SightSage 是面向旅游场景的智能导览项目，包含 Android 客户端、FastAPI 后端与 Vue 3 管理端，支持账号体系、游记社区、路线规划、智能问答和数字人导游。

## 目录结构

```text
SightSage/
├── Android/                  # Android 客户端与 FastAPI 后端
│   ├── app/                  # Android App 源码（Kotlin + Jetpack Compose）
│   ├── backend/              # FastAPI 游客端后端
│   ├── models/               # 本地 BGE 中文向量模型
│   ├── eval/                 # Agent 回归评测
│   ├── test/                 # 测试脚本与样例数据
│   ├── tools/                # 数据导入工具
│   └── README.md             # Android 端说明
├── Web/                      # Vue 3 景区管理端
│   └── README.md             # Web 端说明
├── .gitignore
└── README.md
```

## 环境要求

| 模块 | 要求 |
| --- | --- |
| Android | JDK 17、Android Studio、Android SDK（minSdk 24，targetSdk 36） |
| 后端 | Python 3.10+ |
| Web | Node.js 18+、npm 9+ |

## 快速开始

### 1. 配置本地参数

```powershell
cd Android
copy local.properties.example local.properties
```

按本机环境编辑 `local.properties`：填写 Android SDK 路径、后端地址以及高德地图、讯飞虚拟人、LLM 的密钥。该文件已被 `.gitignore` 忽略，请勿提交。

### 2. 启动游客端后端

```powershell
cd Android
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

健康检查：`http://127.0.0.1:8000/health`，接口文档：`http://127.0.0.1:8000/docs`。

### 3. 运行 Android App

用 Android Studio 打开 `Android/` 目录，等待 Gradle Sync 完成后运行 `app` 模块。命令行构建：

```powershell
cd Android
.\gradlew.bat :app:assembleDebug
```

真机调试时，把 `local.properties` 中的 `API_BASE_URL` 改为电脑局域网 IP（如 `http\://192.168.1.10\:8000`），重新构建并安装；模拟器使用默认的 `10.0.2.2` 即可。

### 4. 启动 Web 管理端

```powershell
cd Web
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8001
```

另开终端启动前端：

```powershell
cd Web
npm install
npm run dev
```

浏览器访问 `http://localhost:5173`。前端默认把 `/api` 代理到 `http://127.0.0.1:8001`（管理端后端）；如调整后端端口，请同步修改 `Web/vite.config.ts` 中的 `server.proxy['/api'].target`。

## 配置项说明

`local.properties` 的完整模板见 `Android/local.properties.example`：

| 配置项 | 用途 |
| --- | --- |
| `sdk.dir` / `cmake.dir` | Android SDK 与 CMake 本地路径 |
| `API_BASE_URL` | Android 访问游客端后端的地址 |
| `AMAP_ANDROID_KEY` / `AMAP_WEB_KEY` | 高德地图 Android Key 与 Web 服务 Key |
| `XFYUN_AVATAR_*` | 讯飞虚拟人应用、场景与形象配置 |
| `AGENT_LLM_*` | 智能问答使用的大模型接口配置 |

## 首次启动说明

- 后端首次启动会自动创建 SQLite 数据库与演示账号，演示手机号为 `19900000001` 至 `19900000005`，初始密码为 `12345678`。
- Web 管理端首次访问时会从 `Android/backend/data/agent/scenic_index.json` 同步景区知识库。
- 向量模型位于 `Android/models/bge-small-zh-v1.5`，首次检索时自动构建嵌入缓存，无需手动处理。

## 常见问题

**App 提示连接失败**：确认后端以 `--host 0.0.0.0` 启动；确认 `API_BASE_URL` 使用当前电脑的局域网 IP；确认 Windows 防火墙已放行对应端口。

**后端提示缺少模块**：在 `Android/` 或 `Web/` 下重新执行 `pip install -r backend\requirements.txt`。

**模型加载失败**：确认 `Android/models/bge-small-zh-v1.5` 目录完整（包含 `model.safetensors`、`tokenizer.json`、`config.json`）。

## 第三方资源

- 中文向量模型：[BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5)（MIT License）
- 地图服务：高德开放平台
- 数字人：科大讯飞虚拟人 SDK
