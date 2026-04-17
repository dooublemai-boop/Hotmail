from flask import Flask, jsonify, render_template, request
import base64
import email
from email.header import decode_header
from html import escape
import imaplib
import json
import os
from pathlib import Path
import re
import sys
import threading
import time
from urllib import error as urllib_error
from urllib import parse as urllib_parse
from urllib import request as urllib_request
import webbrowser


def resource_dir():
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


BASE_DIR = resource_dir()
app = Flask(__name__, template_folder=str(BASE_DIR / "templates"))

# 内存存储导入的账号数据
accounts = []

EMAIL_PATTERN = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
LABEL_PATTERN = re.compile(
    r"(?i)(账号|邮箱|email|mail|密码|pass(?:word)?|密钥|秘钥|key|token|oauth2?|graph(?:_token)?)\s*[=:：]\s*"
)
SEPARATOR_PATTERN = re.compile(r"\s*(?:\|\|\||\|\||\||----|---|--|,|，|;|；|:|：|\t)\s*")


def decode_uploaded_file(file_storage):
    raw = file_storage.read()
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk", "utf-16"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="ignore")


def guess_token_kind(token):
    if not token or token.count(".") < 2:
        return ""

    try:
        payload = token.split(".")[1]
        padding = "=" * (-len(payload) % 4)
        decoded = base64.urlsafe_b64decode(payload + padding).decode("utf-8", errors="replace")
        claims = json.loads(decoded)
        audience = str(claims.get("aud") or "").lower()
    except Exception:
        return ""

    if "graph.microsoft.com" in audience:
        return "graph"
    if "outlook.office.com" in audience or "outlook.office365.com" in audience:
        return "oauth"
    return ""


def parse_line(line):
    line = line.strip().lstrip("\ufeff")
    if not line or line.startswith("#") or line.startswith("//"):
        return None

    cleaned = LABEL_PATTERN.sub("", line)
    cleaned = cleaned.replace("->", "|").replace("=>", "|")
    parts = [part.strip().strip("'\"") for part in SEPARATOR_PATTERN.split(cleaned) if part.strip()]
    if len(parts) <= 1:
        parts = [part.strip().strip("'\"") for part in cleaned.split() if part.strip()]

    email_index = next((idx for idx, part in enumerate(parts) if EMAIL_PATTERN.match(part)), -1)
    if email_index < 0:
        return None

    email_value = parts[email_index]
    remainder_parts = parts[:email_index] + parts[email_index + 1 :]

    if not remainder_parts:
        return None

    password = remainder_parts[0]
    key = remainder_parts[1] if len(remainder_parts) > 1 else password
    oauth_token = remainder_parts[2] if len(remainder_parts) > 2 else ""
    graph_token = remainder_parts[3] if len(remainder_parts) > 3 else ""
    client_id = ""
    refresh_token = ""

    # 兼容第三段直接给 token 的情况，自动判断是 Graph 还是 IMAP OAuth2
    if key.count(".") >= 2 and key.lower().startswith("ey"):
        token_kind = guess_token_kind(key)
        if token_kind == "graph":
            graph_token = key
        else:
            oauth_token = key
        key = password

    if oauth_token and not graph_token and guess_token_kind(oauth_token) == "graph":
        graph_token = oauth_token
        oauth_token = ""

    # 兼容当前文件格式：邮箱----密码----客户端ID----刷新令牌
    guid_like = re.fullmatch(r"[0-9a-fA-F-]{32,40}", key or "")
    if guid_like and oauth_token and oauth_token.startswith("M."):
        client_id = key
        refresh_token = oauth_token
        oauth_token = ""
        graph_token = ""

    if graph_token.startswith("M.") and not refresh_token:
        refresh_token = graph_token
        graph_token = ""
    if oauth_token.startswith("M.") and not refresh_token:
        refresh_token = oauth_token
        oauth_token = ""

    return {
        "email": email_value,
        "password": password,
        "key": key,
        "client_id": client_id,
        "refresh_token": refresh_token,
        "oauth_token": oauth_token,
        "graph_token": graph_token,
        "status": "待检测",
        "type": "RefreshToken/Graph" if refresh_token else ("Graph" if graph_token else ("OAuth2/IMAP" if oauth_token else "Graph/IMAP")),
    }


