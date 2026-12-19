"""独立认读判定规则（字/词/句通用）。

只要没有家长提前给音、没有纠正、没有打断，孩子自行读出的音节就判「独立读出」。
家长在孩子之后复述（中性重复）不算跟读、不算提示；读音对错不参与独立性判定。
"""
VERSION = "3.0"
INCLUDED = ("独立读出",)
UNASSISTED = {"无提示", "一般提问"}
ASSISTED = {"提前给音", "部分提示"}
CORRECTION = {"明确纠正", "示范改音"}
AMBIGUOUS_FB = {"要求重读", "不确定"}
AMBIGUOUS_NEXT = {"被打断", "不确定"}
FEEDBACK = {"未听到反馈", "明确认可", "明确纠正", "示范改音", "要求重读", "中性重复", "无关回应", "不确定"}
NEXT = {"自然继续", "停下重读", "被打断", "练习结束", "片段截断", "不确定"}


def normal(py):
    """把拼音规范化：v 转 ü，j/q/x/y 后的 ü 转 u。"""
    if not py or py == "null":
        return ""
    py = py.lower().replace("v", "ü")
    return py.replace("ü", "u") if py[0] in "jqxy" else py


def exact(sound, ref):
    """盲听音节与教材标准读音是否完全相符（拼音 + 声调）。"""
    return (bool(ref) and bool(normal(sound["pinyin"])) and
            normal(sound["pinyin"]) == normal(ref[0]) and
            sound["tone"] is not None and sound["tone"] == ref[1])


def decide(sound, attempt, event, ref, support, duration, has_next):
    """按独立性判定一次尝试。家长在孩子之后复述（中性重复）不阻止独立读出。"""
    pre = event.get("pre")
    prior = attempt.get("hint")
    fb = event.get("feedback")
    nxt = event.get("next")
    if not ref or not ref[0]:
        return "待确认", "无法定位到教材字。"
    if "跟读" in (pre, prior):
        return "跟读", "家长先示范，孩子随后模仿。"
    if pre in ASSISTED or prior in ASSISTED:
        return "提示后读出", "家长在本次尝试前给过字音或线索。"
    if pre not in UNASSISTED or prior not in UNASSISTED:
        return "待确认", "提示时序不清，或双方同时发声。"
    if fb not in FEEDBACK or nxt not in NEXT:
        return "待确认", "缺少可用的后续话轮记录。"
    if fb in CORRECTION:
        return "本次未独立读对", "孩子先尝试，随后家长纠正或示范改音。"
    if fb in AMBIGUOUS_FB or nxt == "不确定":
        return "待确认", "家长要求重读、或后续指向不明。"
    if nxt == "被打断" and (event.get("evidence") or "").strip():
        return "待确认", "孩子被家长打断，未能自行读完。"
    return "独立读出", "孩子自行读出，家长未提前提示、未纠正、未被打断。"
