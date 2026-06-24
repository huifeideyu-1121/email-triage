---
name: email-triage
description: Unified multi-mailbox triage and reply for Claude Code / Codex. Fetches unread (or last-N-hours) mail across all your IMAP accounts, classifies it, writes a single Markdown "email digest", and optionally marks the messages read. Use when the user says "triage my email", "check my inbox", "any important mail", "email digest", or asks to draft/send a reply. Pure local: credentials from the macOS Keychain, mail over IMAP/SMTP.
---

# email-triage

Fetch mail from multiple mailboxes, classify it, write a Markdown digest, optionally mark read.
**Division of labor**: `scripts/mailbox.py` does only IMAP/SMTP I/O (connect / fetch / mark / send);
**you (the AI) do the classification and write the digest** — that part rides your subscription, no API cost.

Config in `config.json` (accounts, servers, optional proxy, digest dir, auto_mark_read).
Add/remove a mailbox by editing config only — never touch the script.

## Standard flow: produce a digest

**1 · Fetch** (read-only; does not change read state)
```bash
python3 scripts/mailbox.py fetch                 # unread only
python3 scripts/mailbox.py fetch --since-hours 24 # everything received in the last 24h
```
Prints JSON (one object per message: account/uid/from/date/subject/snippet) and saves the UID
list to `state/last_fetch.json` for the mark step. Limit to some accounts: `--account a@b.com c@d.com`.

**2 · You classify + write the digest**
Read the JSON, write a one-line summary per message, and bucket each into:

- 🔴 **Action needed** — genuinely needs the user (customer mail, billing problems, decisions)
- 🟡 **Worth a look** — relevant notices (shipping/policy/login alerts, weekly reports)
- 🟢 **Self-triggered alerts** — security alerts caused by the user's own setup/logins (ignorable; check time/device, don't confuse with real threats)
- ⚪ **Marketing / notifications** — newsletters, promos; ignorable

**Rule**: never put marketing in 🔴; when unsure, lean 🟡 rather than burying something important.

Write the digest to (expand `~`; create the month subfolder; confirm the dir exists first):
```
<digest_dir>/<YYYY-MM>/email-digest-<YYYY-MM-DD>.md
```
Lead with a summary (per-category counts) and put 🔴 at the very top.

**3 · Mark read** (only if `config.auto_mark_read` is true)
⚠️ **Safety order**: confirm the digest file is written and non-empty **first**, then mark.
```bash
python3 scripts/mailbox.py mark-read    # marks exactly the UIDs from the last fetch
```

## Health check (troubleshooting)
```bash
python3 scripts/mailbox.py healthcheck   # logs in to each account, reports unread counts
python3 scripts/mailbox.py smtp-test     # SMTP login only, sends nothing
```

## Reply (draft → confirm → send)
1. Draft the reply and **show it to the user for confirmation** — sending is outbound; **never auto-send**.
2. After confirmation, write a JSON spec file:
   ```json
   {"account":"sender@you.com","to":"recipient@x.com","subject":"Re: ...","body":"...",
    "in_reply_to":"<original-Message-ID>","references":"<original-Message-ID>"}
   ```
3. Send: `python3 scripts/mailbox.py send --spec /tmp/reply.json`

## Key constraints
- **Credentials live in the macOS Keychain**: service = `config.keychain_service`, account = email address.
  The script never sees plaintext; the AI never sees the password.
- **Optional proxy**: set `config.proxy` `{host,port}` if your network needs a SOCKS proxy to reach
  mail servers (e.g. behind a firewall). Connections use remote DNS so they work even when local DNS can't resolve.
- **Look but don't touch**: `fetch` uses IMAP read-only (EXAMINE) — reading never marks mail read;
  only `mark-read` changes state.
- **NetEase 163** requires an IMAP `ID` command after login — handled automatically.
- Scheduled runs use `scripts/run_daily.sh` (see README) with `fetch --since-hours 24`.
