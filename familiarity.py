#!/usr/bin/env python3
"""小汐和你熟到什么程度 — 只影响她怎么叫你、敢不敢撒娇，不做权限。

一天只算一次"共同经历"（防刷），等级带滞回（防抖），增长的幅度像遗忘曲线：
  初识 → 熟了 → 很熟 → 最熟
称呼也跟着变：爸爸 → 爸爸～ → 爸爸爸爸

存在 users/<uid>/familiarity.json。
"""
import datetime as dt
import os
import time

import paths

TIERS = [("初识", 0), ("熟了", 4), ("很熟", 15), ("最熟", 40)]
EXIT = [("初识", 0), ("熟了", 3), ("很熟", 12), ("最熟", 35)]
ADDRESS = {"初识": "爸爸", "熟了": "爸爸～", "很熟": "爸爸～", "最熟": "爸爸爸爸"}


def path_of(uid):
    return os.path.join(paths.USERS_DIR, uid, "familiarity.json")


def load(uid):
    d = paths.load_json(path_of(uid), None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("reviews", 0)
    d.setdefault("last_day", "")
    d.setdefault("tier", 1)
    return d


def save(uid, d):
    paths.save_json(path_of(uid), d)


def review(uid, now=None):
    """一天最多涨一次；同一天聊十次也只算一次。"""
    now = now or time.time()
    d = load(uid)
    today = dt.date.fromtimestamp(now).isoformat()
    if d.get("last_day") == today:
        return d
    d["reviews"] = int(d.get("reviews", 0)) + 1
    d["last_day"] = today

    # 滞回：升级看 TIERS，降级看 EXIT（一般不会降）
    cur = int(d.get("tier", 1))
    if cur + 1 < len(TIERS) and d["reviews"] >= TIERS[cur + 1][1]:
        cur += 1
    d["tier"] = cur
    d["updated"] = now
    save(uid, d)
    return d


def tier(uid):
    d = load(uid)
    name = TIERS[min(int(d.get("tier", 1)), len(TIERS) - 1)][0]
    return {"name": name, "index": int(d.get("tier", 1)),
            "reviews": int(d.get("reviews", 0)),
            "address": ADDRESS.get(name, "爸爸")}


def coquette_factor(uid):
    """越熟越敢撒娇（上限 +24%）。"""
    return 1.0 + 0.08 * int(tier(uid)["index"])


if __name__ == "__main__":
    import json
    import people
    print(json.dumps(tier(people.current()), ensure_ascii=False, indent=1))
