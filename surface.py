#!/usr/bin/env python3
"""小汐的"海面信号" — 她在海底也能听见海面上的热闹。

用 B 站公开接口（不需要登录）取热门，过滤掉不适合她说的内容，
一天最多用一次，变成一句"海面上在传：…"。

人设解释：她住海里，海面就是"外面的世界"；所以她说的是"听见海面上在传"，
而不是"我刷了 B 站"。

  python3 surface.py          # 看今天能说什么
  python3 surface.py --fresh  # 强制刷新
"""
import json
import os
import random
import re
import time
import urllib.request

import paths
import store

CACHE = os.path.join(paths.STATE_DIR, "surface.json")
USED = os.path.join(paths.STATE_DIR, "surface_used.json")
URL = "https://api.bilibili.com/x/web-interface/popular?ps=30&pn=1"
TTL = 6 * 3600
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# 不想让她说的话题
BLOCK = ("血", "杀", "死", "裸", "色", "涩", "政治", "自杀", "暴力", "恐怖",
         "枪", "毒", "赌", "擦边", "刑", "尸", "地狱", "下架", "举报", "塌房")
# 更希望她"听见"的区
PREFER = ("动物", "科技", "数码", "美食", "生活", "音乐", "舞蹈", "影视", "纪录片",
          "单机游戏", "手机游戏", "搞笑", "鬼畜", "手工", "绘画")


def _fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": UA,
                                               "Referer": "https://www.bilibili.com/"})
    with urllib.request.urlopen(req, timeout=12) as r:
        d = json.loads(r.read().decode())
    items = ((d.get("data") or {}).get("list") or [])
    out = []
    for it in items:
        title = re.sub(r"\s+", " ", (it.get("title") or "")).strip()
        tname = it.get("tname") or ""
        if not (6 <= len(title) <= 40):
            continue
        if any(b in title for b in BLOCK):
            continue
        out.append({"title": title[:30], "tname": tname, "url": it.get("short_link_v2") or ""})
    return out


def snapshot(force=False):
    """今天能说的海面消息（缓存 6 小时）。"""
    cache = paths.load_json(CACHE, {}) or {}
    if not force and cache.get("items") and time.time() - cache.get("at", 0) < TTL:
        return cache["items"]
    try:
        items = _fetch()
    except Exception as e:  # noqa: BLE001
        if cache.get("items"):
            return cache["items"]
        store.log(f"海面信号拉取失败: {type(e).__name__}: {e}")
        return []
    good = [x for x in items if x["tname"] in PREFER] or items
    paths.save_json(CACHE, {"items": good, "at": time.time()})
    return good


def today_pick(force=False):
    """一天最多一条；挑一条她最可能感兴趣的。"""
    d = paths.load_json(USED, {}) or {}
    today = time.strftime("%Y-%m-%d")
    if not force and d.get("day") == today:
        return None
    items = snapshot(force=force)
    if not items:
        return None
    return random.choice(items[:20])


def mark_used():
    today = time.strftime("%Y-%m-%d")
    paths.save_json(USED, {"day": today, "at": time.time()})


if __name__ == "__main__":
    items = snapshot(force="--fresh" in os.sys.argv)
    print(f"候选 {len(items)} 条")
    for it in items[:10]:
        print(f"  [{it['tname']}] {it['title']}")
    pick = today_pick()
    print("今天会说:", pick["title"] if pick else "（今天已经说过或没拉到）")
