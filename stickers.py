#!/usr/bin/env python3
"""小汐的表情包 — 只发"鲸鱼娘"系可爱图，别的材料一张都不发。

规则（爸爸定的）：
· 只许发鲸鱼 / 鲸鱼娘 / 小鲸鱼这类可爱图；
· 网上现抓的"暴走漫画/沙雕表情"一律不要——那些看着像猥琐大汉；
· 新图先落到 candidate/，人工（或 AI）看过、确认可爱，才 promote 进 whale/。

所以这个模块分两侧：
  发送侧 pick()  只从 library/whale/ 里挑（index.json 带情绪标签）
  采集侧 fetch()  用"鲸鱼娘"关键词搜图，只落 candidate/，绝不自动发

  python3 stickers.py pick 撒娇          # 挑一张（发给 QQ 用）
  python3 stickers.py stats             # 图库统计
  python3 stickers.py sheet             # 生成审图拼图 library/whale_sheet.png
  python3 stickers.py add <图> <情绪>    # 把审过的图正式加进池子
  python3 stickers.py fetch 5           # 抓 5 张候选（只进 candidate/）
  python3 stickers.py search 鲸鱼娘      # 只打印搜到的图片链接
"""
import hashlib
import io
import json
import os
import random
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request

from PIL import Image

import paths
import store

LIB = paths.LIB
WHALE = os.path.join(LIB, "whale")
CAND = os.path.join(LIB, "candidate")
TRASH = os.path.join(LIB, "trash")
INDEX = os.path.join(WHALE, "index.json")
USED = os.path.join(paths.STATE_DIR, "whale_used.json")
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

# 只用这些词搜（都是"鲸鱼娘/小鲸鱼"范畴），不许再带回暴走漫画
QUERIES = [
    "鲸鱼娘", "鲸鱼娘 表情包", "鲸鱼娘 可爱", "鲸鱼娘 插画",
    "小鲸鱼 表情包 可爱", "鲸鱼 表情包 可爱", "鲸鱼 拟人 少女",
    "くじら娘 イラスト", "whale girl cute sticker",
]

EMOTIONS = ["鲸鱼", "开心", "撒娇", "委屈", "小别扭", "困", "夸", "疑惑", "哭", "吃醋"]

# 场景 -> 触发词 + 该场景下最对味的贴纸词
SCENES = {
    "早安": {"kw": ("早", "起床", "醒了"), "labels": ("早安",)},
    "晚安": {"kw": ("晚安", "睡了", "好梦", "熬夜", "困"), "labels": ("晚安", "困了", "充电中")},
    "吃饭": {"kw": ("吃", "饭", "饿", "外卖", "宵夜", "火锅"), "labels": ("开饭啦", "干饭人", "饿了", "先吃一口")},
    "工作": {"kw": ("上班", "加班", "开工", "开会", "忙", "项目", "干活"), "labels": ("上班了", "赶工中", "开会中", "摸鱼中", "不想上班", "发工资啦")},
    "被夸": {"kw": ("厉害", "棒", "牛", "夸", "优秀"), "labels": ("点赞", "拿捏了", "得意", "偷笑", "恭喜")},
    "道歉": {"kw": ("对不起", "抱歉", "错了", "原谅"), "labels": ("对不起", "求放过")},
    "生气": {"kw": ("哼", "生气", "不理你", "讨厌", "过分"), "labels": ("生气", "不服气", "无语", "那咋了", "红温了", "绷不住了")},
    "想念": {"kw": ("想你", "想你", "好久", "见面", "抱", "贴"), "labels": ("想你了", "贴贴", "抱抱", "亲亲", "摸摸头")},
    "安慰": {"kw": ("累", "难过", "烦", "委屈", "压力", "崩"), "labels": ("别难过", "有我在", "辛苦了", "摸摸头")},
    "开心": {"kw": ("哈哈", "开心", "好耶", "太好了", "笑"), "labels": ("哈哈哈", "笑死", "好家伙", "开心", "满血复活")},
    "疑惑": {"kw": ("什么", "为什么", "怎么", "真的", "不会吧"), "labels": ("疑惑", "真的假的", "啊这", "离谱", "CPU烧了")},
    "震惊": {"kw": ("天啊", "竟然", "居然"), "labels": ("震惊", "离谱")},
    "认同": {"kw": ("好的", "行", "可以", "收到", "明白", "没问题"), "labels": ("好的", "收到", "明白", "没问题", "安排了")},
}


