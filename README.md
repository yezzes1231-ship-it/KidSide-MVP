# KidSide · 陪你教

家长可以录下或导入一次亲子识字互动，查看孩子独立读出的字、词和句子，核对结果后更新首页的识字档案。

## 先体验示例

下载 ZIP 并解压，或克隆仓库。进入包含根目录 package.json 和 requirements.txt 的文件夹，执行以下命令。需要 Node.js 22.6 或以上版本及 npm。

```sh
npm ci
npm run dev
```

打开 [本机首页](http://localhost:5173/)，点击「查看识字档案」，再点击「示例报告」。示例无需麦克风、Python 服务或 API Key，也不会点亮个人档案里的字。

## 分析自己的录音

以下命令适用于 macOS 或 Linux。保持前端运行，在第二个终端进入同一项目根目录。使用 Python 3.11 或以上版本，并安装 FFmpeg，确保终端能找到 ffmpeg 和 ffprobe。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
cp -n .env.example .env.local
```

在根目录的 `.env.local` 中为 `DASHSCOPE_API_KEY` 填写自己的阿里云百炼北京地域密钥。后端优先读取同名环境变量。不要把密钥写到前端或提交到 Git。

后端优先匹配本地教材。配置 `DEEPSEEK_API_KEY` 后，即使本地已匹配教材，也可能将整份转写、时间、说话人编号及教材内容发送给 DeepSeek，用于确定完整的教学互动范围。本地未匹配时还会请求推断教材。文本调用可能产生费用。已有边界缓存会直接复用。密钥留空且环境中也未配置时，使用本地规则或缓存，不向 DeepSeek 发送数据。

```sh
.venv/bin/python -m backend.web_server
```

前端将 `/api` 请求转发到本机 8787 端口。macOS 用户安装完依赖并配置密钥后，也可在两个服务都关闭时双击 `启动陪你教Web版.command` 一起启动。

1. 点击「开始记录亲子识字互动」开始录音，或点击「导入已有音频」。本仓库不含家庭录音。请使用自己录制或获准上传的音频。
2. 点击「开始分析」。后端会把录音发到阿里云百炼，进行转写和分析。真实调用可能产生费用，请只使用获准上传的内容。
3. 在「确认识字结果」中核对本次新增和已有的字。点击「加入识字档案」或「保存本次记录」后，档案才会更新。后端将转写缓存保存在本机 `backend/split/outputs/`。正式版认读使用 `backend/reading/`，按教学单元对齐转写并结合家长反馈判断。系统会按需将身份或认读存疑的局部音频及相关上下文发送给百炼 Omni。认读证据、复听缓存和人工确认前的结果保存在 `backend/split/outputs/reading/`。录音与确认后的档案保存在当前浏览器，换地址、换浏览器或清除站点数据会影响访问。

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
.venv/bin/python -m unittest discover -s frontend/tests -p 'test_*.py'
npm test
npm run build
```

构建产物位于 `frontend/dist/`。运行 `node frontend/build-desktop-preview.mjs` 可另行生成单文件预览 `artifacts/陪你教_Web预览.html`。单文件可查看示例，真实分析需要启动上述服务。
