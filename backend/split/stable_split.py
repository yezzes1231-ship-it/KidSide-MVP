import hashlib
import re
import subprocess
from bisect import bisect_left, bisect_right

QUIET_DB = -38
BREAK = re.compile(r"喝水|口渴|上厕所|尿尿|等一下|等一等|歇一会|休息一下|盖被|有点冷|拿水|吃东西|我累了")
CLOSE = re.compile(r"读完了|念完了|这一组结束|读得好|真棒|好棒|非常棒|读对了|很好|对了[。！!]*$")

def compact(text):
    return re.sub(r"[^\u3400-\u9fffA-Za-z0-9]", "", text)


def stamp(ms):
    m, s = divmod(ms, 60000)
    return f"{m:02}:{s/1000:06.3f}"


def probe_audio(audio):
    # 用解码后的时间轴，避免把容器起始偏移计入尾段时长。
    result = subprocess.run(["ffmpeg","-nostdin","-hide_banner","-nostats","-i",str(audio),
             "-map","0:a:0","-af",f"silencedetect=noise={QUIET_DB}dB:d=0.18",
             "-progress","pipe:1","-f","null","-"],capture_output=True,check=True,text=True,errors="replace")
    log=result.stderr
    times=re.findall(r"^out_time_us=(\d+)$",result.stdout,re.M)
    if not times or int(times[-1])<=0:
        raise ValueError("无法读取有效音频时长。")
    duration=round(int(times[-1])/1000)
    pairs = re.findall(r"silence_start: ([\d.e+-]+).*?silence_end: ([\d.e+-]+)",log,re.S)
    return duration, [(round(float(a)*1000),round(float(b)*1000)) for a,b in pairs]


_PROMPT = re.compile(
    r"继续吧|从头读|你来读|请你读|指着读|下一句|下一组|读一读|"
    r"(?:这个?|那个?|下一个)(?:字|词)?(?:怎么[读念]|是什么字|读什么|认识吗)|"
    r"你看(?:看)?(?:这个字|旁边)|这个呢$"
)
_HESITATION = re.compile(
    r"(?:嗯|呃|啊|我|这个|这字|还|也)*(?:不知道|不会读|不会念|不会|不认识|想不起来|"
    r"忘了|好像是|应该是|我想想|等我想想)(?:了|啊|呀|呢|吧|怎么读|怎么念)*"
)
_CORRECTION = re.compile(r"^(?:不对|不是|错了|读错了|我读错了|应该是)")


def _same_speaker(a, b):
    # ASR 分块后会重新编号，跨块不能用同一个编号认定是同一人。
    return (a.get("speaker_id") is not None and a.get("block") == b.get("block")
            and a.get("speaker_id") == b.get("speaker_id"))


def _attempt_start(rows, anchor, lower):
    """从已定位的试读向前收拢紧邻话轮。犹豫、纠正自身不能触发分组。"""
    start = anchor
    while start > lower:
        i = start - 1
        row, following = rows[i], rows[start]
        gap = following["start_ms"] - row["end_ms"]
        value = compact(row["text"])
        if gap > 5000 or rows[anchor]["start_ms"] - row["end_ms"] > 12000:
            break
        if CLOSE.search(row["text"]) or BREAK.search(row["text"]):
            break
        if _PROMPT.search(value):
            start = i
            continue
        same = _same_speaker(row, following)
        prompted = (i > lower and gap <= 2000
                    and row["start_ms"] - rows[i-1]["end_ms"] <= 5000
                    and _PROMPT.search(compact(rows[i-1]["text"])))
        if _HESITATION.fullmatch(value) and ((same and gap <= 2500) or prompted):
            start = i
            continue
        if (same and gap <= 1000 and value in {"嗯", "呃", "啊"} and i > lower
                and (prompted or _HESITATION.fullmatch(compact(rows[i-1]["text"])))):
            start = i
            continue
        # “去……不对，是就”或“去 / 不对 / 就”。只带回同一说话人的短试读。
        if same and gap <= 2000 and len(value) <= 6 and _CORRECTION.match(value):
            start = i
            continue
        if (same and gap <= 1500 and 1 <= len(value) <= 3
                and _CORRECTION.match(compact(following["text"]))):
            start = i
            continue
        break
    return start


def _lead_in(hit, rows, first, lower):
    """向前找试读开头及紧邻的朗读指令，不能越过上一组或连读复习。"""
    terms = [compact(u["text"]) for u in hit.group["units"]]
    sentence = hit.group["type"] == "sentence"
    start = first
    for i in range(first-1, lower-1, -1):
        value = compact(rows[i]["text"])
        if sentence:
            # 例如“太太阳出”“太阳去”出现在流利读完整句之前。
            evidence = terms[0][:2] in value or (len(value) >= 2 and value in terms[0])
        else:
            evidence = value in terms[:3]
        if evidence:
            start = i
        elif start-i > 3 and rows[start]["start_ms"] - rows[i]["end_ms"] > 15000:
            break
    return _attempt_start(rows, start, lower)


