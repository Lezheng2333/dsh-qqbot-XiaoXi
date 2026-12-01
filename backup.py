#!/usr/bin/env python3
"""备份她的记忆 — users/ 是唯一不可再生的东西。

每天打包一份到 backup/daily/users-YYYY-MM-DD.tar.gz，只留最近 7 天。
备份目录在 .gitignore 里，不会进仓库（里面有别人的隐私）。

  python3 backup.py            # 今天没备份就备一份
  python3 backup.py --force    # 强制重备
  python3 backup.py --list     # 看已有备份
"""
import os
import shutil
import sys
import tarfile
import time

import paths

KEEP = 7


def _dir():
    return os.path.join(paths.CORE, "backup", "daily")


def daily(force=False):
    """备份一次；成功返回路径，跳过返回 None。"""
    src = paths.USERS_DIR
    if not os.path.isdir(src):
        return None
    os.makedirs(_dir(), exist_ok=True)
    name = f"users-{time.strftime('%Y-%m-%d')}.tar.gz"
    out = os.path.join(_dir(), name)
    if os.path.exists(out) and not force:
        return None
    tmp = out + ".tmp"
    with tarfile.open(tmp, "w:gz") as tf:
        tf.add(src, arcname="users")
    os.replace(tmp, out)
    prune()
    return out


def prune(keep=KEEP):
    files = sorted(f for f in os.listdir(_dir()) if f.startswith("users-"))
    for f in files[:-keep]:
        try:
            os.remove(os.path.join(_dir(), f))
        except OSError:
            pass


def listing():
    d = _dir()
    if not os.path.isdir(d):
        return []
    return [(f, os.path.getsize(os.path.join(d, f))) for f in sorted(os.listdir(d))]


if __name__ == "__main__":
    if "--list" in sys.argv:
        rows = listing()
        print(f"{len(rows)} 份备份（{_dir()}）")
        for f, size in rows:
            print(f"  {f}  {size / 1024:.0f}K")
    else:
        got = daily(force="--force" in sys.argv)
        if got:
            print("已备份:", got, f"{os.path.getsize(got) / 1024:.0f}K")
        else:
            print("今天已经备份过（--force 可强制重备）")
