#!/usr/bin/env python3
"""Email triage engine: multi-account IMAP fetch / mark-read / health check / SMTP send.

I/O only — the AI does classification and writes the digest. If `proxy` is set in config,
all connections go through a SOCKS proxy with remote DNS (so it works even when local DNS
can't resolve the mail hosts, e.g. behind a firewall). Without `proxy`, connects directly.

Credentials live in the macOS Keychain: service = config.keychain_service, account = email.
Usage:
  python3 mailbox.py healthcheck [--account a@b.com ...]
  python3 mailbox.py fetch       [--account ...] [--since-hours N] [--snippet-len 300]
  python3 mailbox.py mark-read
  python3 mailbox.py smtp-test   [--account ...]
  python3 mailbox.py send --spec reply.json
"""
import imaplib, subprocess, socket, json, re, os, argparse, datetime
from email import message_from_bytes
from email.header import decode_header
from email.utils import parsedate_to_datetime

HERE   = os.path.dirname(os.path.abspath(__file__))
ROOT   = os.path.dirname(HERE)
CONFIG = os.path.join(ROOT, "config.json")
STATE  = os.path.join(ROOT, "state", "last_fetch.json")

imaplib.Commands['ID'] = ('AUTH', 'NONAUTH', 'SELECTED')  # 注册 163 需要的 ID 命令


def load_config():
    with open(CONFIG, encoding="utf-8") as f:
        return json.load(f)


def kc(service, account):
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-a", account, "-w"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"钥匙串无凭据: {account}（先用 security add-generic-password 存）")
    return r.stdout.strip()


def setup_proxy(cfg):
    p = cfg.get("proxy")
    if not p:
        return
    import socks
    socks.set_default_proxy(socks.SOCKS5, p["host"], p["port"], rdns=True)
    socket.socket = socks.socksocket
    # 关键补丁：让 create_connection 不在本地解析，把域名原样交给 SOCKS 代理远程解析
    socket.getaddrinfo = lambda h, port, *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (h, port))]
    socket.setdefaulttimeout(cfg.get("timeout", 45))


def dec(s):
    if not s:
        return ""
    return "".join(t.decode(e or "utf-8", "ignore") if isinstance(t, bytes) else t
                   for t, e in decode_header(s))


def snippet(msg, n=300):
    txt = ""
    for p in (msg.walk() if msg.is_multipart() else [msg]):
        if p.get_content_type() == "text/plain":
            try:
                txt = p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
                break
            except Exception:
                pass
    if not txt:
        for p in (msg.walk() if msg.is_multipart() else [msg]):
            if p.get_content_type() == "text/html":
                try:
                    txt = re.sub("<[^>]+>", " ", p.get_payload(decode=True).decode(
                        p.get_content_charset() or "utf-8", "ignore"))
                    break
                except Exception:
                    pass
    return re.sub(r"\s+", " ", txt).strip()[:n]


def connect(acc, cfg):
    M = imaplib.IMAP4_SSL(acc["imap"], 993)
    M.login(acc["email"], kc(cfg["keychain_service"], acc["email"]))
    if acc["email"].endswith("@163.com"):
        try:
            M._simple_command('ID', '("name" "mailtriage" "version" "1.0")')
            M._untagged_response('OK', [None], 'ID')
        except Exception:
            pass
    return M


def accounts_for(cfg, only):
    return [a for a in cfg["accounts"] if (not only or a["email"] in only)]


def cmd_healthcheck(cfg, args):
    accs = accounts_for(cfg, args.account)
    print(f"{'账号':<32} 结果        未读")
    print("-" * 56)
    ok = 0
    for a in accs:
        try:
            M = connect(a, cfg)
            M.select("INBOX", readonly=True)
            n = len(M.uid('SEARCH', None, 'UNSEEN')[1][0].split())
            print(f"{a['email']:<32} ✅登录OK   {n}")
            ok += 1
            M.logout()
        except Exception as e:
            print(f"{a['email']:<32} ❌ {str(e)[:32]}")
    print("-" * 56)
    print(f"通过 {ok}/{len(accs)}")


