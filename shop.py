"""Бизнес-логика: общая для бота, мини-приложения и API."""
import json
import logging
import math
import secrets
import urllib.request

import config
import db
import tg


class ShopError(Exception):
    pass


def ensure_user(uid, name="", ref=None):
    if not db.one("SELECT 1 x FROM users WHERE id=?", uid):
        if ref == uid or not db.one("SELECT 1 x FROM users WHERE id=?", ref or 0):
            ref = None
        db.run("INSERT OR IGNORE INTO users(id,name,ref_by,created) VALUES(?,?,?,?)", uid, name, ref, db.now())
    return db.one("SELECT * FROM users WHERE id=?", uid)


def money(rub, currency="RUB"):
    if currency == "USD":
        return f"${rub / config.USD_RATE:.2f}"
    return f"{rub:,}".replace(",", " ") + " ₽"


def products():
    return db.q("""SELECT p.*,
      (SELECT COUNT(*) FROM stock s WHERE s.product_id=p.id AND s.order_id IS NULL) stock,
      (SELECT COUNT(*) FROM orders o WHERE o.product_id=p.id) sold,
      (SELECT COUNT(*) FROM reviews r WHERE r.product_id=p.id) reviews,
      (SELECT ROUND(AVG(stars),1) FROM reviews r WHERE r.product_id=p.id) rating
      FROM products p WHERE active=1 ORDER BY sold DESC, p.id""")


def buy(uid, product_ids):
    """Покупка одного или нескольких товаров одной транзакцией."""
    if not product_ids or len(product_ids) > 20:
        raise ShopError("От 1 до 20 товаров за раз")
    result = []
    with db.tx() as c:
        for pid in product_ids:
            p = c.execute("SELECT * FROM products WHERE id=? AND active=1", (pid,)).fetchone()
            if not p:
                raise ShopError("Товар не найден")
            item = c.execute("SELECT * FROM stock WHERE product_id=? AND order_id IS NULL LIMIT 1", (pid,)).fetchone()
            if not item:
                raise ShopError(f"{p['title']}: нет в наличии")
            paid = c.execute("UPDATE users SET balance=balance-? WHERE id=? AND balance>=?",
                             (p["price"], uid, p["price"])).rowcount
            if not paid:
                raise ShopError("Недостаточно средств, пополните баланс")
            oid = c.execute("INSERT INTO orders(user_id,product_id,price,content,created) VALUES(?,?,?,?,?)",
                            (uid, pid, p["price"], item["content"], db.now())).lastrowid
            c.execute("UPDATE stock SET order_id=? WHERE id=?", (oid, item["id"]))
            ref = c.execute("SELECT ref_by FROM users WHERE id=?", (uid,)).fetchone()["ref_by"]
            reward = int(p["price"] * config.REF_PERCENT / 100)
            if ref and reward:
                c.execute("INSERT INTO ref_rewards(referrer,order_id,amount,due) VALUES(?,?,?,?)",
                          (ref, oid, reward, db.now() + config.REF_HOLD_MIN * 60))
            result.append({"id": oid, "title": p["title"], "content": item["content"]})
    for o in result:
        tg.send(uid, f"✅ Заказ №{o['id']}: {o['title']}\n\n{o['content']}",
                [[{"text": f"{n}★", "callback_data": f"rate:{o['id']}:{n}"} for n in range(1, 6)]])
    return result


def pay_referrals():
    with db.tx() as c:
        for r in c.execute("SELECT * FROM ref_rewards WHERE paid=0 AND due<=?", (db.now(),)).fetchall():
            c.execute("UPDATE users SET balance=balance+? WHERE id=?", (r["amount"], r["referrer"]))
            c.execute("UPDATE ref_rewards SET paid=1 WHERE id=?", (r["id"],))


def add_review(uid, order_id, stars, text=None):
    o = db.one("SELECT * FROM orders WHERE id=? AND user_id=?", order_id, uid)
    if not o or not 1 <= stars <= 5:
        raise ShopError("Заказ не найден")
    db.run("""INSERT INTO reviews VALUES(?,?,?,?,?,?) ON CONFLICT(order_id) DO UPDATE SET stars=excluded.stars""",
           order_id, uid, o["product_id"], stars, text or "", db.now())