def _boundary(left, right, rows, owners, pauses):
    before, after = owners[left.activity_end-1], owners[right.start]
    a, b = rows[before]["end_ms"], rows[after]["start_ms"]
    if before != after:
        # 将上一组的讲解、反馈保留到下一组试读之前。只在行间寻找安全边界。
        lead = _lead_in(right, rows, after, before+1)
        previous_end = a
        options = []
        # 试读与其前置话轮是一个整体。发生重叠时只能向前找，不能切进尝试中间。
        for i in range(before+1, lead+1):
            start = rows[i]["start_ms"]
            if previous_end <= start:
                options.append((abs(lead-i), previous_end, start))
            previous_end = max(previous_end, rows[i]["end_ms"])
        if not options:
            return None
        _, a, b = min(options)
        goal = (a+b)//2
        quiet = [(x+y)//2 for x,y in pauses if a <= (x+y)//2 <= b]
        return min((t for t in quiet if abs(t-goal) <= 400),
                   key=lambda t: abs(t-goal), default=goal)

    # 同行无逐字时间。仅在两组紧邻且估算位置附近有唯一语音间隙时采用。
    if left.activity_end != right.start:
        return None
    first = bisect_left(owners, before)
    count = bisect_right(owners, before) - first
    goal = b + (a-b)*(right.start-first)//count
    options = [(x+y)//2 for x,y in pauses if b < x < y < a
               and abs((x+y)//2-goal) <= min(350, (a-b)//count)]
    return options[0] if len(options) == 1 else None


def plan_groups(rows, matches, owners, pauses, duration):
    """无法分开的学习对象共享音频窗口，保留各自的教材和原始转写位置。"""
    cuts, segments = [], []
    boundaries = [0]
    for left, right in zip(matches, matches[1:]):
        point = _boundary(left, right, rows, owners, pauses)
        if point is not None and boundaries[-1] < point < duration:
            boundaries.append(point)
            cuts.append(dict(ms=point, reason="进入分组 " + right.group["id"],
                             flags=[], context=rows[owners[right.start]]["text"][:52]))
        else:
            boundaries.append(boundaries[-1])
    boundaries.append(duration)

    for i, hit in enumerate(matches):
        group = hit.group
        first, last = owners[hit.start], owners[hit.end-1]
        lower = boundaries[i]
        begin = bisect_left(boundaries, lower)
        stop = bisect_right(boundaries, lower)
        upper = boundaries[stop]
        core_start = max(lower, rows[first]["start_ms"])
        core_end = min(upper, max(r["end_ms"] for r in rows[first:last+1]))
        if core_end <= core_start:
            continue
        # 无可靠行间切点时复用同一份切片，不能从某个组的中间强行截断。
        window_first = owners[matches[begin].start]
        window_last = owners[matches[stop-1].activity_end-1]
        start, end = lower, upper
        if begin == 0:
            lead = _lead_in(matches[begin], rows, window_first, 0)
            start = max(0, rows[lead]["start_ms"] - 1000)
        if stop == len(matches):
            # 末组没有下一核心作界限。保留纠正、最后几个零散字及结束反馈。
            final = matches[stop-1]
            target = final.target
            tail = max(r["end_ms"] for r in rows[window_first:window_last+1])
            for row in rows[window_last+1:]:
                if row["start_ms"] - tail > 60000:
                    break
                value = compact(row["text"])
                if re.search(r"学到这|今天就到|不学了|结束了|拜拜", value):
                    break
                if final.group["type"] == "character":
                    related = any(ch in target for ch in value)
                else:
                    related = any(value[j:j+2] in target for j in range(len(value)-1))
                if related or CLOSE.search(row["text"]):
                    tail = max(tail, row["end_ms"])
            end = min(duration, tail + 1000)
        reviews = [{"audio_group_id": r.group["id"], "start_ms": rows[owners[r.start]]["start_ms"],
                    "end_ms": rows[owners[r.end-1]]["end_ms"],
                    "transcript_start": r.start, "transcript_end": r.end} for r in hit.reviews]
        segments.append(dict(
            shared_audio=stop-begin > 1, reviews=reviews,
            index=len(segments)+1, start=start/1000, end=end/1000, start_ms=start, end_ms=end,
            core_start_ms=core_start, core_end_ms=core_end,
            transcript_start=hit.start, transcript_end=hit.end,
            audio_group=group, unit_ids=group["unit_ids"], type=group["type"],
            text=" ".join(u["text"] for u in group["units"]),
            reason="模型候选经转写匹配" if group.get("inferred") else "教材音频分组"))
    return segments, cuts


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024),b""):
            h.update(block)
    return h.hexdigest()