def scene_of(text):
    """这句属于什么场景（按关键词，取命中最早/最具体的）。"""
    if not text:
        return None
    best = None
    for name, rule in SCENES.items():
        hits = sum(1 for k in rule["kw"] if k in text)
        if hits and (best is None or hits > best[1]):
            best = (name, hits)
    return best[0] if best else None


# 贴纸上的词 -> 什么话适合配它（按语义配，不是按单字撞）
LABEL_HINTS = {
    "晚安": ["睡", "晚", "困", "熬夜", "休息"], "困了": ["困", "睡", "哈欠", "熬夜"],
    "充电中": ["累", "休息", "没电"], "让我缓缓": ["累", "缓", "歇"],
    "开饭啦": ["吃", "饭", "饿", "外卖", "午饭", "晚饭", "宵夜"],
    "干饭人": ["吃", "饭", "饿"], "先吃一口": ["吃", "饭", "尝"],
    "饿了": ["饿", "吃"], "咖啡续命": ["咖啡", "困", "加班", "续命"],
    "早安": ["早", "起床", "醒"], "上班了": ["上班", "工作", "单位", "干活"],
    "下班啦": ["下班", "回家", "走"], "摸鱼中": ["摸鱼", "闲", "偷懒"],
    "赶工中": ["忙", "赶", "加班", "工作"], "开会中": ["开会", "会议"],
    "不想上班": ["上班", "不想干", "累"], "发工资啦": ["工资", "发钱"],
    "想你了": ["想你", "想"], "贴贴": ["贴", "抱", "黏"],
    "抱抱": ["抱", "贴", "安慰"], "亲亲": ["亲", "么么"],
    "喜欢你": ["喜欢"], "摸摸头": ["摸", "头", "乖"],
    "爱你": ["爱", "喜欢"], "给你花": ["花", "送"],
    "别难过": ["难过", "不开心", "委屈", "烦", "心情不好"],
    "有我在": ["陪", "怕", "没事", "我在"],
    "辛苦了": ["辛苦", "累", "忙"], "加油": ["加油", "努力", "冲", "撑住"],
    "拜托了": ["拜托", "求", "帮我"], "谢谢": ["谢谢", "感谢"],
    "对不起": ["对不起", "抱歉", "道歉"], "好的": ["行吧", "可以", "嗯好", "好吧", "没问题"],
    "收到": ["收到", "知道啦"], "明白": ["明白", "懂了", "理解"],
    "没问题": ["没问题", "放心", "包在我"], "安排了": ["安排", "搞定", "办了"],
    "点赞": ["厉害", "棒", "赞"], "拿捏了": ["拿捏", "搞定", "小意思"],
    "得意": ["得意", "骄傲", "嘿嘿"], "偷笑": ["偷笑", "坏笑"],
    "疑惑": ["疑惑", "不懂", "什么", "为什么"], "真的假的": ["真的", "假的", "不会吧"],
    "震惊": ["震惊", "天啊", "什么"], "离谱": ["离谱", "过分"],
    "紧张": ["紧张", "怕", "担心"], "期待": ["期待", "等不及"],
    "害羞": ["害羞", "不好意思", "脸红"], "委屈": ["委屈", "难过"],
    "生气": ["生气", "哼", "讨厌"], "不服气": ["不服", "凭什么"],
    "无语": ["无语", "无语了"], "嫌弃": ["嫌弃", "恶心"],
    "那咋了": ["咋了", "怎样", "不服"], "有被冒犯": ["冒犯", "过分"],
    "你礼貌吗": ["礼貌", "过分"], "退退退": ["退", "走开", "别过来"],
    "大可不必": ["不必", "没必要"], "红温了": ["气死", "红温", "生气"],
    "绷不住了": ["绷不住", "笑死", "忍不住"], "破防了": ["破防", "难受", "哭了"],
    "麻了": ["麻了", "无奈"], "我裂开了": ["裂开", "崩了", "完了"],
    "我没事": ["没事", "还好"], "不想说话": ["不想说话", "闭嘴", "安静"],
    "静静看戏": ["看戏", "围观"], "吃瓜": ["吃瓜", "围观", "八卦"],
    "我懂你": ["懂你", "理解"], "确认眼神": ["眼神", "确认"],
    "恭喜": ["恭喜", "祝贺"], "发财啦": ["发财", "赚"], "接好运": ["好运", "运气"],
    "欧气满满": ["欧气", "运气", "抽卡"], "好运加一": ["好运"],
    "生日快乐": ["生日"], "周末快乐": ["周末"], "笑死": ["笑死", "好笑"],
    "哈哈哈": ["哈哈", "笑"], "好家伙": ["好家伙", "哇"], "救命": ["救命", "救"],
    "满血复活": ["复活", "好了", "恢复"], "撤退": ["撤", "走", "跑"],
    "在吗": ["在吗", "在不在"], "来了": ["来了", "我来了"], "等一下": ["等", "稍等"],
    "马上到": ["马上", "到"], "再见": ["再见", "拜拜"], "心累": ["心累", "累"],
    "好累": ["累", "乏"], "我太难了": ["太难", "难"], "撑了": ["撑", "饱"],
    "冻住了": ["冷", "冻"], "热化了": ["热", "晒"],
}

