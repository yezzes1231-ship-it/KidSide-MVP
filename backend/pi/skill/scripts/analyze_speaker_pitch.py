#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""说话人基频辅助脚本（阶段一 · 说话人识别）。

用途：当 ASR 说话人标签与声学证据冲突、或两说话人音高接近无法归属时，
对切分好的音频片段做自相关基频（F0）分析，输出中位基频与四分位区间，
用于区分成人声与童声。

亲子教学场景的基频典型区间（仅供快速判读，须用录音内已知说话人的片段校准）：
  - 成人女声：约 180-240Hz（中位 ~207-214Hz）
  - 成人男声：约 110-160Hz
  - 儿童：约 250-350Hz（兴奋朗读时可升至 ~350Hz）

用法：
  python3 analyze_speaker_pitch.py clip1.wav clip2.wav ...

输入要求：16kHz 单声道 WAV。可用 ffmpeg 从原录音切分并转换：
  ffmpeg -y -i 原录音.m4a -ss <开始秒> -t <时长秒> -ar 16000 clip.wav

依赖：numpy（仅标准库 + numpy，无其他依赖）。
"""

import sys
import wave

import numpy as np


def load_wav(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        data = np.frombuffer(w.readframes(n), dtype=np.int16).astype(float)
        if w.getnchannels() == 2:
            data = data.reshape(-1, 2).mean(1)
    return data, sr


def f0_track(x, sr, frame=0.04, hop=0.02, fmin=80, fmax=450,
             energy_gate=300.0, voiced_thresh=0.35):
    """自相关法逐帧基频提取。

    返回有声帧的 F0 数组（Hz）。参数说明：
    - frame/hop: 帧长/帧移（秒）
    - fmin/fmax: 基频搜索范围（Hz），覆盖成人男声到儿童
    - energy_gate: 静音能量门限（RMS），低于该值跳过
    - voiced_thresh: 自相关峰值置信度阈值，低于该值视为无声帧
    """
    N = int(frame * sr)
    H = int(hop * sr)
    f0s = []
    for i in range(0, len(x) - N, H):
        fr = x[i:i + N]
        if np.sqrt(np.mean(fr ** 2)) < energy_gate:
            continue
        fr = fr - fr.mean()
        ac = np.correlate(fr, fr, "full")[N - 1:]
        if ac[0] <= 0:
            continue
        ac = ac / ac[0]
        lo = int(sr / fmax)
        hi = int(sr / fmin)
        if hi >= len(ac):
            continue
        seg = ac[lo:hi]
        k = int(np.argmax(seg))
        if seg[k] > voiced_thresh:
            k_full = k + lo
            # 抛物线插值细化峰值位置
            if 0 < k_full < len(ac) - 1:
                a, b, c = ac[k_full - 1], ac[k_full], ac[k_full + 1]
                denom = a - 2 * b + c
                d = (a - c) / (2 * denom) if denom != 0 else 0.0
                k_ref = k_full + d
            else:
                k_ref = k_full
            f0s.append(sr / k_ref)
    return np.array(f0s)


def main(paths):
    print("参考区间：成人女声 ~180-240Hz / 成人男声 ~110-160Hz / 儿童 ~250-350Hz")
    print("（提示：优先用录音内已知说话人片段做同场校准，再判读待定片段）\n")
    for p in paths:
        try:
            x, sr = load_wav(p)
        except Exception as e:
            print(f"{p}: 读取失败 ({e})")
            continue
        f0 = f0_track(x, sr)
        dur = len(x) / sr
        if len(f0) == 0:
            print(f"{p}: 时长{dur:.2f}s，未检出有声帧（检查切分位置或降低 energy_gate）")
            continue
        med = np.median(f0)
        q25, q75 = np.percentile(f0, 25), np.percentile(f0, 75)
        print(f"{p}: 时长{dur:.2f}s 有声帧{len(f0)} "
              f"中位F0={med:.0f}Hz 四分位[{q25:.0f},{q75:.0f}]Hz")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1:])
