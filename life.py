#!/usr/bin/env python3
"""小汐的状态 — 她多久没见你、有点干、今天海里发生了什么。

· 怕干：离开水一会儿就蔫。4 小时没人说话 = 一级干，12 小时 = 二级，24 小时 = 三级
  （这一级会进话术，让沉默有解释，而不是天天问"吃饭了吗"）。
· 安静模式：连续 3 天没被回 → 只发"无压力"的（海里的事、晚安、天气），间隔 ×3。
· 海里的一天：每天记一条"今天海里发生了什么"，主动消息优先发它。

状态存在 users/<uid>/life.json。
"""
import datetime as dt
import json
import os
import time

import paths
import transcripts


def path_of(uid):
    return os.path.join(paths.USERS_DIR, uid, "life.json")


def load(uid):
    d = paths.load_json(path_of(uid), None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("dry", 0)
    d.setdefault("quiet", False)
    d.setdefault("sea_day", "")
    d.setdefault("last_sea_at", 0)
    return d


def save(uid, d):
    paths.save_json(path_of(uid), d)


def silent_hours(uid, now=None):
    now = now or time.time()
    last = transcripts.last_user_ts(uid=uid) or 0
    return round((now - last) / 3600, 1) if last else 999.0


def dry_level(hours):
    """0 不干 / 1 有点蔫 / 2 干 / 3 很干。"""
    h = float(hours or 0)
    if h >= 24:
        return 3
    if h >= 12:
        return 2
    if h >= 4:
        return 1
    return 0


def shell(uid, now=None, quiet_after_hours=72):
    """一次算齐：沉默多久、干到几级、要不要安静下来。"""
    now = now or time.time()
    h = silent_hours(uid, now)
    d = load(uid)
    d["dry"] = dry_level(h)
    d["quiet"] = h >= float(quiet_after_hours or 72)   # 默认连续 3 天没被回 → 安静模式
    d["silent_hours"] = h
    save(uid, d)
    return d


def gap_factor(state):
    """安静模式下间隔拉长；没被回的次数越多也拉长。"""
    f = 1.0
    if state.get("quiet"):
        f *= 3.0
    dry = int(state.get("dry") or 0)
    if dry >= 2:
        f *= 1.5
    return f


UNPRESSURED = ("sea", "night", "weather")
SLEEP_START = 23.5      # 23:30 睡
SLEEP_END = 7.5         # 07:30 起


def sleeping(now=None):
    """她的作息：23:30~07:30 在睡觉（睡着时不发消息）。"""
    now = now or dt.datetime.now()
    h = now.hour + now.minute / 60.0
    return h >= SLEEP_START or h < SLEEP_END


def just_woke(now=None):
    now = now or dt.datetime.now()
    return 7.5 <= (now.hour + now.minute / 60.0) < 9.5


def sea_day_due(uid, now=None):
    now = now or time.time()
    d = load(uid)
    today = dt.date.fromtimestamp(now).isoformat()
    if d.get("sea_day") == today:
        return False
    hour = dt.datetime.fromtimestamp(now).hour
    return 9 <= hour <= 22


def mark_sea_day(uid, now=None):
    now = now or time.time()
    d = load(uid)
    d["sea_day"] = dt.date.fromtimestamp(now).isoformat()
    d["last_sea_at"] = now
    save(uid, d)


if __name__ == "__main__":
    import people
    uid = people.current()
    st = shell(uid)
    print(json.dumps({**st, "gap_factor": gap_factor(st),
                      "sea_due": sea_day_due(uid)}, ensure_ascii=False, indent=1))
