# SightSage Android 端

Android 客户端与游客端 FastAPI 后端。客户端使用 Kotlin + Jetpack Compose，后端使用 FastAPI + SQLite，智能问答基于 `backend/app/agent_runtime`。

## 目录结构

```text
Android/
├── app/                      # Android App 模块
│   ├── src/main/java/        # Kotlin 源码
│   ├── src/main/res/         # 资源与网络安全配置
│   ├── src/main/assets/      # App 内置资源
│   ├── libs/                 # 讯飞数字人 SDK
│   └── build.gradle.kts
├── backend/                  # FastAPI 游客端后端
│   ├── app/                  # 业务代码与 agent_runtime
│   ├── data/                 # 知识库、画像数据与运行数据
│   ├── requirements.txt
│   └── run_server.py
├── models/                   # BGE 中文向量模型
├── eval/                     # Agent 回归评测
├── test/                     # 测试脚本与样例数据
├── tools/                    # 数据导入与采集工具
├── gradle/                   # Gradle Wrapper
├── local.properties.example  # 本地配置模板
└── README.md
```

## 环境与配置

- JDK 17、Android Studio、Android SDK 36（minSdk 24）
- Python 3.10+

```powershell
copy local.properties.example local.properties
```

编辑 `local.properties`：

| 配置项 | 说明 |
| --- | --- |
| `sdk.dir` | Android SDK 路径 |
| `cmake.dir` | CMake 路径，未使用原生模块时可删除 |
| `API_BASE_URL` | 游客端后端地址，模拟器默认 `http://10.0.2.2:8000`，真机填写电脑局域网 IP |
| `AMAP_ANDROID_KEY` / `AMAP_WEB_KEY` | 高德地图 Key |
| `XFYUN_AVATAR_*` | 讯飞虚拟人配置 |
| `AGENT_LLM_*` | 大模型接口配置 |

## 启动后端

```powershell
cd Android
python -m venv .venv
.venv\Scripts\activate
pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
```

后端启动后自动创建 `backend/data/app.db` 并初始化演示账号和游记；运行数据（数据库、上传文件、会话、反馈）均由程序自动生成，不需要提交。

## 构建与运行 App

用 Android Studio 打开 `Android/` 目录，等待 Gradle Sync 完成后运行 `app`。命令行构建：

```powershell
.\gradlew.bat :app:assembleDebug
```

产物位于 `app/build/outputs/apk/debug/`。

## 数据说明

| 路径 | 说明 |
| --- | --- |
| `backend/data/agent/scenic_index.json` | 景区知识索引，Web 管理端会同步到数据库 |
| `backend/data/agent/tourist_behavior_profiles.json` | 游客行为画像数据 |
| `backend/data/agent/guilin_districts.json` | 桂林行政区划数据 |
| `models/bge-small-zh-v1.5` | 本地中文向量模型 |

## 测试与评测

```powershell
python test\run_agent_tests.py
python eval\run_agent_eval.py
```

评测用例与报告目录：`eval/agent_eval_cases.json`、`eval/results/`。
