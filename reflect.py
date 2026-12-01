#!/usr/bin/env python3
"""小汐的自省 — 每天看一眼昨天过得怎么样，然后只调 1~2 个旋钮。

不是让模型"悟"，是**固定的几条规则**（可预测、可解释、可回滚）：

  回复率低、他话少     → 间隔系数调大（收着点）
  回复率高、他话多     → 间隔系数调小（可以多聊）
  我的句子太长         → 单条字数上限调小
  表情发得多、没人接   → 发图概率调小
  连着三天没回         → 安静模式提前
  他主动找我多         → 每日上限 +1

每条结论、每次调参都写进 users/<uid>/journal/learning-YYYY-MM-DD.md，
调参本身走 tuning.py（白名单+上下限+单日最多 2 处）。

  python3 reflect.py            # 复盘昨天（会真的调参）
  python3 reflect.py --dry-run  # 只看结论，不改
  python3 reflect.py --days 3   # 看最近三天
"""
import datetime as dt
import json
import os
import sys
import time

import engagement
import paths
import people
import tuning
import transcripts

MAX_CHANGES_PER_DAY = 2


def _today(now=None):
    now = now or time.time()
    return dt.date.fromtimestamp(now)


def _msgs_between(msgs, start, end):
    return [m for m in msgs if start <= m["ts"] < end]


def metrics(uid, day=None):
    """某一天的她 vs 他。"""
    day = day or (_today() - dt.timedelta(days=1))
    start = dt.datetime.combine(day, dt.time(0, 0)).timestamp()
    end = start + 86400
    him = _msgs_between(transcripts.user_messages(uid=uid), start, end)
    her = _msgs_between(transcripts.assistant_messages(uid=uid), start, end)
    eng = engagement.load(uid)
    sends = [s for s in (eng.get("sends") or []) if start <= (s.get("ts") or 0) < end]
    replies = [s for s in sends if s.get("replied")]
    lens = [len(m["text"]) for m in her if m.get("text")]
    qs = [1 for m in her if any(c in (m.get("text") or "") for c in "？?")]
    st = paths.load_json(os.path.join(paths.STATE_DIR, "sticker_day.json"), {}) or {}
    return {
        "day": day.isoformat(),
        "他说话": len(him),
        "我说话": len(her),
        "我主动": len(sends),
        "被回": len(replies),
        "回复率": round(len(replies) / len(sends), 2) if sends else None,
        "平均字数": round(sum(lens) / len(lens)) if lens else 0,
        "问句占比": round(len(qs) / len(her), 2) if her else 0,
        "表情": st.get("n", 0) if st.get("day") == day.isoformat() else 0,
        "连未回": eng.get("ignored_streak", 0),
    }


def baseline(uid, days=7):
    """最近 N 天的均值，用来判断"今天是不是异常"。"""
    rows = []
    for i in range(1, days + 1):
        m = metrics(uid, _today() - dt.timedelta(days=i))
        if m["他说话"] or m["我主动"]:
            rows.append(m)
    if not rows:
        return {}
    def avg(k):
        xs = [r[k] for r in rows if isinstance(r.get(k), (int, float))]
        return round(sum(xs) / len(xs), 2) if xs else 0
    return {"天数": len(rows), "回复率": avg("回复率"), "平均字数": avg("平均字数"),
            "问句占比": avg("问句占比"), "我主动": avg("我主动"), "他说话": avg("他说话")}


def rules(uid, m, b):
    """(旋钮, 步长, 理由) 的候选，按重要性排。"""
    out = []
    rate = m["回复率"]
    quiet = int(tuning.overrides(uid).get("quiet_after_hours", 72))

    if m["连未回"] >= 3 and quiet > 36:
        out.append(("quiet_after_hours", -12, f"连着 {m['连未回']} 次没被回，早点安静下来"))
    if rate is not None and rate < 0.3 and m["他说话"] <= 2:
        out.append(("gap_mult", +0.15, f"回复率只有 {rate}，我是不是太吵了"))
    if rate is not None and rate > 0.6 and m["他说话"] >= 4:
        out.append(("gap_mult", -0.15, f"回复率 {rate}，他愿意聊，可以多找他说"))
    if m["平均字数"] > 80:
        out.append(("max_chars", -10, f"我平均 {m['平均字数']} 字，太长了"))
    if m["表情"] >= 5 and (rate is None or rate < 0.4):
        out.append(("sticker_prob", -0.06, "发了一堆图，没人接"))
    if m["他说话"] >= 8 and rate is not None and rate > 0.5:
        out.append(("daily_max", +1, f"他昨天说了 {m['他说话']} 句，可以多发一条"))
    if b and b.get("回复率") is not None and rate is not None:
        if rate < b["回复率"] - 0.2:
            out.append(("gap_mult", +0.15, f"比最近均值 {b['回复率']} 掉太多"))
    return out


def run(uid=None, dry=False, days=1):
    uid = uid or people.current()
    name = (people.get(uid) or {}).get("name") or uid
    today = _today()
    lines, applied = [], []

    for i in range(days, 0, -1):
        day = today - dt.timedelta(days=i)
        m = metrics(uid, day)
        m["uid"] = uid
        b = baseline(uid)
        cand = rules(uid, m, b)
        lines.append(f"## {day.isoformat()}")
        lines.append(f"- 他 {m['他说话']} 句 / 我 {m['我说话']} 句（主动 {m['我主动']}，被回 {m['被回']}，"
                     f"回复率 {m['回复率'] if m['回复率'] is not None else '—'}）")
        lines.append(f"- 平均 {m['平均字数']} 字，问句 {int(m['问句占比'] * 100)}%，表情 {m['表情']} 张，"
                     f"连未回 {m['连未回']}")
        if b:
            lines.append(f"- 最近 {b['天数']} 天均值：回复率 {b['回复率']}，平均 {b['平均字数']} 字")
        if not cand:
            lines.append("- 结论：没什么要改的，保持")
        changed = 0
        for knob, delta, why in cand:
            if changed >= MAX_CHANGES_PER_DAY:
                break
            if dry:
                lines.append(f"- 想做：{knob} {delta:+g}（{why}）")
                changed += 1
                continue
            got = tuning.nudge(uid, knob, delta, why)
            if got:
                lines.append(f"- 调了：{knob} {got[0]} → {got[1]}（{why}）")
                applied.append((knob, got, why))
                changed += 1
        lines.append("")

    head = f"# {name} 的自省 {today.isoformat()}\n"
    body = head + "\n".join(lines)
    if not dry:
        d = os.path.join(paths.USERS_DIR, uid, "journal")
        os.makedirs(d, exist_ok=True)
        p = os.path.join(d, f"learning-{today.isoformat()}.md")
        paths.save_file(p, body.encode("utf-8"))
    print(body)
    if applied:
        print("本次生效：", ", ".join(f"{k}→{g[1]}" for k, g, _ in applied))
    return {"applied": applied, "text": body}


if __name__ == "__main__":
    run(dry="--dry-run" in sys.argv,
        days=int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 1)
