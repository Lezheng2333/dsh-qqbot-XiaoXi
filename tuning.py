#!/usr/bin/env python3
"""小汐的自调参 — 只能在白名单里小步调，越界自动截断。

设计借自社区的共识（Avernet 调研 / GEPA / Hermes）：
· 只动数值，不动代码、不动人设文本；
· 每个旋钮有上下限和单次步长，一步只挪一点（itemized delta）；
· 改动单独存 users/<uid>/tuning.json，config.json 不动，随时 --reset；
· 每次改动都写一条理由进 tuning_log.jsonl，人能看懂她为什么改。

  python3 tuning.py                 # 看当前生效的覆盖值
  python3 tuning.py log             # 看改动历史
  python3 tuning.py reset           # 全部恢复默认
  python3 tuning.py set sticker_prob 0.35 --why "手调"
"""
import json
import os
import sys
import time

import paths
import people

# 名称 -> (最小, 最大, 默认, 单次最大步长, 说明)
KNOBS = {
    "sticker_prob": (0.2, 0.7, 0.45, 0.06, "发图概率"),
    "voice_prob": (0.0, 0.20, 0.08, 0.02, "发语音概率"),
    "daily_max": (3, 14, 10, 1, "每日上限"),
    "gap_mult": (0.7, 2.5, 1.0, 0.15, "主动间隔系数（越大越安静）"),
    "quiet_after_hours": (36, 120, 72, 12, "多少小时没回就进安静模式"),
    "max_chars": (45, 110, 90, 10, "一条消息最多几个字"),
    "question_budget": (1, 2, 1, 1, "一轮最多几个问号"),
}


def path_of(uid):
    return people.path(uid, "tuning.json")


def log_path(uid):
    return people.path(uid, "tuning_log.jsonl")


def load(uid):
    d = paths.load_json(path_of(uid), None)
    if not isinstance(d, dict):
        d = {}
    return d


def save(uid, d):
    paths.save_json(path_of(uid), d)


def clamp(name, value):
    lo, hi, _dflt, _step, _why = KNOBS[name]
    return max(lo, min(hi, value))


def overrides(uid):
    """只返回被改过的项（其余用 config.json 的默认）。"""
    d = load(uid)
    out = {}
    for k, v in (d.get("values") or {}).items():
        if k in KNOBS:
            out[k] = clamp(k, v)
    return out


def nudge(uid, name, delta, why=""):
    """小步调整；返回 (旧值, 新值) 或 None（被上限挡住/无效）。"""
    if name not in KNOBS:
        return None
    lo, hi, dflt, step, _ = KNOBS[name]
    cur = float(overrides(uid).get(name, dflt))
    delta = max(-step, min(step, float(delta)))
    new = round(max(lo, min(hi, cur + delta)), 3)
    if new == cur:
        return None
    d = load(uid)
    d.setdefault("values", {})[name] = new
    d["updated"] = time.time()
    save(uid, d)
    _log(uid, name, cur, new, why)
    return (cur, new)


def set_value(uid, name, value, why="手动"):
    if name not in KNOBS:
        raise SystemExit(f"未知旋钮：{name}（可用：{', '.join(KNOBS)}）")
    lo, hi, dflt, _step, _ = KNOBS[name]
    new = round(max(lo, min(hi, float(value))), 3)
    d = load(uid)
    cur = float(overrides(uid).get(name, dflt))
    d.setdefault("values", {})[name] = new
    d["updated"] = time.time()
    save(uid, d)
    _log(uid, name, cur, new, why)
    return (cur, new)


def reset(uid):
    save(uid, {"values": {}, "updated": time.time()})
    _log(uid, "reset", 0, 0, "全部恢复默认")


def _log(uid, name, old, new, why):
    try:
        line = {"ts": int(time.time()), "name": name, "old": old, "new": new,
                "why": why}
        with open(log_path(uid), "a", encoding="utf-8") as f:
            f.write(json.dumps(line, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001
        pass


def history(uid, n=20):
    out = []
    try:
        with open(log_path(uid), encoding="utf-8") as f:
            for line in f.readlines()[-n:]:
                try:
                    out.append(json.loads(line))
                except Exception:  # noqa: BLE001
                    continue
    except OSError:
        pass
    return out


if __name__ == "__main__":
    args = sys.argv[1:]
    uid = people.current()
    cmd = args[0] if args else "show"
    if cmd == "log":
        for h in history(uid):
            print(f"{time.strftime('%m-%d %H:%M', time.localtime(h['ts']))}  "
                  f"{h['name']}: {h['old']} → {h['new']}  （{h['why']}）")
    elif cmd == "reset":
        reset(uid)
        print("已恢复默认")
    elif cmd == "set" and len(args) > 2:
        why = args[args.index("--why") + 1] if "--why" in args else "手动"
        print(set_value(uid, args[1], args[2], why))
    else:
        ov = overrides(uid)
        print("旋钮                默认 → 当前")
        for k, (lo, hi, dflt, step, why) in KNOBS.items():
            cur = ov.get(k, dflt)
            mark = " *" if k in ov else ""
            print(f"  {k:20s} {dflt:>6} → {cur:<6}{mark}  [{lo}~{hi}] {why}")