# 情绪 -> 池子里优先挑的标签（挑不到就随便从池子里挑一张，反正都是鲸鱼）
PREF = {
    "鲸鱼": ["鲸鱼", "开心"], "开心": ["开心", "夸", "鲸鱼"], "撒娇": ["撒娇", "鲸鱼"],
    "委屈": ["委屈", "撒娇"], "小别扭": ["小别扭", "委屈"], "困": ["困", "鲸鱼"],
    "夸": ["夸", "开心"], "疑惑": ["疑惑", "鲸鱼"], "哭": ["委屈", "撒娇"],
    "吃醋": ["小别扭", "委屈"], "生气": ["小别扭", "委屈"],
}


# ────────────────────────── 图库 ──────────────────────────

def _index():
    d = paths.load_json(INDEX, None)
    if not isinstance(d, dict):
        d = {}
    return d


def _save_index(d):
    paths.ensure_dirs()
    paths.save_json(INDEX, d)


def pool(emo=None):
    """池子里能发的图：[{path, emo}]。"""
    idx = _index()
    out = []
    for name, meta in idx.items():
        path = os.path.join(WHALE, name)
        if not os.path.exists(path):
            continue
        if emo and meta.get("emo") != emo:
            continue
        out.append({"path": path, "emo": meta.get("emo"), "name": name,
                    "label": meta.get("label")})
    return out


def _used():
    d = paths.load_json(USED, {}) or {}
    return d if isinstance(d, dict) else {}


def _mark_used(path):
    d = _used()
    d[os.path.basename(path)] = time.time()
    if len(d) > 200:
        d = dict(sorted(d.items(), key=lambda kv: kv[1])[-200:])
    paths.save_json(USED, d)


def mark_sent(path):
    if path:
        _mark_used(path)


def pick(emotion=None, text=None, scene=None, min_gap_min=240):
    """按"这句话"配贴纸：先全池按词意找，找不到再按情绪挑，最后随便一张。

    池子里每张贴纸自带一个中文词（"晚安""干饭人""害羞"），
    说"别熬太晚"就该配"晚安"，而不是"干饭人"。
    """
    used = _used()
    now = time.time()

    def fresh(cands):
        ok = [c for c in cands if (now - used.get(c["name"], 0)) > min_gap_min * 60]
        return ok or cands

    allc = pool()
    if not allc:
        return None

    # ⓪ 按场景（早上就该配"早安"，加班配"赶工中"）
    sc = scene or scene_of(text)
    if sc and sc in SCENES:
        want = set(SCENES[sc]["labels"])
        sc_cands = [c for c in allc if c.get("label") in want]
        if sc_cands:
            # 场景内部再按字面挑一次（"加班"→赶工中，"真的假的"→真的假的）
            if text:
                scored = []
                for c in sc_cands:
                    hints = LABEL_HINTS.get(c.get("label") or "", [c.get("label") or ""])
                    scored.append((max((len(k) for k in hints if k and k in text), default=0), c))
                best = max(x[0] for x in scored)
                if best > 0:
                    sc_cands = [c for s2, c in scored if s2 == best]
            chosen = random.choice(fresh(sc_cands))
            _mark_used(chosen["path"])
            return chosen

    # ① 按句意（全池）
    if text:
        scored = []
        for c in allc:
            label = c.get("label") or ""
            hints = LABEL_HINTS.get(label, [label])
            hit = max((len(k) for k in hints if k and k in text), default=0)
            scored.append((hit, c))
        best = max(s for s, _ in scored)
        if best > 0:
            chosen = random.choice(fresh([c for s, c in scored if s == best]))
            _mark_used(chosen["path"])
            return chosen

    # ② 按情绪
    for emo in (PREF.get(emotion) or [emotion] if emotion else []) + [None]:
        cands = pool(emo) if emo else allc
        if cands:
            chosen = random.choice(fresh(cands))
            _mark_used(chosen["path"])
            return chosen
    return None


