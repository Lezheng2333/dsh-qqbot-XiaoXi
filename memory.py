#!/usr/bin/env python3
"""小汐的记性 — 按人分区，会淡忘、会纠错、会有重点。

和上一版的区别（参考社区的"淡忘曲线"做法）：
· 每条记忆有重要度（1 小事 / 2 常事 / 3 大事）和事实键（同一个键只留最新）；
· 会随时间淡：A = 0.5^(天数 / 半衰期)，小事 30 天、常事 90 天、大事永不淡；
· 被重新提到的事实会"重新锚定"（at 更新），越聊越牢；
· 纠错不删：旧条目标 superseded_by，可回溯；
· 每次注入有预算：≤6 条 / ≤600 字，15 轮内不重复提同一条。

  python3 memory.py list
  python3 memory.py add "生日是 2002-03-24" --importance 3 --key 生日
  python3 memory.py recall            # 看这一轮会提到哪些
"""
import datetime as dt
import json
import os
import sys
import time

import paths
import people

VERSION = 2
HALF_LIFE = {1: 30.0, 2: 90.0, 3: None}   # 天；None = 永不淡
MIN_ACTIVATION = 0.5                      # 低于这个值就不再主动提
RECALL_MAX = 6
RECALL_CHARS = 600
DEDUP_TURNS = 15


def path_of(uid=None):
    uid = uid or people.current()
    return people.path(uid, "memory.json")


def _now():
    return time.time()


def _new_id():
    return f"{int(time.time() * 1000):x}{os.urandom(2).hex()}"


def _migrate(d):
    """v1（只有 facts 字符串数组）→ v2（带重要度/键/时间）。"""
    if d.get("version") == VERSION and isinstance(d.get("items"), list):
        return d
    items = []
    for text in d.get("facts") or []:
        items.append({"id": _new_id(), "text": text, "at": _now(), "kind": "fact",
                      "importance": 3, "key": None, "superseded_by": None,
                      "last_hit": 0, "hits": 1})
    d["items"] = items
    d["version"] = VERSION
    d.setdefault("quotes", [])
    d.setdefault("injected", {})
    d["facts"] = [i["text"] for i in items]      # 兼容旧读法
    return d


def load(uid=None):
    d = paths.load_json(path_of(uid), None)
    if not isinstance(d, dict):
        d = {}
    return _migrate(d)


def save(d, uid=None):
    src = path_of(uid)
    try:
        if os.path.exists(src):
            import shutil
            shutil.copy2(src, people.path(uid or people.current(), "memory.prev.json"))
    except Exception:  # noqa: BLE001
        pass
    items = d.get("items") or []
    d["facts"] = [i["text"] for i in items if not i.get("superseded_by")]
    paths.save_json(src, d)


# ────────────────────────── 写 ──────────────────────────

def _grams(t):
    t = "".join(ch for ch in (t or "") if ch.isalnum())
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _similar(a, b):
    ga, gb = _grams(a), _grams(b)
    if not ga or not gb:
        return False
    return len(ga & gb) / len(ga | gb) > 0.45


def add(fact, uid=None, importance=2, kind="fact", key=None, limit=120):
    """记一条；同键或高度相似的视为"重提"，只更新时间不新增。"""
    fact = (fact or "").strip().strip("\"'")
    if fact.startswith("「") and fact.endswith("」"):
        fact = fact[1:-1].strip()
    if not fact:
        return None
    d = load(uid)
    for it in d["items"]:
        if it.get("superseded_by"):
            continue
        same_key = key and it.get("key") == key
        if same_key or _similar(it["text"], fact):
            it["at"] = _now()
            it["hits"] = int(it.get("hits", 1)) + 1
            it["importance"] = max(int(it.get("importance", 2)), int(importance))
            if key:
                it["key"] = key
            save(d, uid)
            return None
    d["items"].append({"id": _new_id(), "text": fact, "at": _now(), "kind": kind,
                       "importance": int(importance), "key": key,
                       "superseded_by": None, "last_hit": 0, "hits": 1})
    d["items"] = d["items"][-limit:]
    save(d, uid)
    return fact


def supersede(uid, old_key, new_text, importance=3):
    """同一个事实键出了新值：旧条作废（不删），新条生效。"""
    d = load(uid)
    new = {"id": _new_id(), "text": new_text, "at": _now(), "kind": "fact",
           "importance": int(importance), "key": old_key, "superseded_by": None,
           "last_hit": 0, "hits": 1}
    for it in d["items"]:
        if it.get("key") == old_key and not it.get("superseded_by"):
            it["superseded_by"] = new["id"]
    d["items"].append(new)
    save(d, uid)
    return new["text"]


