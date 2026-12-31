"""HTTP-сервер: статика мини-приложения, его API и API реселлеров."""
import hashlib
import hmac
import json
import logging
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qsl

import bot
import config
import db
import shop

STATIC = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
          "/app.js": ("app.js", "text/javascript")}


def check_init_data(raw):
    """Проверка подписи Telegram: без неё любой мог бы выдать себя за другого."""
    data = dict(parse_qsl(raw, keep_blank_values=True))
    got = data.pop("hash", "")
    check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
    secret = hmac.new(b"WebAppData", config.BOT_TOKEN.encode(), hashlib.sha256).digest()
    good = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    if not config.BOT_TOKEN or not hmac.compare_digest(good.encode(), got.encode()):
        return None
    if time.time() - int(data.get("auth_date", 0)) > 86400:
        return None
    return json.loads(data.get("user", "null"))


def state(uid):
    user = shop.ensure_user(uid)
    stats = db.one("SELECT COUNT(*) reviews, ROUND(AVG(stars),2) rating FROM reviews")
    stats["orders"] = db.one("SELECT COUNT(*) n FROM orders")["n"]
    last = db.one("SELECT p.title FROM orders o JOIN products p ON p.id=o.product_id ORDER BY o.id DESC LIMIT 1")
    return {
        "shop": config.SHOP_NAME, "balance": user["balance"], "currency": user["currency"],
        "usd_rate": config.USD_RATE, "products": shop.products(), "stats": stats,
        "last": last and last["title"],
        "methods": [{"id": k, "name": v[0], "fee": v[1], "min": v[2]} for k, v in config.METHODS.items()],
        "orders": db.q("""SELECT o.id,o.price,o.content,o.created,p.title,p.subtitle,p.color,p.icon,o.product_id
                          FROM orders o JOIN products p ON p.id=o.product_id WHERE user_id=? ORDER BY o.id DESC""", uid),
        "reviews": db.q("""SELECT r.stars,r.text,r.created,p.title,p.color,p.icon FROM reviews r
                           JOIN products p ON p.id=r.product_id ORDER BY r.created DESC LIMIT 30"""),
        "waitlist": [r["product_id"] for r in db.q("SELECT product_id FROM waitlist WHERE user_id=?", uid)],
        "support": db.q("SELECT from_admin,text FROM support WHERE user_id=? ORDER BY id DESC LIMIT 30", uid)[::-1],
        "ref": {
            "link": f"https://t.me/{bot.bot_username}?start=ref_{uid}", "percent": config.REF_PERCENT,
            "hold": config.REF_HOLD_MIN,
            "friends": db.one("SELECT COUNT(*) n FROM users WHERE ref_by=?", uid)["n"],
            "paid": db.one("SELECT COALESCE(SUM(amount),0) n FROM ref_rewards WHERE referrer=? AND paid=1", uid)["n"],
            "pending": db.one("SELECT COALESCE(SUM(amount),0) n FROM ref_rewards WHERE referrer=? AND paid=0", uid)["n"],
        },
    }


class Handler(BaseHTTPRequestHandler):
    timeout = 20

    def reply(self, code, body, ctype="application/json"):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def reseller(self):
        key = self.headers.get("X-Api-Key")
        return db.one("SELECT id FROM users WHERE api_key=?", key) if key else None

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in STATIC:
            name, ctype = STATIC[path]
            return self.reply(200, (config.ROOT / "webapp" / name).read_bytes(), ctype)
        if path == "/reseller/products":
            if not self.reseller():
                return self.reply(401, {"error": "Неверный ключ"})
            keys = ("id", "category", "title", "subtitle", "price", "stock")
            return self.reply(200, [{k: p[k] for k in keys} for p in shop.products()])
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", 0))
            if not 0 <= n <= 20_000:
                return self.reply(413, {"error": "Слишком большой запрос"})
            body = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/reseller/order":
                user = self.reseller()
                if not user:
                    return self.reply(401, {"error": "Неверный ключ"})
                return self.reply(200, shop.buy(user["id"], [int(body["product_id"])])[0])
            tg_user = check_init_data(self.headers.get("X-Init-Data", ""))
            if not tg_user:
                return self.reply(401, {"error": "Откройте магазин из Telegram"})
            uid = tg_user["id"]
            shop.ensure_user(uid, tg_user.get("first_name", ""))
            extra = {}
            if self.path == "/api/buy":
                extra["bought"] = shop.buy(uid, [int(x) for x in body["ids"]])
            elif self.path == "/api/topup":
                extra["payment"] = shop.create_payment(uid, body["method"], body["amount"])
            elif self.path == "/api/wait":
                db.run("INSERT OR IGNORE INTO waitlist VALUES(?,?)", uid, int(body["id"]))
            elif self.path == "/api/currency" and body["currency"] in ("RUB", "USD"):
                db.run("UPDATE users SET currency=? WHERE id=?", body["currency"], uid)
            elif self.path == "/api/support":
                shop.support_message(uid, str(body["text"]))
            elif self.path != "/api/state":
                return self.reply(404, {"error": "not found"})
            self.reply(200, {**state(uid), **extra})
        except shop.ShopError as e:
            self.reply(400, {"error": str(e)})
        except (ValueError, KeyError, TypeError):
            self.reply(400, {"error": "Неверный запрос"})

    def log_message(self, fmt, *args):
        logging.info(fmt, *args)


def serve():
    return ThreadingHTTPServer((config.HOST, config.PORT), Handler)