def add(src, emo, convert=True):
    """把一张审过的图正式加进池子（webp 自动转 png）。"""
    if not os.path.exists(src):
        raise SystemExit(f"找不到图：{src}")
    raw = open(src, "rb").read()
    ext = os.path.splitext(src)[1].lower()
    if convert and (ext in (".webp", ".jpeg") or ext not in (".png", ".jpg", ".gif")):
        im = Image.open(io.BytesIO(raw)); im.load()
        buf = io.BytesIO(); im.convert("RGBA").save(buf, "PNG")
        raw, ext = buf.getvalue(), ".png"
    h = hashlib.sha1(raw).hexdigest()[:12]
    name = f"{emo}_{h}{ext}"
    os.makedirs(WHALE, exist_ok=True)
    paths.save_file(os.path.join(WHALE, name), raw)
    idx = _index()
    idx[name] = {"emo": emo, "added": time.time(), "src": os.path.basename(src)}
    _save_index(idx)
    return os.path.join(WHALE, name)


# ────────────────────────── 采集（只进候选） ──────────────────────────

def _get(url, referer=None, timeout=10):
    h = {"User-Agent": UA}
    if referer:
        h["Referer"] = referer
    with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=timeout) as r:
        return r.read()


def search_urls(query, count=40):
    """Bing 图片搜索，返回图片直链。"""
    u = ("https://www.bing.com/images/async?q=" + urllib.parse.quote(query)
         + f"&first=0&count={count}&mmasync=1")
    html = _get(u, referer="https://www.bing.com/images/search?q=" + urllib.parse.quote(query)
                ).decode("utf-8", "ignore")
    urls = re.findall(r'murl&quot;:&quot;(.*?)&quot;', html) or re.findall(r'"murl":"(.*?)"', html)
    return [x.replace("&amp;", "&") for x in urls]


def _looks_bad(path):
    """粗筛：太小/太扁/纯色/带大段文字的截图。"""
    try:
        size = os.path.getsize(path)
        if size < 8_000 or size > 6_000_000:
            return True
        im = Image.open(path)
        im.load()
        w, h = im.size
        if w < 140 or h < 140:
            return True
        if max(w, h) / max(1, min(w, h)) > 2.2:
            return True
        from PIL import ImageStat
        stat = ImageStat.Stat(im.convert("L").resize((48, 48)))
        if stat.stddev[0] < 8:          # 纯色/近乎纯色
            return True
        return False
    except Exception:  # noqa: BLE001
        return True


