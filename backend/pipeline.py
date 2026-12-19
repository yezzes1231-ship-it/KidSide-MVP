"""按切分结果携带的学习对象逐段识别，汇总独立读出的字。"""
import json
import subprocess
import tempfile
from pathlib import Path

from .split import split_audio
from .recognize import NoChildReading, recognize
from . import progress
from .materials import hanzi, load_lessons
from .word_turns import reconcile_words
from .sentence_turns import reconcile_sentence_hints


def _slice(audio_path, start, end, out_path):
    """用 ffmpeg 从原录音切出一段到 out_path。"""
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-n", "-i", str(audio_path),
                    "-ss", f"{start:.3f}", "-t", f"{end - start:.3f}",
                    "-map", "0:a:0", "-c:a", "aac", "-b:a", "128k", str(out_path)], check=True)


def process_audio(audio_path, key, resolve_material, *, online=True, provider="deepseek",
                  cache_dir=None, min_segment_seconds=2.0):
    """切分并识别一段录音，返回独立读出的字（去重）与详细记录。

    resolve_material 仅兼容不带 audio_group 的旧分段。
    """
    audio_path = Path(audio_path).expanduser().resolve()
    split = split_audio(audio_path, key=key, online=online, provider=provider)

    if not split["segments"]:
        raise NoChildReading("未定位到可靠的学习分组。" + split["material"]["status"])

    detailed = []
    empty_segments = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        clips = {}
        for number, seg in enumerate(split["segments"], 1):
            progress.stage("reading", current=number, total=len(split["segments"]), step="prepare")
            material = seg.get("audio_group")
            if not material:
                if seg["end"] - seg["start"] < min_segment_seconds:
                    continue
                if resolve_material:
                    material = resolve_material(seg, split["material"], split["rows"])
            if not material:
                detailed.append({"segment": seg, "skipped": "教材未解析到"})
                continue
            progress.reading_step("prepare", kind=material["type"])
            seg["type"] = material["type"]
            seg["unit_ids"] = [u["id"] for u in material["units"]]
            window = (seg["start_ms"], seg["end_ms"])
            if window not in clips:
                clips[window] = tmp / f"seg-{seg['index']:02d}.m4a"
                _slice(audio_path, seg["start"], seg["end"], clips[window])
            seg_path = clips[window]
            # 转写时间相对原录音，复听时间相对切片。
            transcript = _segment_rows(seg, split["rows"])
            try:
                result = recognize(seg_path, material, key, cache_dir=cache_dir or tmp, transcript=transcript)
            except NoChildReading as exc:
                empty_segments.append(seg["index"])
                detailed.append({"segment": seg, "kind": material["type"], "skipped": str(exc)})
                continue
            for row in result["rows"]:
                row["segment_index"] = seg["index"]
                row["segment_type"] = seg["type"]
                if "audio_group" in seg:
                    row["audio_group_id"] = material["id"]
            detailed.append({"segment": seg, "kind": result["kind"], "rows": result["rows"]})

    progress.stage("summary")
    if empty_segments and not any(d.get("rows") for d in detailed):
        raise NoChildReading("本次未识别到可判断的孩子认读音节。请检查是否包含孩子单独朗读的片段。")
    return _summarize({"segments": split["segments"], "material": split["material"],
                       "details": detailed, "emptyReadingSegments": empty_segments})


def _segment_rows(seg, rows):
    start, end = seg["start_ms"], seg["end_ms"]
    if "audio_group" not in seg:
        return [{"start": (r["start_ms"] - start) / 1000,
                 "end": (r["end_ms"] - start) / 1000,
                 "text": r["text"], "speaker_id": r.get("speaker_id")}
                for r in rows if start <= r["start_ms"] < end]

    transcript = []
    offset = 0
    for r in rows:
        text = r["text"]
        chars = hanzi(text)
        base, offset = offset, offset + len(chars)
        a, b = max(start, r["start_ms"]), min(end, r["end_ms"])
        if a >= b:
            continue
        # 行内有可靠切点时，只给分析模块本侧的转写，不把邻组的字带进来。
        if r["start_ms"] < start or r["end_ms"] > end:
            left = max(0, seg["transcript_start"] - base)
            right = min(len(chars), seg["transcript_end"] - base)
            if left >= right:
                continue
            text = chars[left:right]
        transcript.append(dict(start=(a-start)/1000, end=(b-start)/1000,
                               text=text, speaker_id=r.get("speaker_id")))
    return transcript


def _summarize(result):
    independent, assisted = {}, {}
    for detail in result["details"]:
        for row in detail.get("rows", []):
            ch = row.get("character")
            if not ch:
                continue
            if row["decision"] == "独立读出":
                independent[ch] = None
            elif row["decision"] in ("提示后读出", "跟读", "本次未独立读对"):
                assisted[ch] = None
    return {**result, "sentenceReviewVersion": 2, "independentCount": len(independent), "independentCharacters": list(independent),
            "nonIndependentCharacters": [ch for ch in assisted if ch not in independent]}


def recheck_pending(result, digest):
    """只用本地同一音频的转写复核旧认读记录，不访问模型或改写已保存的结果。"""
    if result.get("sentenceReviewVersion") == 2:
        for detail in result["details"]:
            for r in detail.get("rows", []):
                if r.get("character") in ("出","来","太","阳") or r.get("pinyin") in ("chu","lai","qu"):
                    print(*(r.get(k) for k in "start unit_id position pinyin character review_character review_hint hint feedback decision".split()),flush=True)
        return {**result, "sentenceReviewVersion": 3}
    folder = Path(__file__).parent / "split" / "outputs"
    files = sorted(folder.glob(f"*-{digest[:12]}/转写.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    for file in files:
        data = json.loads(file.read_text(encoding="utf-8"))
        if data.get("audio_sha256") == digest:
            break
    else:
        return None
    units = {u["id"]:u for lesson in load_lessons() for u in lesson["units"] if u["type"] in ("word", "sentence")}
    for detail in result["details"]:
        if detail.get("kind") not in ("word", "sentence") or not detail.get("rows"):
            continue
        seg = detail["segment"]
        transcript = _segment_rows(seg, data["rows"])
        if detail["kind"] == "sentence":
            reconcile_sentence_hints(detail["rows"], transcript)
            continue
        reconcile_words(detail["rows"], transcript, [units[k] for k in seg["unit_ids"]])
    return _summarize(result)


if __name__ == "__main__":
    import sys
    # 命令行自测：需在 backend/materials 下准备教材，并传入教材解析方式
    print(json.dumps({"usage": "process_audio(audio_path, key, resolve_material)"}, ensure_ascii=False))
    sys.exit(0)