def cmd_fetch(cfg, args):
    # 两种模式：默认抓未读(UNSEEN)；--since-hours N 抓过去 N 小时收到的(不论读否)
    cutoff = None
    if args.since_hours:
        cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=args.since_hours)
    emails, uidmap = [], {}
    for a in accounts_for(cfg, args.account):
        try:
            M = connect(a, cfg)
            M.select("INBOX", readonly=True)   # 只读：抓取不改已读状态
            if cutoff:
                since_date = (cutoff - datetime.timedelta(days=1)).strftime("%d-%b-%Y")
                uids = M.uid('SEARCH', None, 'SINCE', since_date)[1][0].split()
            else:
                uids = M.uid('SEARCH', None, 'UNSEEN')[1][0].split()
            kept = []
            for u in uids[::-1]:
                m = message_from_bytes(M.uid('FETCH', u, '(RFC822)')[1][0][1])
                if cutoff:   # 按 Date 头精确过滤到 N 小时窗口内
                    try:
                        dt = parsedate_to_datetime(m.get("Date"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=datetime.timezone.utc)
                        if dt < cutoff:
                            continue
                    except Exception:
                        pass
                kept.append(u.decode())
                emails.append({
                    "account": a["email"], "uid": u.decode(),
                    "from": dec(m.get("From")), "date": m.get("Date"),
                    "subject": dec(m.get("Subject")), "snippet": snippet(m, args.snippet_len),
                })
            uidmap[a["email"]] = kept
            M.logout()
        except Exception as e:
            uidmap.setdefault(a["email"], [])
            emails.append({"account": a["email"], "error": str(e)})
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump({"uidmap": uidmap, "count": sum(len(v) for v in uidmap.values())},
                  f, ensure_ascii=False)
    print(json.dumps({"emails": emails, "total": sum(len(v) for v in uidmap.values())},
                     ensure_ascii=False, indent=1))


def cmd_mark_read(cfg, args):
    if not os.path.exists(STATE):
        print("❌ 没有 last_fetch 记录，先跑 fetch")
        return
    uidmap = json.load(open(STATE, encoding="utf-8"))["uidmap"]
    total = 0
    for a in cfg["accounts"]:
        uids = uidmap.get(a["email"], [])
        if not uids:
            continue
        try:
            M = connect(a, cfg)
            M.select("INBOX")   # 读写模式才能改 \Seen
            M.uid('STORE', ",".join(uids), '+FLAGS', '(\\Seen)')
            left = len(M.uid('SEARCH', None, 'UNSEEN')[1][0].split())
            print(f"{a['email']:<32} ✅ 标记 {len(uids)} 已读，剩 {left}")
            total += len(uids)
            M.logout()
        except Exception as e:
            print(f"{a['email']:<32} ❌ {str(e)[:32]}")
    print(f">>> 共标记 {total} 封为已读")


def cmd_smtp_test(cfg, args):
    """只登录 SMTP 验证通道，不发任何邮件。"""
    import smtplib
    accs = accounts_for(cfg, args.account)
    for a in accs:
        try:
            S = smtplib.SMTP_SSL(a["smtp"], 465)
            S.login(a["email"], kc(cfg["keychain_service"], a["email"]))
            S.quit()
            print(f"{a['email']:<32} ✅ SMTP 登录OK ({a['smtp']})")
        except Exception as e:
            print(f"{a['email']:<32} ❌ {str(e)[:40]}")


def cmd_send(cfg, args):
    """从 JSON spec 发送一封（回复）邮件。spec 字段：
    account(发件邮箱), to, subject, body, [cc], [in_reply_to(原邮件Message-ID)], [references]
    ⚠️ 仅在用户确认后调用——这是对外发信动作。"""
    import smtplib
    from email.mime.text import MIMEText
    from email.utils import formatdate, make_msgid
    spec = json.load(open(args.spec, encoding="utf-8"))
    acc = next((a for a in cfg["accounts"] if a["email"] == spec["account"]), None)
    if not acc:
        raise RuntimeError(f"未知发件账号: {spec['account']}")
    msg = MIMEText(spec["body"], "plain", "utf-8")
    msg["From"] = spec["account"]
    msg["To"] = spec["to"]
    if spec.get("cc"):
        msg["Cc"] = spec["cc"] if isinstance(spec["cc"], str) else ", ".join(spec["cc"])
    msg["Subject"] = spec["subject"]
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid()
    if spec.get("in_reply_to"):
        msg["In-Reply-To"] = spec["in_reply_to"]
        msg["References"] = spec.get("references", spec["in_reply_to"])
    rcpt = [spec["to"]] if isinstance(spec["to"], str) else list(spec["to"])
    cc = spec.get("cc", [])
    rcpt += [cc] if isinstance(cc, str) else list(cc)
    S = smtplib.SMTP_SSL(acc["smtp"], 465)
    S.login(spec["account"], kc(cfg["keychain_service"], spec["account"]))
    S.sendmail(spec["account"], rcpt, msg.as_string())
    S.quit()
    print(f"✅ 已从 {spec['account']} 发送给 {spec['to']}：{spec['subject']}")


def main():
    cfg = load_config()
    setup_proxy(cfg)
    ap = argparse.ArgumentParser(description="邮件整理引擎")
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("healthcheck"); h.add_argument("--account", nargs="*")
    f = sub.add_parser("fetch"); f.add_argument("--account", nargs="*"); f.add_argument("--snippet-len", type=int, default=300); f.add_argument("--since-hours", type=int, default=0)
    sub.add_parser("mark-read")
    st = sub.add_parser("smtp-test"); st.add_argument("--account", nargs="*")
    sd = sub.add_parser("send"); sd.add_argument("--spec", required=True, help="回复邮件的 JSON 文件路径")
    args = ap.parse_args()
    {"healthcheck": cmd_healthcheck, "fetch": cmd_fetch, "mark-read": cmd_mark_read,
     "smtp-test": cmd_smtp_test, "send": cmd_send}[args.cmd](cfg, args)


if __name__ == "__main__":
    main()