def build_signature(account):
    return (
        account["email"].strip().lower(),
        account["password"].strip(),
        account["key"].strip(),
        account.get("client_id", "").strip(),
        account.get("refresh_token", "").strip(),
        account.get("oauth_token", "").strip(),
        account.get("graph_token", "").strip(),
    )


def decode_mime_value(value):
    if not value:
        return ""

    decoded_parts = []
    for part, encoding in decode_header(value):
        if isinstance(part, bytes):
            decoded_parts.append(part.decode(encoding or "utf-8", errors="replace"))
        else:
            decoded_parts.append(part)
    return "".join(decoded_parts).strip()


def extract_message_content(message):
    plain_chunks = []
    html_chunks = []

    if message.is_multipart():
        for part in message.walk():
            content_type = part.get_content_type()
            content_disposition = (part.get("Content-Disposition") or "").lower()
            if "attachment" in content_disposition:
                continue

            payload = part.get_payload(decode=True)
            if payload is None:
                continue

            charset = part.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace").strip()
            if not text:
                continue

            if content_type == "text/plain":
                plain_chunks.append(text)
            elif content_type == "text/html":
                html_chunks.append(text)
    else:
        payload = message.get_payload(decode=True)
        if payload:
            charset = message.get_content_charset() or "utf-8"
            text = payload.decode(charset, errors="replace").strip()
            if message.get_content_type() == "text/html":
                html_chunks.append(text)
            else:
                plain_chunks.append(text)

    plain_text = "\n\n".join(chunk for chunk in plain_chunks if chunk).strip()
    html_text = "\n".join(chunk for chunk in html_chunks if chunk).strip()

    if not html_text and plain_text:
        html_text = f"<pre style='white-space:pre-wrap;font:14px/1.7 sans-serif;color:#334155'>{escape(plain_text)}</pre>"

    snippet_source = plain_text or re.sub(r"<[^>]+>", " ", html_text)
    snippet = re.sub(r"\s+", " ", snippet_source).strip()[:160]

    return {
        "plain": plain_text,
        "html": html_text,
        "snippet": snippet,
    }


def normalize_mail_error(exc):
    raw_message = str(exc)
    compact_message = re.sub(r"\s+", " ", raw_message).strip()

    if "BasicAuthBlocked" in raw_message or "AUTHENTICATE failed" in raw_message:
        return {
            "status": "error",
            "code": "auth_blocked",
            "message": "Microsoft 已阻止当前账号的 Basic 登录。这个页面现在用的是邮箱+密码/密钥直连 IMAP，Outlook.com/Hotmail 账号需要改用 OAuth 登录后才能稳定读取邮件。",
            "details": compact_message[:500],
        }

    if "audience" in raw_message.lower():
        return {
            "status": "error",
            "code": "token_audience_mismatch",
            "message": "当前提供的令牌目标资源不对。IMAP OAuth 令牌需要面向 outlook.office.com；Graph 读取邮件则需要面向 graph.microsoft.com 并带 Mail.Read 权限。",
            "details": compact_message[:500],
        }

    if "AADSTS70000" in raw_message or "invalid_grant" in raw_message:
        return {
            "status": "error",
            "code": "refresh_token_scope_denied",
            "message": "这组 client_id + refresh_token 没有拿到当前请求资源的授权。通常表示该应用没有被授予 Graph Mail.Read，或者 refresh token 已失效。",
            "details": compact_message[:700],
        }

    return {
        "status": "error",
        "code": "imap_error",
        "message": compact_message[:500] or "读取邮件失败",
        "details": compact_message[:500],
    }


def build_xoauth2_payload(email_value, access_token):
    auth_string = f"user={email_value}\x01auth=Bearer {access_token}\x01\x01"
    return auth_string.encode("utf-8")


