# 目录说明

> 这个文件夹是她的全部。代码保持**扁平**（根目录一层 .py），因为入口脚本要在任何路径下
> 都能 `import memory` —— 搬家/换电脑时不用改 import。数据按用途分目录。

```
dsh-qqbot XiaoXi/
├── README.md              总说明（能力、命令、搬家）
├── config.json            运行参数（不含密钥）
├── .gitignore             隐私边界：users/ media/ logs/ state/ 不进仓库
│
├── daemon.py              ★ 守护进程入口（launchd 指向它）
├── bootstrap.py           装机/搬家：依赖检查、人设注入、plist、兼容桥
├── apply_persona.py       把 persona/*.md 同步进 DSH profile（带备份+回读校验）
├── selftest.py            全链路自测（隔离目录、假发送）
│
├── paths.py               所有路径的唯一来源（无写死绝对路径）
├── store.py               JSON 原子读写 / 日志轮转 / 心跳
├── push.py                QQ v2 接口（文字/图片/语音/输入中，含重试与 token 缓存）
│
├── messages.py            话术素材库（按时段/心情/话题/天气，带去重）
├── mood.py                心情状态机（5 种，半衰 + 惯性）
├── topic.py               当前话题（词表 + 最近一句锚点）
├── journal.py             每日日记（跨天记忆）
├── memory.py              长期记忆 v2（重要度/事实键/淡忘曲线/注入预算）
├── facts.py               事实兜底抽取（生日/MBTI/学校/工作/喜好）
├── familiarity.py         熟悉度（只影响称呼与撒娇额度）
├── life.py                怕干/安静模式/海里的一天
├── engagement.py          回复率与主动性系数
├── people.py              用户分区、认人、跨区画像
├── notes.py               她的"小本子"（主动消息记录 + recall 正文）
├── transcripts.py         读 QQ 会话转录（多会话、按人归属）
├── rhythm.py              打字节奏（3.2 字/秒、走神、气泡间隔）
├── world.py               天气 / 节气 / 节日
├── surface.py             "海面信号"：B站热门（免登录）+ 安全过滤
├── photos.py              她的相册（把收到的图从 24h 临时目录救出来）
├── dayplan.py             今日计划（早/午/晚各一件事，当天统一口径）
├── backup.py              每日备份 users/（留 7 天）
├── tuning.py              自调参白名单（7 个旋钮，上下限+步长+日志）
├── reflect.py             每日自省：指标 → 规则 → 小步调参 → learning-*.md
├── stickers.py            鲸鱼娘贴纸池（pick/fetch/curate）
├── tts.py                 语音（按心情换声线，失败回退 say）
├── compose.py             自制表情卡（已退役，留作工具）
├── siblings.py            同一 QQ 里其他机器人的记录（已停用，留档）
├── recall.py              聊天里的"回忆"（她要跑的命令行）
│
├── persona/
│   ├── bible.md           角色一致性圣经（外形/口癖/动作/禁用词）
│   ├── direct.md          私聊人设真身（{CORE} 占位符）
│   └── group.md           群聊人设
├── docs/
│   ├── STRUCTURE.md       本文件
│   └── whale_pool.png     表情池总览（本地，不进仓库）
├── users/                 ★ 按 QQ 用户分区（隐私，不进仓库）
│   └── <openid>/{memory,life,mood,notes,engagement,state,profile...}
├── library/
│   ├── whale/             ★ 唯一可发贴纸池（index.json 带情绪+词）
│   ├── candidate/         待审新图（不会自动发）
│   └── trash/             审图时的临时归档（平时为空）
├── state/                 运行时状态（心跳、天气缓存、去重、tts 缓存）
├── logs/                  daemon.log（自动轮转）+ 语音样本
├── backup/                旧代码/旧配置归档（code-v2-*、legacy-state/、plist/）
├── workspace/             旧工作区（兼容桥指向这里，可空）
└── media/                 QQ 附件缓存（bootstrap 会重建）
```

## 一次对话怎么流动

```
QQ 消息 → DSH 插件 → agent（人设 + recall.py）→ 回复发回 QQ
                         ↓ 写到 users/<uid>/
                    memory / notes / topic / journal

每分钟：daemon.py
  ├─ 读转录入 life/topic/journal/facts（谁说话、聊什么、他干了啥）
  ├─ 算该不该冒泡（额度、间隔、安静模式、心情、熟悉度）
  ├─ messages.compose 攒话 → stickers.pick 配图 → tts.speak 配语音
  └─ push 发送（带打字节奏）→ 记 notes / engagement
```

## 常用入口

```bash
python3 bootstrap.py            # 装机/搬家
python3 daemon.py --status      # 状态
python3 daemon.py --preview     # 预演（不发）
python3 selftest.py             # 自测
python3 recall.py               # 她的小本子
```