def crypto_api(method, params):
    req = urllib.request.Request(f"{config.CRYPTOBOT_API}/{method}", json.dumps(params).encode(),
                                 {"Content-Type": "application/json",
                                  "Crypto-Pay-API-Token": config.CRYPTOBOT_TOKEN,
                                  "User-Agent": "shopbot"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
        return data["result"] if data.get("ok") else None
    except (OSError, ValueError, KeyError) as e:
        logging.warning("CryptoBot: %s", type(e).__name__)
        return None


def create_payment(uid, method, amount):
    """Возвращает {'message': str, 'url': str|None}."""
    if method not in config.METHODS:
        raise ShopError("Неизвестный способ оплаты")
    name, fee, minimum, kind = config.METHODS[method]
    if not isinstance(amount, int) or not max(minimum, config.MIN_TOPUP) <= amount <= config.MAX_TOPUP:
        raise ShopError(f"Сумма от {max(minimum, config.MIN_TOPUP)} до {config.MAX_TOPUP} ₽")
    if kind == "cryptobot" and not config.CRYPTOBOT_TOKEN:
        raise ShopError("CryptoBot пока не подключён")
    total = math.ceil(amount * (100 + fee) / 100 - 1e-9)
    pid = db.run("INSERT INTO payments(user_id,method,amount,total,created) VALUES(?,?,?,?,?)",
                 uid, method, amount, total, db.now())
    if kind == "stars":
        ok = tg.call("sendInvoice", chat_id=uid, title="Пополнение баланса", description=f"+{amount} ₽",
                     payload=str(pid), currency="XTR", prices=[{"label": "Баланс", "amount": total}])
        if not ok:
            raise ShopError("Не удалось выставить счёт")
        return {"message": "Счёт отправлен в чат с ботом", "url": None}
    if kind == "cryptobot":
        inv = crypto_api("createInvoice", {"currency_type": "fiat", "fiat": "RUB",
                                           "amount": str(total), "payload": str(pid)})
        if not inv:
            raise ShopError("CryptoBot не отвечает, попробуйте позже")
        db.run("UPDATE payments SET external_id=? WHERE id=?", f"cb:{inv['invoice_id']}", pid)
        url = inv["bot_invoice_url"]
        tg.send(uid, f"Счёт №{pid} на {total} ₽", [[{"text": "Оплатить", "url": url}]])
        return {"message": "Счёт создан", "url": url}
    for admin in config.ADMIN_IDS:
        tg.send(admin, f"Заявка №{pid}: {name}, к оплате {total} ₽ (зачислить {amount} ₽), user {uid}\n"
                       f"Проверьте поступление и отправьте /confirm {pid}")
    text = f"Заявка №{pid} на {total} ₽ создана. Менеджер пришлёт реквизиты в этот чат."
    tg.send(uid, text)
    return {"message": text, "url": None}


def complete_payment(pid, external_id=None):
    """Зачисляет платёж ровно один раз."""
    with db.tx() as c:
        p = c.execute("SELECT * FROM payments WHERE id=?", (pid,)).fetchone()
        if not p or p["status"] == "paid":
            return False
        c.execute("UPDATE payments SET status='paid', external_id=COALESCE(?,external_id) WHERE id=?",
                  (external_id, pid))
        c.execute("UPDATE users SET balance=balance+? WHERE id=?", (p["amount"], p["user_id"]))
    tg.send(p["user_id"], f"✅ Баланс пополнен на {money(p['amount'])}")
    return True


def check_crypto():
    if not config.CRYPTOBOT_TOKEN:
        return
    pending = db.q("SELECT id, external_id FROM payments WHERE status='new' AND external_id LIKE 'cb:%' "
                   "AND created>? ORDER BY id DESC LIMIT 100", db.now() - 86400)
    if not pending:
        return
    res = crypto_api("getInvoices", {"invoice_ids": ",".join(p["external_id"][3:] for p in pending)})
    paid = {f"cb:{i['invoice_id']}" for i in (res or {}).get("items", []) if i["status"] == "paid"}
    for p in pending:
        if p["external_id"] in paid:
            complete_payment(p["id"])


def support_message(uid, text):
    text = (text or "").strip()[:2000]
    if not text:
        raise ShopError("Пустое сообщение")
    db.run("INSERT INTO support(user_id,from_admin,text,created) VALUES(?,0,?,?)", uid, text, db.now())
    for admin in config.ADMIN_IDS:
        tg.send(admin, f"💬 Вопрос от {uid}:\n{text}\n\nОтвет: /reply {uid} ваш текст")


def api_key(uid):
    key = db.one("SELECT api_key FROM users WHERE id=?", uid)["api_key"]
    if not key:
        key = secrets.token_urlsafe(24)
        db.run("UPDATE users SET api_key=? WHERE id=?", key, uid)
    return key