def fetch_messages_via_imap_connection(mail, account):
    mail.select("inbox")

    _, messages = mail.search(None, "ALL")
    mail_ids = messages[0].split()
    if not mail_ids:
        return {
            "status": "empty",
            "content": "没有找到邮件",
            "email": account["email"],
            "type": account["type"],
            "count": 0,
            "messages": [],
        }

    recent_ids = list(reversed(mail_ids[-10:]))
    message_list = []
    for offset, mail_id in enumerate(recent_ids):
        _, msg_data = mail.fetch(mail_id, "(RFC822)")
        message = email.message_from_bytes(msg_data[0][1])
        content = extract_message_content(message)
        message_list.append(
            {
                "message_id": mail_id.decode(errors="ignore"),
                "subject": decode_mime_value(message.get("Subject")) or "(无主题)",
                "from": decode_mime_value(message.get("From")) or "-",
                "date": decode_mime_value(message.get("Date")) or "-",
                "to": decode_mime_value(message.get("To")) or account["email"],
                "snippet": content["snippet"] or "(无正文预览)",
                "html": content["html"],
                "plain": content["plain"],
                "active": offset == 0,
            }
        )

    return {
        "status": "success",
        "email": account["email"],
        "type": account["type"],
        "count": len(message_list),
        "messages": message_list,
    }


def fetch_mail_via_imap_oauth(account):
    mail = imaplib.IMAP4_SSL("outlook.office365.com")
    try:
        mail.authenticate("XOAUTH2", lambda _: build_xoauth2_payload(account["email"], account["oauth_token"]))
        payload = fetch_messages_via_imap_connection(mail, account)
        payload["type"] = "OAuth2/IMAP"
        return payload
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def fetch_mail_via_basic_imap(account):
    mail = imaplib.IMAP4_SSL("outlook.office365.com")
    try:
        mail.login(account["email"], account["key"] or account["password"])
        payload = fetch_messages_via_imap_connection(mail, account)
        payload["type"] = "Graph/IMAP"
        return payload
    finally:
        try:
            mail.logout()
        except Exception:
            pass


