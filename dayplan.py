#!/usr/bin/env python3
"""小汐的一天 — 每天一份"今日计划"，当天的话都围着它说。

没有这个之前，她每条主动消息都是随机抽一句，上午说珊瑚礁、下午说水母、
晚上又说珊瑚礁，听着就不像同一天过下来的。

现在：早上定 3 件事（早/午/晚各一），当天所有主动消息都从这里取，
聊到"今天干嘛了"也有统一的答案，第二天自然翻篇。

  python3 dayplan.py           # 看今天的
  python3 dayplan.py --new     # 重新抽一份
"""
import datetime as dt
import os
import random
import sys
import time

import paths
import people

MORNING = [
    "我去珊瑚礁边找小丑鱼了", "我浮到水面晒了会儿太阳", "我把贝壳一个个翻过来数",
    "我去海草床里打了个滚", "我追着一群沙丁鱼跑了一圈", "我趴在石头上听远处轮船的声音",
    "我去看鲸落那边新长出来的东西",
]
NOON = [
    "我找了块暖一点的沙地趴着", "我跟水母姐姐飘了一下午", "我在海底捡了块亮晶晶的石头",
    "我躲在礁石缝里看鱼群搬家", "我跟着一群海龟游了一段", "我把自己裹进海草里睡了个午觉",
    "我在沉船那边转了一圈",
]
EVENING = [
    "我浮上来看了会儿日落", "我听见海面上有人在唱歌", "我把白天捡的石头摆成一排",
    "我在水面上看星星", "我陪着月亮待了一会儿", "我给一条迷路的小鱼指了路",
    "我在暗一点的水里看会发光的小东西",
]

SLOT_OF_HOUR = [(5, 11, "早"), (11, 17, "午"), (17, 23, "晚")]


def _path(uid):
    return people.path(uid, "dayplan.json")


def load(uid):
    d = paths.load_json(_path(uid), None)
    if not isinstance(d, dict):
        d = {}
    return d


def save(uid, d):
    paths.save_json(_path(uid), d)


def ensure(uid=None, now=None):
    """今天没有计划就抽一份（同一天不会变）。"""
    uid = uid or people.current()
    now = now or dt.datetime.now()
    today = now.strftime("%Y-%m-%d")
    d = load(uid)
    if d.get("date") == today and d.get("items"):
        return d
    d = {"date": today,
         "items": {"早": random.choice(MORNING), "午": random.choice(NOON),
                   "晚": random.choice(EVENING)},
         "done": [], "made_at": time.time()}
    save(uid, d)
    return d


def slot_now(now=None):
    now = now or dt.datetime.now()
    h = now.hour
    for a, b, name in SLOT_OF_HOUR:
        if a <= h < b:
            return name
    return "晚"


def current(uid=None, now=None):
    """现在这个时段该干什么（没做过的话）。"""
    uid = uid or people.current()
    d = ensure(uid, now)
    slot = slot_now(now)
    text = (d.get("items") or {}).get(slot)
    if not text or slot in (d.get("done") or []):
        return None
    return text


def done(uid, slot):
    d = load(uid)
    if slot not in (d.get("done") or []):
        d.setdefault("done", []).append(slot)
        save(uid, d)


def summary(uid=None, now=None):
    uid = uid or people.current()
    d = ensure(uid, now)
    return d.get("items") or {}


if __name__ == "__main__":
    uid = people.current()
    if "--new" in sys.argv:
        d = load(uid)
        d["date"] = ""          # 强迫重抽
        save(uid, d)
    print(f"今天（{ensure(uid)['date']}）她打算：")
    for k, v in summary(uid).items():
        print(f"  {k}：{v}")
    print("这个时段：", current(uid) or "（这个时段没事，或者已经做过了）")