def remove(i, uid=None):
    d = load(uid)
    live = [it for it in d["items"] if not it.get("superseded_by")]
    if 0 <= i < len(live):
        gone = live[i]
        gone["superseded_by"] = "deleted"
        save(d, uid)
        return gone["text"]
    return None


# ────────────────────────── 读 ──────────────────────────

def activation(item, now=None):
    """鲜活度 0~1；大事恒为 1。"""
    half = HALF_LIFE.get(int(item.get("importance", 2)))
    if half is None:
        return 1.0
    now = now or _now()
    days = max(0.0, (now - item.get("at", now)) / 86400)
    return 0.5 ** (days / half)


def recall(uid=None, now=None, limit=RECALL_MAX, max_chars=RECALL_CHARS,
           min_activation=MIN_ACTIVATION, turn=None):
    """挑这一轮可以主动提的记忆：有鲜活度、有预算、15 轮内不重复。"""
    d = load(uid)
    now = now or _now()
    injected = d.get("injected") or {}
    turn = turn if turn is not None else len(people_turns(uid))
    out, total = [], 0
    live = [it for it in d["items"] if not it.get("superseded_by")]
    live.sort(key=lambda it: (activation(it, now) * (1 + 0.15 * int(it.get("importance", 2))),
                              it.get("at", 0)), reverse=True)
    for it in live:
        a = activation(it, now)
        if a < min_activation:
            continue
        delta = turn - int(injected.get(it["id"], -999))
        if 0 < delta < DEDUP_TURNS:      # 只压"前面几轮提过"，同一轮重复调用照常给
            continue
        text = it["text"]
        if total + len(text) > max_chars:
            break
        out.append(it)
        total += len(text)
        if len(out) >= limit:
            break
    # 记下"这一轮注入过"
    for it in out:
        injected[it["id"]] = turn
    d["injected"] = dict(list(injected.items())[-80:])
    d["last_recall_at"] = now
    try:
        paths.save_json(path_of(uid), d)
    except Exception:  # noqa: BLE001
        pass
    return [{"id": it["id"], "text": it["text"], "importance": it.get("importance", 2)}
            for it in out]


def people_turns(uid=None):
    """用于"15 轮内不重复"的轮次计数（用户消息条数）。"""
    try:
        import transcripts
        return transcripts.user_messages(uid=uid)
    except Exception:  # noqa: BLE001
        return []


def facts(uid=None, n=None):
    """兼容旧读法：还在生效的事实列表（新的在前）。"""
    live = [it for it in load(uid)["items"] if not it.get("superseded_by")]
    texts = [it["text"] for it in live]
    return texts[-n:] if n else texts


def quotes(uid=None, n=None):
    q = load(uid).get("quotes") or []
    return q[-n:] if n else q


# ────────────────────────── 命令行 ──────────────────────────

if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    uid = None
    if "--user" in sys.argv:
        i = sys.argv.index("--user")
        uid = people.resolve(sys.argv[i + 1]) if i + 1 < len(sys.argv) else None
    uid = uid or people.current()
    name = (people.get(uid) or {}).get("name") or uid
    imp = 2
    if "--importance" in sys.argv:
        i = sys.argv.index("--importance")
        imp = int(sys.argv[i + 1]) if i + 1 < len(sys.argv) else 2
    key = None
    if "--key" in sys.argv:
        i = sys.argv.index("--key")
        key = sys.argv[i + 1] if i + 1 < len(sys.argv) else None
    cmd = args[0] if args else "list"

    if cmd == "add" and len(args) > 1:
        got = add(args[1], uid, importance=imp, key=key)
        print(f"记到 {name} 名下（重要度 {imp}）: {got}" if got else "已存在，更新时间")
    elif cmd == "remove" and len(args) > 1:
        gone = remove(int(args[1]) - 1, uid)
        print("忘掉:", gone) if gone else print("没有这条")
    elif cmd == "recall":
        for it in recall(uid):
            print(f"[{it['importance']}] {it['text']}")
    else:
        d = load(uid)
        print(f"# {name} 的事（重要度 / 鲜活度）")
        for i, it in enumerate([x for x in d["items"] if not x.get("superseded_by")], 1):
            print(f"{i}. [{it.get('importance', 2)}] {activation(it):.2f} {it['text']}")