def graph_request(url, access_token):
    req = urllib_request.Request(
        url,
        headers={
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        },
    )
    with urllib_request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def request_refresh_token_access_token(client_id, refresh_token, scope):
    payload = urllib_parse.urlencode(
        {
            "client_id": client_id,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "scope": scope,
        }
    ).encode("utf-8")
    req = urllib_request.Request(
        "https://login.microsoftonline.com/consumers/oauth2/v2.0/token",
        data=payload,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    with urllib_request.urlopen(req, timeout=25) as response:
        return json.loads(response.read().decode("utf-8"))


def exchange_refresh_token_for_scope(account, scope):
    if not account.get("client_id") or not account.get("refresh_token"):
        raise Exception("缺少 client_id 或 refresh_token")

    try:
        response = request_refresh_token_access_token(
            account["client_id"],
            account["refresh_token"],
            scope,
        )
    except urllib_error.HTTPError as exc:
        response_text = exc.read().decode("utf-8", errors="replace")
        raise Exception(response_text or str(exc)) from exc

    access_token = response.get("access_token")
    if not access_token:
        raise Exception(json.dumps(response, ensure_ascii=False))
    return access_token


def fetch_mail_via_refresh_token(account):
    graph_scope = "https://graph.microsoft.com/Mail.Read offline_access openid profile"
    imap_scope = "https://outlook.office.com/IMAP.AccessAsUser.All offline_access"

    try:
        graph_token = exchange_refresh_token_for_scope(account, graph_scope)
        temp_account = dict(account)
        temp_account["graph_token"] = graph_token
        return fetch_mail_via_graph(temp_account)
    except Exception as graph_exc:
        graph_error = str(graph_exc)
        try:
            oauth_token = exchange_refresh_token_for_scope(account, imap_scope)
            temp_account = dict(account)
            temp_account["oauth_token"] = oauth_token
            temp_account["type"] = "RefreshToken/OAuth2/IMAP"
            return fetch_mail_via_imap_oauth(temp_account)
        except Exception as imap_exc:
            raise Exception(
                json.dumps(
                    {
                        "graph_error": graph_error,
                        "imap_error": str(imap_exc),
                    },
                    ensure_ascii=False,
                )
            ) from imap_exc


def fetch_mail_via_graph(account):
    query = urllib_parse.urlencode(
        {
            "$top": 10,
            "$select": "subject,from,receivedDateTime,bodyPreview,body,toRecipients",
            "$orderby": "receivedDateTime desc",
        }
    )
    url = f"https://graph.microsoft.com/v1.0/me/messages?{query}"

    try:
        payload = graph_request(url, account["graph_token"])
    except urllib_error.HTTPError as exc:
        response_text = exc.read().decode("utf-8", errors="replace")
        raise Exception(response_text or str(exc)) from exc

    items = payload.get("value", [])
    if not items:
        return {
            "status": "empty",
            "content": "没有找到邮件",
            "email": account["email"],
            "type": "Graph",
            "count": 0,
            "messages": [],
        }

    message_list = []
    for index, item in enumerate(items):
        sender_info = (item.get("from") or {}).get("emailAddress") or {}
        sender = sender_info.get("address") or "-"
        sender_name = sender_info.get("name") or ""
        to_addresses = [
            ((recipient.get("emailAddress") or {}).get("address")) or ""
            for recipient in item.get("toRecipients", [])
        ]
        body = item.get("body") or {}
        html_text = (body.get("content") or "").strip() if body.get("contentType") == "html" else ""
        plain_text = (body.get("content") or "").strip() if body.get("contentType") == "text" else ""
        if not html_text and plain_text:
            html_text = f"<pre style='white-space:pre-wrap;font:14px/1.7 sans-serif;color:#334155'>{escape(plain_text)}</pre>"

        message_list.append(
            {
                "message_id": item.get("id") or str(index),
                "subject": item.get("subject") or "(无主题)",
                "from": f"{sender_name} <{sender}>" if sender_name and sender_name != sender else sender,
                "date": item.get("receivedDateTime") or "-",
                "to": ", ".join(address for address in to_addresses if address) or account["email"],
                "snippet": (item.get("bodyPreview") or "").strip()[:160] or "(无正文预览)",
                "html": html_text,
                "plain": plain_text,
                "active": index == 0,
            }
        )

    return {
        "status": "success",
        "email": account["email"],
        "type": "Graph",
        "count": len(message_list),
        "messages": message_list,
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/import", methods=["POST"])
def import_accounts():
    global accounts

    file_content = request.form.get("content", "")
    uploaded_file = request.files.get("file")
    if uploaded_file and not file_content:
        file_content = decode_uploaded_file(uploaded_file)

    lines = file_content.splitlines()
    new_accounts = []
    skipped_lines = []
    seen_signatures = set()
    duplicate_lines = []

    for line_number, line in enumerate(lines, start=1):
        stripped_line = line.strip()
        if not stripped_line or stripped_line.startswith("#") or stripped_line.startswith("//"):
            continue

        account = parse_line(line)
        if account:
            signature = build_signature(account)
            if signature in seen_signatures:
                duplicate_lines.append({"line": line_number, "content": stripped_line[:120]})
                continue

            seen_signatures.add(signature)
            new_accounts.append(account)
        else:
            skipped_lines.append({"line": line_number, "content": stripped_line[:120]})

    accounts = new_accounts
    return jsonify(
        {
            "status": "success",
            "count": len(accounts),
            "skipped": skipped_lines,
            "duplicates": duplicate_lines,
            "data": accounts,
            "message": "导入完成" if accounts else "没有识别到有效账号",
        }
    )


@app.route("/fetch_mail", methods=["POST"])
def fetch_mail():
    index = int(request.json.get("index"))
    if index < 0 or index >= len(accounts):
        return jsonify({"status": "error", "message": "账号索引不存在"}), 400

    account = accounts[index]
    try:
        if account.get("refresh_token") and account.get("client_id"):
            return jsonify(fetch_mail_via_refresh_token(account))

        if account.get("graph_token"):
            return jsonify(fetch_mail_via_graph(account))

        if account.get("oauth_token"):
            return jsonify(fetch_mail_via_imap_oauth(account))

        return jsonify(fetch_mail_via_basic_imap(account))
    except Exception as exc:
        return jsonify(normalize_mail_error(exc))


def maybe_open_browser():
    if os.environ.get("AUTO_OPEN_BROWSER") != "1":
        return

    def _open():
        time.sleep(1.2)
        webbrowser.open("http://127.0.0.1:5000/")

    threading.Thread(target=_open, daemon=True).start()


if __name__ == "__main__":
    maybe_open_browser()
    app.run(debug=False, host="127.0.0.1", port=5000, use_reloader=False)
