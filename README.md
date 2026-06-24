# email-triage · 多邮箱 AI 邮件管家

一个**本地优先**的多邮箱邮件整理 skill，给 [Claude Code](https://claude.com/claude-code) 和 Codex 用。

把你所有 IMAP 邮箱（Gmail、Zoho、QQ、163、自定义域名…）接进来，它会自动：

- 📥 **抓取**所有账号的未读（或过去 *N* 小时）邮件
- 🧠 **智能分类**——要你处理 / 值得一看 / 自己触发的提醒 / 营销垃圾——每封一句话摘要
- 📝 **汇成一份 Markdown 日报**（落 Obsidian 或任何笔记软件都行）
- ✅ 可选**把整理过的邮件标为已读**
- ✍️ **起草回复**给你确认后，通过 SMTP **发送**

聪明的活（读、总结、判断轻重）交给 AI；脏活累活（IMAP/SMTP 收发）交给一个小 Python 脚本。**密码全程存在 macOS 钥匙串里**——不进任何文件、不进对话。

```
                ┌─────────────── scripts/mailbox.py（只管 I/O）───────────────┐
   邮箱 ──────▶ │ fetch（只读）─▶ mark-read（读写）─▶ send（SMTP 发送）      │
                └─────────────────────────────┬───────────────────────────────┘
                                              │ JSON
                                              ▼
                         Claude Code / Codex  =  分类 + 写日报
                                              │
                                              ▼
                           <digest_dir>/<年-月>/email-digest-<日期>.md
```

## 环境要求

- **macOS**（用钥匙串存凭据）
- **Claude Code** 或 **Codex** CLI，已登录
- **Python 3**（仅标准库；只有用代理时才需要 `PySocks`）
- 每个邮箱的**应用专用密码 / 授权码**（不是登录主密码）

## 安装

### 1. 克隆并装成 skill

```bash
git clone https://github.com/huifeideyu-1121/email-triage.git ~/Projects/email-triage

# 让 Claude Code（和 Codex）能发现它：
mkdir -p ~/.claude/skills ~/.agents/skills
ln -s ~/Projects/email-triage ~/.claude/skills/email-triage
ln -s ~/Projects/email-triage ~/.agents/skills/email-triage   # Codex（可选）
```

### 2. 让 AI 带你配置（推荐）✨

装好后，**直接对 Claude Code 说一句「整理邮件」**。当它发现你还没配置时，会**自动进入新手引导**：

1. 问你要接哪几个邮箱
2. 自动识别各家的 IMAP/SMTP 服务器
3. 一步步教你拿到每个邮箱的应用专用密码，并给你存进钥匙串的命令
4. 帮你写好 `config.json`，跑一次连通性体检
5. 问你要不要顺手把每日定时也设上

不想用引导、想手动配的话，看下面 ⬇️

### 3.（备选）手动配置

**存密码到钥匙串**（每个账号跑一次，会提示输入、隐藏不显示）：

```bash
security add-generic-password -s "email-imap" -a "you@gmail.com" -U -w
```

> **怎么拿应用专用密码**
> - **Gmail**：先开两步验证，再到 <https://myaccount.google.com/apppasswords> 生成 App Password。
> - **Zoho / 多数自定义域名邮箱**：账户 → 安全 → 应用专用密码。
> - **QQ / 163**：设置 → 开启 IMAP/SMTP → 短信验证后生成「授权码」。

**填配置**：

```bash
cp config.example.json config.json   # config.json 已被 gitignore
```

编辑 `config.json`：列出每个 `email` 及其 `imap`/`smtp` 服务器，设好 `digest_dir`、`auto_mark_read`。
如果你的网络需要走 SOCKS 代理才能连邮箱，设 `"proxy": {"host":"127.0.0.1","port":7890}` 并 `pip install PySocks`。

### 4. 测试

```bash
python3 scripts/mailbox.py healthcheck   # 逐个登录，报未读数
python3 scripts/mailbox.py smtp-test     # 只测 SMTP 登录，不发邮件
```

### 5.（可选）设置每日定时日报

编辑 `launchd/com.example.email-triage.plist`（替换 `YOUR_USERNAME`、改时间），然后：

```bash
cp launchd/com.example.email-triage.plist ~/Library/LaunchAgents/
launchctl load -w ~/Library/LaunchAgents/com.example.email-triage.plist
launchctl start com.example.email-triage   # 立即跑一次测试
```

定时任务通过 **Claude Code 无头模式**生成日报，所以跑的是你的 **Claude 订阅额度**、不花 API 钱。注意：定时那一刻机器要醒着。

## 使用

- **随时手动**：跟 Claude Code / Codex 说「整理邮件」「有没有要紧的邮件」
- **每日自动**：日报每天自动出现在 `<digest_dir>/<年-月>/`
- **回复**：说「回复 X 那封邮件」→ AI 起草 → 你确认 → 自动发送

也可以直接调引擎：

```bash
python3 scripts/mailbox.py fetch --since-hours 24   # 过去 24 小时的 JSON
python3 scripts/mailbox.py mark-read                # 把上次抓取的标已读
python3 scripts/mailbox.py send --spec reply.json   # 发送起草好的回复
```

## 安全与隐私

- 密码只存在 **macOS 钥匙串**，脚本按需读取、从不打印。
- `config.json`、`state/`（抓取的邮件 + 日志）已 **gitignore**——你的数据不出本机。
- `fetch` 是 **只读**（IMAP `EXAMINE`）：读邮件出日报**不会**把它标已读。
- 发信**永远**是一个明确的、需你确认的步骤——绝不自动发。

## 局限

- 仅 macOS（依赖钥匙串）。Linux 需换个密钥存储方案。
- 定时跑需要机器醒着、Claude Code 已登录。
- 需要应用专用密码（账号得支持 IMAP + 应用密码/授权码）。

## 关于作者

本项目由 **AI与鱼** 开发维护（[@huifeideyu-1121](https://github.com/huifeideyu-1121)）——一个全程用 AI 做独立站创业的博主。

互联网运营 / 产品出身，这两年用 AI 的方式运营过三家独立站、主攻欧美市场，专注把独立站的**每一个环节**用 agent 提效。这个 `email-triage` 其实就是我在搭的「**独立站数字员工体系**」里的一块——用 Codex / Claude Code 把选品、竞品、素材、上品、**email**、广告、周报这些活交给数字员工干，附我做好的 skill 包，也教你改和自建。

- ⭐ 觉得有用，欢迎给个 **Star** 支持一下
- 📮 公众号 / 短视频：搜 **「AI与鱼」**（成体系的内容在公众号，更深）
- 🌐 个人网站：**[yuaigo.com](https://yuaigo.com)** —— AI 赋能独立站，提效每一个环节

> 想用 AI agent 给独立站全流程提效、或对「独立站数字员工体系」课程感兴趣，欢迎来 **AI与鱼** 一起玩 🐟

## License

[MIT](./LICENSE) © 2026 huifeideyu-1121
