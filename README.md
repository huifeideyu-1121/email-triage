# email-triage

A local-first **multi-mailbox email triage** skill for [Claude Code](https://claude.com/claude-code) and Codex.

Point it at all your IMAP mailboxes (Gmail, Zoho, custom domains, QQ, 163, …) and it will:

- 📥 **fetch** unread (or the last *N* hours of) mail across every account,
- 🧠 **classify** each message — *action needed / worth a look / self-triggered alerts / marketing* — with a one-line summary,
- 📝 **write a single Markdown digest** (great for Obsidian or any notes app),
- ✅ optionally **mark the triaged mail as read**,
- ✍️ **draft replies** for your approval and **send** them over SMTP.

The AI does the smart part (reading, summarizing, deciding what matters); a small Python script does the boring IMAP/SMTP I/O. Credentials live in the **macOS Keychain** — never in any file, never in the chat.

```
                ┌─────────────── scripts/mailbox.py (I/O only) ───────────────┐
  mailboxes ──▶ │ fetch (read-only) ─▶ mark-read (read-write) ─▶ send (SMTP)  │
                └─────────────────────────────┬───────────────────────────────┘
                                              │ JSON
                                              ▼
                         Claude Code / Codex  =  classify + write digest
                                              │
                                              ▼
                           <digest_dir>/<YYYY-MM>/email-digest-<date>.md
```

## Requirements

- **macOS** (uses the Keychain for credentials)
- **Claude Code** or **Codex** CLI, logged in
- **Python 3** (standard library only; `PySocks` is needed *only* if you use a proxy)
- An **app password / app-specific password** for each mailbox (not your login password)

## Setup

### 1. Clone and install as a skill

```bash
git clone https://github.com/<you>/email-triage.git ~/Projects/email-triage

# Make it discoverable by Claude Code (and Codex):
ln -s ~/Projects/email-triage ~/.claude/skills/email-triage
ln -s ~/Projects/email-triage ~/.agents/skills/email-triage   # Codex (optional)
```

### 2. Store each mailbox's app password in the Keychain

Do **not** put passwords in any file. Run this per account (it prompts for the password, hidden):

```bash
security add-generic-password -s "email-imap" -a "you@gmail.com" -U -w
```

> **Getting an app password**
> - **Gmail**: enable 2-Step Verification, then create an *App Password* at <https://myaccount.google.com/apppasswords>.
> - **Zoho** (and many custom-domain hosts): Account → Security → *App Passwords*.
> - **QQ / 163**: Settings → enable IMAP/SMTP → generate an *authorization code* (授权码) via SMS.

### 3. Configure your accounts

```bash
cp config.example.json config.json   # config.json is gitignored
```

Edit `config.json`: list each `email` with its `imap` / `smtp` host, set `digest_dir`, and choose `auto_mark_read`. If your network needs a SOCKS proxy to reach mail servers, set `"proxy": {"host":"127.0.0.1","port":7890}` and `pip install PySocks`.

### 4. Test

```bash
python3 scripts/mailbox.py healthcheck   # logs into every account, prints unread counts
python3 scripts/mailbox.py smtp-test     # SMTP login check (sends nothing)
```

### 5. (Optional) Schedule a daily digest

Edit `launchd/com.example.email-triage.plist` (replace `YOUR_USERNAME`, set the time), then:

```bash
cp launchd/com.example.email-triage.plist ~/Library/LaunchAgents/
launchctl load -w ~/Library/LaunchAgents/com.example.email-triage.plist
launchctl start com.example.email-triage   # run once now to test
```

`run_daily.sh` invokes Claude Code headless to produce the digest, so the scheduled run uses your
Claude **subscription** rather than paid API tokens. The machine must be awake at the scheduled time.

## Usage

- **On demand** — tell Claude Code / Codex: *"triage my email"* / *"any important mail?"*
- **Scheduled** — a digest lands in `<digest_dir>/<YYYY-MM>/` every day automatically.
- **Reply** — *"reply to that email from X"* → the AI drafts → you approve → it sends.

Under the hood you can also drive the engine directly:

```bash
python3 scripts/mailbox.py fetch --since-hours 24   # JSON of the last 24h
python3 scripts/mailbox.py mark-read                # mark the last fetch as read
python3 scripts/mailbox.py send --spec reply.json   # send a drafted reply
```

## Security & privacy

- Passwords stay in the **macOS Keychain**; the script reads them on demand and never prints them.
- `config.json`, `state/` (fetched mail + logs) are **gitignored** — your data never leaves your machine.
- `fetch` is **read-only** (IMAP `EXAMINE`): reading mail to build a digest does **not** mark it read.
- Sending is **always** an explicit, confirmed step — nothing is sent automatically.

## Limitations

- macOS only (Keychain dependency). Linux support would need a different secret store.
- The scheduled run needs the machine awake and Claude Code logged in.
- App passwords required (so the account must support IMAP + app/authorization passwords).

## License

[MIT](./LICENSE)
