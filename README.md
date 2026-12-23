# KidSide · 陪你教

家长可以录下或导入一次亲子识字互动，查看孩子独立读出的字、词和句子，核对结果后更新首页的识字档案。

## 先体验示例

下载 ZIP 并解压，或克隆仓库。进入包含根目录 package.json 和 requirements.txt 的文件夹，执行以下命令。需要 Node.js 22.6 或以上版本及 npm。

```sh
npm ci
npm run dev
```

打开 [本机首页](http://localhost:5173/)，在「最近的识字记录」旁点击「查看示例报告」。示例无需麦克风、Python 服务或 API Key，也不会点亮个人档案里的字。

## 分析自己的录音

以下命令适用于 macOS 或 Linux。保持前端运行，在第二个终端进入同一项目根目录。使用 Python 3.11 或以上版本，并安装 FFmpeg，确保终端能找到 ffmpeg 和 ffprobe。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env.local
```

在根目录的 `.env.local` 设置 `DASHSCOPE_API_KEY`（百炼北京地域）和 `DEEPSEEK_API_KEY`。环境变量优先。不要提交密钥、家庭录音或本地模型。

### Pi 分析后端

正式版默认使用 Pi 和 DeepSeek Flash，思考级别 medium。已配置 Pi 和本地 Whisper 的原开发机可直接启动。新机器另需安装 Pi CLI（Node.js 22.19.0 或以上，本机验证版本 1.10.0）和本地 faster-whisper small 权重。以下命令在仓库根目录执行。

```sh
npm install -g @earendil-works/pi-coding-agent@1.10.0
.venv/bin/python -m pip install faster-whisper==1.2.1
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='.models/whisper-small')"
.venv/bin/python -m backend.web_server
```

也可用进程环境变量 `KIDSIDE_WHISPER_MODEL` 与 `KIDSIDE_WHISPER_PYTHON` 指定模型目录和解释器路径。原开发机可复用相邻的 `_asr_work`。页面可切换模型和深度思考，选择保存在当前浏览器。未指定模型的 API 请求可用环境变量 `KIDSIDE_PI_MODEL` 设置默认模型。临时回退命令为 `KIDSIDE_ANALYZER=legacy .venv/bin/python -m backend.web_server`，切换前先停止原服务。Pi 失败不会自动发起另一笔模型请求。访问 `/api/health` 可检查当前引擎。

前端将 `/api` 请求转发到本机 8787 端口。macOS 用户安装完依赖并配置密钥后，也可在两个服务都关闭时双击 `启动陪你教Web版.command` 一起启动。

1. 点击「开始记录亲子识字互动」开始录音，或点击「导入已有音频」。本仓库不含家庭录音。请使用自己录制或获准上传的音频。
2. 点击「开始分析」。Pi 按文件指纹查找本机原始录音存档，只复用时间和说话人转写。无存档时音频发送至百炼，千问 ASR 返回说话人编号，Omni 仅生成转写文字。Pi 使用本机 Whisper 处理整段和局部录音，工具返回、转写、时间、音高及匹配的教材可能发送给 DeepSeek。模型调用可能产生费用，请只使用获准处理的内容。取消后不生成报告，已发出的请求可能已计费。
3. 在「确认识字结果」核对后再加入识字档案。录音、结果和用量随记录保存在当前浏览器。任务结束时清理临时音频。运行日志保存在本机 `backend/split/outputs/pi-runs/`，含转写、教材、模型回复、分析结果和用量，不含原始音频或密钥。日志不会随浏览器记录删除，分享前请脱敏。历史报告不自动重算。Pi 的 [规则](backend/pi/skill/references/rules.md) 和 [教材](backend/pi/materials/README.md) 随本仓库提供。旧管线的教材与缓存保留供回退和旧档案复核使用。

## 统计规则

首页按 280 个常用字展示字山，同时保留字表以外的独立认读结果。有录音依据的独立认读按字去重，词语和句子中的字也计入。跟读、获得提示后读出以及无法判断的结果不计入。仅凭录音可能无法区分同音字，建议结合原文和录音复核。

## 代码与验证

| 位置 | 内容 |
| --- | --- |
| `frontend/src/pages/` | 首页、录音、结果确认、报告与历史记录 |
| `frontend/src/lib/` | 录音处理、档案统计与浏览器存储 |
| `frontend/src/data/` | 字表、来源说明与示例数据 |
| `backend/` | FastAPI 接口、百炼转写、教材匹配与报告生成 |
| `frontend/tests/` | 前端逻辑测试与 Python 接口测试 |

安装两端依赖后，在根目录运行以下命令。测试用模拟响应替代模型调用，无需真实密钥。

```sh
npm test
npm run build
```

构建产物位于 `frontend/dist/`。运行 `node frontend/build-desktop-preview.mjs` 可另行生成单文件预览 `artifacts/陪你教_Web预览.html`。单文件可查看示例，真实分析需要启动上述服务。
