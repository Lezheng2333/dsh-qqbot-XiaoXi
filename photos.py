#!/usr/bin/env python3
"""小汐的相册 — 把"你发给她的图"留下来。

插件会把 QQ 图片下到 ~/.dsh-qqbot/media，但默认 24 小时就清掉；
转录里只留下一串已经不存在的路径。这个模块在清理之前把图**复制到**
users/<uid>/photos/，于是她以后还能真的再看一眼，而不是空口说"我记得"。

  python3 photos.py            # 看这个人相册里有什么
  python3 photos.py --ingest   # 立刻扫一遍（守护进程每分钟也会做）
"""
import os
import re
import shutil
import sys
import time

import paths
import people
import transcripts

IMG_RE = re.compile(r"Image:\s*(\S+)")
MAX_ITEMS = 300


def _dir(uid):
    return os.path.join(paths.USERS_DIR, uid, "photos")


def _index_path(uid):
    return os.path.join(_dir(uid), "index.json")


def load(uid):
    d = paths.load_json(_index_path(uid), None)
    if not isinstance(d, dict):
        d = {}
    d.setdefault("items", [])
    d.setdefault("last_ts", 0)
    return d


def save(uid, d):
    os.makedirs(_dir(uid), exist_ok=True)
    paths.save_json(_index_path(uid), d)


def _clean_said(text):
    """把 "\n\n[图片]" 这类残留清掉，只留他真说的话。"""
    junk = ("[图片]", "[视频]", "[文件]", "-", "\n", " ")
    for j in junk:
        text = text.replace(j, " ")
    text = " ".join(text.split())
    return text[:80]


def ingest(uid=None, msgs=None):
    """把新消息里的图片复制进相册（原图没了就只记一条"过期"）。"""
    uid = uid or people.current()
    msgs = msgs if msgs is not None else transcripts.user_messages(uid=uid)
    if not msgs:
        return []
    d = load(uid)
    known = {it.get("src") for it in d["items"]}
    last = float(d.get("last_ts") or 0)
    added = []
    for m in msgs:
        if m["ts"] <= last:
            continue
        for src in IMG_RE.findall(m.get("text") or ""):
            if src in known:
                continue
            known.add(src)
            ext = os.path.splitext(src)[1].lower() or ".jpg"
            name = f"{int(m['ts'])}_{os.path.basename(src)[-12:]}"
            if not name.endswith(ext):
                name += ext
            dst = os.path.join(_dir(uid), name)
            ok = False
            try:
                if os.path.exists(src):
                    os.makedirs(_dir(uid), exist_ok=True)
                    shutil.copy2(src, dst)
                    ok = True
            except Exception:  # noqa: BLE001
                ok = False
            d["items"].append({
                "src": src,
                "file": name if ok else "",
                "at": m["ts"],
                "gone": not ok,
                "said": _clean_said((m.get("text") or "").replace(f"Image: {src}", "")),
            })
            if ok:
                added.append(name)
    if msgs:
        d["last_ts"] = msgs[-1]["ts"]
    d["items"] = d["items"][-MAX_ITEMS:]
    save(uid, d)
    return added


def recent(uid, n=4):
    """最近几张还在的图（给 recall 用）。"""
    out = []
    for it in reversed(load(uid)["items"]):
        if len(out) >= n:
            break
        if not it.get("file"):
            continue
        p = os.path.join(_dir(uid), it["file"])
        if os.path.exists(p):
            out.append({**it, "path": p})
    return out


def stats(uid):
    d = load(uid)
    alive = [x for x in d["items"] if x.get("file")]
    return {"总数": len(d["items"]), "还在": len(alive),
            "过期": len(d["items"]) - len(alive), "目录": _dir(uid)}


if __name__ == "__main__":
    uid = people.current()
    if "--ingest" in sys.argv:
        got = ingest(uid)
        print(f"新收 {len(got)} 张")
    print(stats(uid))
    for it in recent(uid, 8):
        when = time.strftime("%m-%d %H:%M", time.localtime(it["at"]))
        print(f"  {when}  {it['path']}")
        if it.get("said"):
            print(f"          他说：{it['said']}")
