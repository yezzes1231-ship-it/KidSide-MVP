"""汉字提取工具：从任意文本中按序取出汉字，供转写对齐使用。"""
import re


def hanzi(text):
    return "".join(re.findall(r"[\u3400-\u9fff]", text))
