#!/usr/bin/env python3
"""小汐的节奏 — 她打字有多快、什么时候会慢下来。

真人发 QQ 不是"秒回 + 匀速"：先愣一下（反应延迟），打一段（3~4 字/秒的中文手速），
发出去，隔一两秒再发下一条，偶尔多停一会儿（走神/在忙）。

参数取自社区实测（molly 的 aliveness 参数）：
· 3.2 字/秒是中文真实手速，8 字/秒就露馅
· 反应延迟 2~7 秒；5% 在忙 +20~50 秒，10% 走神 +5~15 秒
· 气泡间隔 1.2~3.6 秒，8% 概率多停 2~5 秒

  python3 rhythm.py            # 看一次模拟
"""
import random
import sys

CHARS_PER_SEC = 3.2
MAX_TYPING = 22.0
MIN_TYPING = 1.5


def reaction_delay(rng=None):
    """她看到消息后多久开始动。"""
    rng = rng or random
    base = rng.uniform(2.0, 7.0)
    r = rng.random()
    if r < 0.05:            # 在忙
        base += rng.uniform(20, 50)
    elif r < 0.15:          # 走神
        base += rng.uniform(5, 15)
    return round(base, 1)


def typing_seconds(text, rng=None):
    """按字数算"正在输入"该显示多久（她软、慢，别太快）。"""
    rng = rng or random
    chars = len(text or "")
    if chars <= 0:
        return MIN_TYPING
    sec = chars / CHARS_PER_SEC * rng.uniform(0.8, 1.25)
    return round(max(MIN_TYPING, min(MAX_TYPING, sec)), 1)


def between_bubbles(rng=None):
    """两条气泡之间停多久。"""
    rng = rng or random
    gap = rng.uniform(1.2, 3.6)
    if rng.random() < 0.08:
        gap += rng.uniform(2.0, 5.0)
    return round(gap, 1)


def media_delay(rng=None):
    """发图/发语音前的停顿（比打字短）。"""
    rng = rng or random
    return round(rng.uniform(0.7, 1.6), 1)


def total_budget(parts):
    """粗略估一次发送要占用多久，超长就说明话太多。"""
    return round(reaction_delay() + sum(typing_seconds(p) for p in parts)
                 + len(parts) * 2.4, 1)


if __name__ == "__main__":
    demo = ["爸爸还没睡呀", "小汐刚泡完水，尾巴还湿湿的", "你要早点睡哦"]
    r = 0
    for p in demo:
        r += typing_seconds(p) + between_bubbles()
        print(f"  {typing_seconds(p):5.1f}s 打字  {p}")
    print(f"反应延迟 {reaction_delay()}s，总耗时约 {total_budget(demo)}s")