def fetch(n=10, queries=None):
    """抓候选图（不会自动发送，等审）。"""
    os.makedirs(CAND, exist_ok=True)
    seen = {f.split(".")[0] for f in os.listdir(CAND)}
    got = []
    qs = list(queries or QUERIES)
    random.shuffle(qs)
    for q in qs:
        if len(got) >= n:
            break
        try:
            urls = search_urls(q)
        except Exception:  # noqa: BLE001
            continue
        random.shuffle(urls)
        for u in urls:
            if len(got) >= n:
                break
            try:
                data = _get(u, referer="https://www.bing.com/")
            except Exception:  # noqa: BLE001
                continue
            h = hashlib.sha1(data).hexdigest()[:16]
            if h in seen:
                continue
            ext = os.path.splitext(urllib.parse.urlparse(u).path)[1].lower() or ".png"
            if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
                ext = ".png"
            tmp = os.path.join(CAND, h + ext)
            paths.save_file(tmp, data)
            if _looks_bad(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                continue
            seen.add(h)
            got.append({"path": tmp, "query": q})
    return got


def sheet(cols=6, cell=200):
    """把池子 + 候选图拼成一张审图，方便一眼看。"""
    from PIL import ImageDraw
    items = [(f"池·{c['emo']}", c["path"]) for c in pool()]
    if os.path.isdir(CAND):
        items += [("候选", os.path.join(CAND, f)) for f in sorted(os.listdir(CAND))[:60]
                  if os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp")]
    if not items:
        return None
    rows = (len(items) + cols - 1) // cols
    canvas = Image.new("RGB", (cols * cell, rows * cell), (248, 248, 248))
    d = ImageDraw.Draw(canvas)
    for i, (tag, f) in enumerate(items):
        try:
            im = Image.open(f).convert("RGBA")
            im.thumbnail((cell - 12, cell - 30))
            bg = Image.new("RGB", (cell - 12, cell - 30), (255, 255, 255))
            bg.paste(im, ((cell - 12 - im.width) // 2, (cell - 30 - im.height) // 2), im)
            x, y = (i % cols) * cell, (i // cols) * cell
            canvas.paste(bg, (x + 6, y + 24))
            d.text((x + 6, y + 6), f"{i:03d} {tag}", fill=(190, 0, 0))
        except Exception:  # noqa: BLE001
            continue
    out = os.path.join(paths.STATE_DIR, "whale_sheet.png")
    canvas.save(out)
    return out


def curate():
    """体检池子：坏图删掉、索引对齐、旧的沙雕图挪走。"""
    os.makedirs(WHALE, exist_ok=True)
    os.makedirs(TRASH, exist_ok=True)
    report = {"dropped": [], "archived": 0, "kept": 0}
    idx = _index()
    for name in list(idx):
        path = os.path.join(WHALE, name)
        if not os.path.exists(path) or _looks_bad(path):
            idx.pop(name, None)
            report["dropped"].append(name)
    _save_index(idx)
    # 池子以外、还在 library 根下的旧图（暴走漫画那种）全部归档
    for dp, _, fns in os.walk(LIB):
        if dp.startswith(WHALE) or dp.startswith(CAND) or dp.startswith(TRASH):
            continue
        for f in fns:
            if os.path.splitext(f)[1].lower() in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
                src = os.path.join(dp, f)
                try:
                    shutil.move(src, os.path.join(TRASH, f))
                    report["archived"] += 1
                except Exception:  # noqa: BLE001
                    pass
    report["kept"] = len(pool())
    return report


def stats():
    idx = _index()
    by_emo = {}
    for meta in idx.values():
        by_emo[meta.get("emo")] = by_emo.get(meta.get("emo"), 0) + 1
    return {"池子": len(idx), "分布": by_emo,
            "候选": len(os.listdir(CAND)) if os.path.isdir(CAND) else 0,
            "水位": os.path.join(WHALE, "index.json")}


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "stats"
    if cmd == "pick":
        emo = sys.argv[2] if len(sys.argv) > 2 else None
        p = pick(emo)
        print(json.dumps(p, ensure_ascii=False) if p else "None")
    elif cmd == "stats":
        print(json.dumps(stats(), ensure_ascii=False, indent=1))
    elif cmd == "sheet":
        print(sheet() or "没有图")
    elif cmd == "add" and len(sys.argv) > 3:
        print(add(sys.argv[2], sys.argv[3]))
    elif cmd == "fetch":
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
        print(json.dumps(fetch(n), ensure_ascii=False, indent=1))
    elif cmd == "search":
        q = sys.argv[2] if len(sys.argv) > 2 else "鲸鱼娘"
        for u in search_urls(q)[:20]:
            print(u)
    elif cmd == "curate":
        print(json.dumps(curate(), ensure_ascii=False, indent=1))
    else:
        raise SystemExit(__doc__)
