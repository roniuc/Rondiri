"""Минимальный клиент Telegram Bot API (только стандартная библиотека)."""
import json
import logging
import urllib.error
import urllib.request
import uuid

import config


def call(method, _files=None, _timeout=20, **params):
    params = {k: v for k, v in params.items() if v is not None}
    url = f"{config.API_BASE}/bot{config.BOT_TOKEN}/{method}"
    if _files:
        boundary = uuid.uuid4().hex
        body = b""
        for k, v in params.items():
            v = v if isinstance(v, str) else json.dumps(v)
            body += f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, (name, data) in _files.items():
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"; filename="{name}"\r\n'
                     "Content-Type: application/octet-stream\r\n\r\n").encode() + data + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        ctype = f"multipart/form-data; boundary={boundary}"
    else:
        body, ctype = json.dumps(params).encode(), "application/json"
    req = urllib.request.Request(url, body, {"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=_timeout) as r:
            return json.load(r).get("result")
    except urllib.error.HTTPError as e:
        logging.warning("%s: %s", method, e.read().decode(errors="replace"))
    except (OSError, ValueError) as e:
        logging.warning("%s: %s", method, type(e).__name__)  # без URL, чтобы не светить токен
    return None


def send(chat_id, text, kb=None):
    return call("sendMessage", chat_id=chat_id, text=text,
                reply_markup={"inline_keyboard": kb} if kb else None)
