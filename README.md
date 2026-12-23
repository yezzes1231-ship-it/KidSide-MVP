# KidSide · 陪你教

**亲子识字互动分析与识字档案（MVP）**

家长录下一次和孩子一起认字的过程，AI 自动分析出孩子**独立读出的字、词和句子**，家长核对确认后，沉淀为孩子专属的识字档案——首页一座随认字进度点亮的「字山」。

## 一、要解决的问题

学龄前儿童的家长普遍认同识字启蒙应该自己做，但实践中持续遇到三类问题（来自原始用户研究，见归档说明）：

1. **不会讲**：家长只会用「偏旁部首」这类成人术语拆字，孩子听不懂，难以建立字形与读音的关联；
2. **没材料**：生活中出现认过的字（招牌、包装、绘本），手边没有可以顺势复习的材料；
3. **没记录**：教过哪些字、孩子真正掌握了哪些字，全凭印象，无法支撑后续的复习安排。

其中「没记录」是当前 MVP 聚焦切入的问题：**识字过程缺乏客观证据，家长的判断没有数据支撑**。

## 二、目标用户与核心场景

- **目标用户**：正在或计划开展家庭识字启蒙的学龄前儿童家长（项目从本人家庭的真实实践起步）。
- **核心场景**：家长按识字教材（《45快读》系列）陪孩子认字、读词、读课文 → 全程录音 → 上传分析 → 核对结果 → 更新档案。

## 三、产品流程与设计原则

```
录音 / 导入音频
      │
      ▼
AI 分析（转写 · 说话人分离 · 教材匹配 · 逐字对齐）
      │
      ▼
家长核对「确认识字结果」 ──修订──▶ 重新分析
      │ 确认
      ▼
识字档案（字山 · 识字记录 · 报告）
```

两条贯穿始终的设计原则：

- **AI 收集证据，家长做决策**。分析结果只是「建议」，跟读的、家长提示后才读出的、无法判断的一律不计入档案；只有家长在确认页核对后，字才会点亮。AI 不替代家长的判断，而是把家长从「凭印象回忆」中解放出来。
- **隐私优先**。录音与确认后的档案只保存在用户自己的浏览器里；仓库不含任何家庭录音；分析日志仅保存在本机，不含原始音频和密钥。

## 四、本次迭代内容

在首个 MVP（前端体验 + 单一分析管线）基础上，本轮完成了正式版分析后端：

| 能力 | 说明 |
| --- | --- |
| Pi 分析引擎 | 引入 [Pi](backend/pi/skill/SKILL.md)（规则驱动的 Agent）作为正式分析引擎，替代初版管线；分析规则显式沉淀为可维护的 [rules.md](backend/pi/skill/references/rules.md)，而非散落在代码里 |
| 说话人与转写分离 | 千问 ASR 负责说话人编号，Omni 只生成转写文字；本地 faster-whisper 处理整段和局部复听，减少云端音频上传 |
| 原文教材库 | 内置《45快读》第 11–20 课教材（[backend/materials](backend/materials/lessons)、[backend/pi/materials](backend/pi/materials/README.md)），按课文原文对齐转写，识别「读到第几课哪一句」 |
| 逐字核对 | 确认页支持逐字查看证据、修订后重新分析，而不是只能整单接受或放弃 |
| 任务可控 | 支持取消进行中的分析、断点续接；模型与深度思考档位可在页面切换 |
| 统计口径明确 | 独立认读按字去重计入字山；跟读、提示后读出、无法判断的不计；同音字存疑时提示结合原文复核 |

旧管线保留为回退方案（`KIDSIDE_ANALYZER=legacy`），供旧档案复核使用。

## 五、技术方案

| 层 | 技术 | 职责 |
| --- | --- | --- |
| 前端 | React 19 + Vite + TypeScript | 录音、进度展示、结果核对、字山与档案（数据存浏览器本地） |
| 后端 | Python + FastAPI | 接口编排、教材匹配、切分与对齐、报告生成 |
| 模型编排 | Pi Agent + 千问 ASR / Omni（阿里百炼）+ DeepSeek Flash + 本地 faster-whisper | 各模型各司其职：云端负责转写与说话人，本地负责复听，DeepSeek 负责教学互动范围判定 |

关键目录：

| 位置 | 内容 |
| --- | --- |
| `frontend/src/pages/` | 首页、录音、结果确认、报告与历史记录 |
| `frontend/src/lib/` | 录音处理、档案统计与浏览器存储 |
| `backend/pi/` | Pi 分析引擎、规则、教材库与运行日志 |
| `backend/reading/` | 认读单元切分、序列对齐与证据收集 |
| `backend/split/` | 音频切分与转写缓存 |
| `frontend/tests/` | 前端逻辑测试（Node test runner）与后端接口测试（unittest） |

## 六、如何运行

### 1. 快速体验（无需任何密钥和麦克风）

需要 Node.js 22.6+。克隆或下载解压后，在根目录执行：

```sh
npm ci
npm run dev
```

打开 [本机首页](http://localhost:5173/)，在「最近的识字记录」旁点击「查看示例报告」，即可完整走一遍报告与字山效果。

### 2. 分析真实录音（完整后端）

macOS / Linux，Python 3.11+，已安装 FFmpeg。保持前端运行，另开终端：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env.local
```

在 `.env.local` 中填写 `DASHSCOPE_API_KEY`（阿里云百炼）和 `DEEPSEEK_API_KEY`。另需安装 Pi CLI 与本地 Whisper 权重：

```sh
npm install -g @earendil-works/pi-coding-agent@1.10.0
.venv/bin/python -m pip install faster-whisper==1.2.1
.venv/bin/python -c "from huggingface_hub import snapshot_download; snapshot_download('Systran/faster-whisper-small', local_dir='.models/whisper-small')"
.venv/bin/python -m backend.web_server
```

macOS 用户也可在服务都关闭时双击 `启动陪你教Web版.command` 一键启动。本仓库不含家庭录音，请使用自己录制或获授权的音频；真实模型调用可能产生费用。

### 3. 测试与构建

```sh
npm test                                   # 前端逻辑测试，用模拟响应，无需密钥
npm run build                              # 构建产物位于 frontend/dist/
.venv/bin/python -m unittest discover -s frontend/tests -p 'test_*.py'   # 后端接口测试
```

`node frontend/build-desktop-preview.mjs` 可生成单文件预览 `artifacts/陪你教_Web预览.html`，方便不装环境的快速查看（仅示例数据）。
