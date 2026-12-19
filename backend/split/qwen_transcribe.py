"""千问 ASR。请求按录音指纹和时间范围缓存，所有输出时间为原录音的毫秒。"""
import base64
import io
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile
import wave

from .. import progress
from . import stable_split as stable

HERE = Path(__file__).resolve().parent
MODEL = "qwen-audio-3.1-asr-flash"
URL = "https://dashscope.aliyuncs.com/api/v1/services/aigc/multimodal-generation/generation"
MAX_MS = 20 * 60 * 1000
RATE = 16000


def read_key():
    key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if not key:
        config = HERE.parents[1] / ".env.local"
        if config.is_file():
            for line in config.read_text(encoding="utf-8").splitlines():
                name, _, value = line.partition("=")
                if name.strip() == "DASHSCOPE_API_KEY":
                    key = value.strip().strip("'\"")
                    break
    if not key:
        raise ValueError("请先在 KidSide 项目的 .env.local 中配置 DASHSCOPE_API_KEY。")
    return key


def save_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False, encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    Path(f.name).replace(path)


def windows(duration, pauses):
    # 尽量在停顿中间换请求。分块不用于决定最终语义切点。
    if not 0 < duration <= MAX_MS:
        raise ValueError("仅支持 0 到 20 分钟的有效录音，未上传音频。")
    n = math.ceil(duration / 205000)
    edges = [0]
    for i in range(1, n):
        goal = round(i * duration / n)
        candidates = [((a+b)//2, b-a) for a,b in pauses
                      if abs((a+b)//2-goal) <= 7000 and b-a >= 200]
        mid = max(candidates, key=lambda t: min(t[1],1500)*5 - abs(t[0]-goal),
                  default=(goal,0))[0]
        edges.append(mid)
    return list(zip(edges, edges[1:]+[duration]))


def audio_bytes(pcm):
    buf = io.BytesIO()
    with wave.open(buf,"wb") as dest:
        dest.setparams((1,2,RATE,0,"NONE","not compressed"))
        dest.writeframes(pcm)
    return buf.getvalue()


def request_asr(wav):
    import httpx
    key = read_key()
    uri = "data:audio/wav;base64," + base64.b64encode(wav).decode("ascii")
    payload = {"model":MODEL, "input":{"messages":[{"role":"user", "content":[
        {"type":"input_audio","input_audio":{"data":uri}}]}]},
        "parameters":{"format":"wav","sample_rate":"16000","speaker_diarization_enabled":True}}
    try:
        response = httpx.post(URL, headers={"Authorization":"Bearer "+key},
                              json=payload, timeout=httpx.Timeout(360, connect=20), trust_env=False)
    except httpx.HTTPError as exc:
        raise RuntimeError(f"百炼网络请求失败 {type(exc).__name__}，已完成的块会保留。") from exc
    if not response.is_success:
        msg = {401:"检查北京地域密钥",403:"检查模型权限",429:"检查限流和余额"}.get(
            response.status_code, "检查网络、额度和模型服务状态")
        raise ValueError(f"百炼返回 HTTP {response.status_code}，请{msg}。")
    data = response.json()
    output = data.get("output",{})
    rows = output.get("sentences")
    if rows is None:
        rows = output.get("output",{}).get("sentences")
    if not isinstance(rows, list) or (not rows and output.get("text")):
        raise ValueError("千问未返回可用的带时间戳语句。")
    return rows


def normalize(rows, start, end, block):
    result = []
    for row in rows:
        text = row["text"].strip()
        if not text:
            continue
        a,b = round(row["begin_time"]),round(row["end_time"])
        if a < 0 or a >= end-start or b <= a or b > end-start+1000:
            raise ValueError(f"第 {block} 块返回无效时间戳，请检查转写。")
        result.append({"start_ms":start+a,"end_ms":min(start+b,end),
                       "block":block,"speaker_id":row.get("speaker_id"),"text":text})
    return sorted(result,key=lambda r:r["start_ms"])


def transcribe(audio, duration, pauses, sha, cache):
    spans = windows(duration, pauses)
    cache.mkdir(parents=True,exist_ok=True)
    pcm = None
    all_rows = []
    for i, (start,end) in enumerate(spans,1):
        progress.stage("transcribe", current=i, total=len(spans))
        path = cache / f"{MODEL}-{start}-{end}.json"
        label = f"千问转写 {i}/{len(spans)}  {stable.stamp(start)} — {stable.stamp(end)}"
        if path.exists():
            saved = json.loads(path.read_text(encoding="utf-8"))
            if saved["audio_sha256"] != sha or saved["model"] != MODEL:
                raise ValueError("缓存与录音不匹配。")
            rows = normalize(saved["sentences"],start,end,i)
            print(label, "使用缓存", flush=True)
        else:
            if pcm is None:
                pcm = subprocess.check_output(["ffmpeg","-nostdin","-v","error","-xerror","-i",str(audio),
                    "-map","0:a:0","-ac","1","-ar",str(RATE),"-f","s16le","pipe:1"])
                if abs(len(pcm)/32 - duration)>500:
                    raise ValueError("音频时间轴异常，请先导出连续录音。")
            print(label, "发送至阿里云百炼…",flush=True)
            raw = request_asr(audio_bytes(pcm[start*32:end*32]))
            rows = normalize(raw,start,end,i)
            save_json(path,{"audio_sha256":sha,"model":MODEL,"start_ms":start,"end_ms":end,"sentences":raw})
        all_rows.extend(rows)
    return all_rows


def prepare(audio):
    if not audio.is_file():
        raise ValueError(f"找不到录音 {audio}")
    duration, pauses = stable.probe_audio(audio)
    windows(duration,pauses)
    sha = stable.digest(audio)
    folder = HERE / "outputs" / (audio.stem[:45]+"-"+sha[:12])
    rows = transcribe(audio,duration,pauses,sha,folder/"asr-cache")
    if stable.digest(audio) != sha:
        raise ValueError("转写期间录音被更改，请重新选择。")
    save_json(folder/"转写.json",{"model":MODEL,"audio_sha256":sha,"duration_ms":duration,"rows":rows})
    return folder,sha,duration,pauses,rows


if __name__ == "__main__":
    import sys
    print(prepare(Path(sys.argv[1]).resolve())[0])
