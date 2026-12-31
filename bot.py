"""Чат-часть бота: экраны и inline-кнопки, как на видео."""
import logging
import time

import config
import db
import shop
import tg

waiting = {}       # user_id -> что ждём текстом: "amount:<method>" | "search" | "support"
bot_username = ""
banner_id = None


def b(text, data=None, *, url=None, app=None, style=None):
    """Кнопка. app = вкладка мини-приложения."""
    btn = {"text": text}
    if app is not None and config.WEBAPP_URL:
        btn["web_app"] = {"url": f"{config.WEBAPP_URL}/#{app}"}
    elif url:
        btn["url"] = url
    else:
        btn["callback_data"] = data or "nourl"
    if style:
        btn["style"] = style
    return btn


HOME = b("🏠 В меню", "home")


def menu_kb():
    return [[b(f"🛍 Открыть магазин", app="home", style="primary")],
            [b("💳 Виртуальные карты", "soon")],
            [b("☰ Каталог в чате", "cat"), b("⭐ Хиты продаж", "hits")],
            [b("➕ Пополнить", "topup"), b("🧾 Заказы", "orders")],
            [b("🔠 Услуги", "services"), b("👤 Профиль", "profile"), b("💬 Помощь", "help")]]


def screen(user, msg, text, kb):
    """Меняет текущее сообщение. Фото-сообщение в текстовое не превратить, поэтому удаляем."""
    markup = {"inline_keyboard": kb}
    if msg and "photo" not in msg:
        if tg.call("editMessageText", chat_id=user["id"], message_id=msg["message_id"],
                   text=text, reply_markup=markup):
            return
    if msg:
        tg.call("deleteMessage", chat_id=user["id"], message_id=msg["message_id"])
    tg.send(user["id"], text, kb)


def home(user, msg=None):
    global banner_id
    if msg:
        tg.call("deleteMessage", chat_id=user["id"], message_id=msg["message_id"])
    caption = f"👛 Баланс · {shop.money(user['balance'], user['currency'])}"
    params = dict(chat_id=user["id"], caption=caption, reply_markup={"inline_keyboard": menu_kb()})
    if banner_id:
        res = tg.call("sendPhoto", photo=banner_id, **params)
    else:
        data = (config.ROOT / "assets" / "banner.png").read_bytes()
        res = tg.call("sendPhoto", _files={"photo": ("banner.png", data)}, **params)
        if res and res.get("photo"):
            banner_id = res["photo"][-1]["file_id"]
    if not res:
        tg.send(user["id"], caption, menu_kb())


def plist(user, items):
    return [[b(f"{p['title']} · {p['subtitle']} · {shop.money(p['price'], user['currency'])}", f"p:{p['id']}")]
            for p in items[:30]]


def catalog(user, msg):
    cats = list(dict.fromkeys(p["category"] for p in shop.products()))
    rows = [[b("🔍 Поиск", "search"), b("⭐ Хиты", "hits")]]
    rows += [[b(c, f"c:{c}") for c in cats[i:i + 2]] for i in range(0, len(cats), 2)]
    rows += [[b("⏱ Ждём поступления", "wait")], [b("📦 Остатки", "stock"), HOME]]
    screen(user, msg, "🏬 Выберите сервис", rows)


def topup(user, msg):
    def m(key, style=None):
        name, fee, _, _ = config.METHODS[key]
        return b(f"{name} · {fee:g}%" if fee else name, f"pm:{key}", style=style)
    screen(user, msg, "👛 Пополнение баланса\n\nЧем удобно заплатить?",
           [[m("sbp", "primary")], [m("card_ru")], [m("card_int")], [m("cryptobot"), m("xrocket")],
            [m("cryptoway")], [b("⭐ Telegram Stars · 1 за 1 ₽", "pm:stars")], [HOME]])


def amounts(user, msg, method):
    name, fee, minimum, _ = config.METHODS[method]
    note = "1 за 1 ₽" if method == "stars" else f"Комиссия {fee:g}%"
    values = [x for x in (200, 300, 500, 1000) if x >= minimum] or [500, 1000, 2000, 5000]
    rows = [[b(f"➕ {shop.money(x)}", f"pa:{method}:{x}") for x in values[i:i + 2]]
            for i in range(0, len(values), 2)]
    rows += [[b("✏️ Другая сумма", f"po:{method}")], [b("↩️ Способы", "topup"), HOME]]
    screen(user, msg, f"{name}\n\n{note}\nОт {max(minimum, config.MIN_TOPUP)} до "
                      f"{shop.money(config.MAX_TOPUP)}\n\nВыберите сумму", rows)


def profile(user, msg):
    n = db.one("SELECT COUNT(*) n FROM orders WHERE user_id=?", user["id"])["n"]
    other = "USD" if user["currency"] == "RUB" else "RUB"
    screen(user, msg, f"👤 Профиль\n\n👛 Баланс · {shop.money(user['balance'], user['currency'])}",
           [[b(f"🧾 Заказы · {n}", "orders"), b("➕ Пополнить", "topup")],
            [b("👥 Пригласить друзей", "ref")], [b("💼 API для реселлеров", "api")],
            [b("🌐 Язык", "lang"), b(f"🔄 {user['currency']} → {other}", "cur")],
            [b("💼 Продавцам", "sellers"), HOME]])


def on_callback(cq):
    uid = cq["from"]["id"]
    user = shop.ensure_user(uid, cq["from"].get("first_name", ""))
    msg, data = cq.get("message"), cq.get("data", "")
    cmd, _, arg = data.partition(":")
    waiting.pop(uid, None)
    note = None
    back = [[b("📚 Каталог", "cat"), HOME]]
    try:
        if cmd == "home":
            home(user, msg)
        elif cmd == "cat":
            catalog(user, msg)
        elif cmd == "c":
            screen(user, msg, arg, plist(user, [p for p in shop.products() if p["category"] == arg]) + back)
        elif cmd == "hits":
            screen(user, msg, "⭐ Хиты продаж", plist(user, shop.products()[:6]) + back)
        elif cmd == "p":
            p = next((p for p in shop.products() if p["id"] == int(arg)), None)
            if not p:
                raise shop.ShopError("Товар не найден")
            act = b("🛒 Купить", f"buy:{p['id']}", style="primary") if p["stock"] else \
                b("🔔 Сообщить о поступлении", f"w:{p['id']}")
            screen(user, msg, f"{p['title']}\n{p['subtitle']}\n\n{p['description']}\n\n"
                              f"Цена: {shop.money(p['price'], user['currency'])}\nВ наличии: {p['stock']}\n"
                              f"{p['warranty']}", [[act]] + back)
        elif cmd == "buy":      # подтверждение перед списанием
            screen(user, msg, "Списать деньги с баланса и оформить заказ?",
                   [[b("✅ Да, купить", f"yes:{arg}", style="success"), b("Отмена", f"p:{arg}")]])
        elif cmd == "yes":
            shop.buy(uid, [int(arg)])
            screen(user, msg, "Готово! Товар отправлен сообщением.", back)
        elif cmd == "w":
            db.run("INSERT OR IGNORE INTO waitlist VALUES(?,?)", uid, int(arg))
            note = "Сообщим, когда появится"
        elif cmd == "wait":
            screen(user, msg, "⏱ Ждём поступления",
                   plist(user, [p for p in shop.products() if not p["stock"]]) + back)
        elif cmd == "stock":
            text = "\n".join(f"{p['title']} · {p['subtitle']}: {p['stock']}" for p in shop.products())
            screen(user, msg, "📦 Остатки\n\n" + text[:3800], back)
        elif cmd == "search":
            waiting[uid] = "search"
            screen(user, msg, "🔍 Напишите название товара", back)
        elif cmd == "topup":
            topup(user, msg)
        elif cmd == "pm" and arg in config.METHODS:
            amounts(user, msg, arg)
        elif cmd == "po":
            waiting[uid] = f"amount:{arg}"
            screen(user, msg, "Напишите сумму в рублях", [[b("↩️ Способы", "topup"), HOME]])
        elif cmd == "pa":
            method, value = arg.split(":")
            shop.create_payment(uid, method, int(value))
        elif cmd == "orders":
            rows = db.q("""SELECT o.id, p.title, o.price FROM orders o JOIN products p ON p.id=o.product_id
                           WHERE user_id=? ORDER BY o.id DESC LIMIT 10""", uid)
            screen(user, msg, "🧾 Заказы" if rows else "🧾 Заказов пока нет",
                   [[b(f"№{o['id']} {o['title']} · {shop.money(o['price'], user['currency'])}", f"o:{o['id']}")]
                    for o in rows] + [[HOME]])
        elif cmd == "o":
            o = db.one("SELECT * FROM orders WHERE id=? AND user_id=?", int(arg), uid)
            if not o:
                raise shop.ShopError("Заказ не найден")
            screen(user, msg, f"Заказ №{o['id']}\n\n{o['content']}", [[b("↩️ Заказы", "orders"), HOME]])
        elif cmd == "profile":
            profile(user, msg)
        elif cmd == "cur":
            db.run("UPDATE users SET currency=? WHERE id=?", "USD" if user["currency"] == "RUB" else "RUB", uid)
            profile(shop.ensure_user(uid), msg)
        elif cmd == "ref":
            s = db.one("SELECT COUNT(*) n FROM users WHERE ref_by=?", uid)["n"]
            link = f"https://t.me/{bot_username}?start=ref_{uid}"
            screen(user, msg, f"👥 {config.REF_PERCENT:g}% с покупок друзей\n\nВаша ссылка:\n{link}\n\nДрузей: {s}",
                   [[b("Отправить в Telegram", url=f"https://t.me/share/url?url={link}")],
                    [b("↩️ Профиль", "profile"), HOME]])
        elif cmd == "api":
            screen(user, msg, f"💼 API для реселлеров\n\nКлюч (никому не передавайте):\n{shop.api_key(uid)}\n\n"
                              f"GET {config.WEBAPP_URL}/reseller/products\nPOST {config.WEBAPP_URL}/reseller/order "
                              '{"product_id": 1}\nЗаголовок: X-Api-Key', [[b("↩️ Профиль", "profile"), HOME]])
        elif cmd == "services":
            screen(user, msg, "🔠 Услуги",
                   [[b("🎮 Пополнение Steam", "req:Пополнение Steam")],
                    [b("💳 Виртуальные карты", "soon")],
                    [b("⭐ Telegram Stars & Premium", "req:Stars и Premium")],
                    [b("🛡 VPN и прокси", "req:VPN и прокси")],
                    [b("📚 Каталог", "cat"), b("🏠 На главную", "home")]])
        elif cmd in ("help", "req", "sellers"):
            waiting[uid] = "support"
            title = {"help": "💬 Помощь", "req": f"Заявка: {arg}", "sellers": "💼 Продавцам"}[cmd]
            screen(user, msg, f"{title}\n\nОпишите вопрос одним сообщением. Пароли и коды не присылайте.", [[HOME]])
        elif cmd == "rate":
            oid, stars = map(int, arg.split(":"))
            shop.add_review(uid, oid, stars)
            waiting[uid] = f"review:{oid}"
            note = "Спасибо! Можно написать отзыв сообщением"
        elif cmd == "lang":
            note = "Пока доступен только русский"
        elif cmd == "soon":
            note = "Скоро"
        elif cmd == "nourl":
            note = "Магазин не настроен: укажите WEBAPP_URL"
    except shop.ShopError as e:
        note = str(e)
    except ValueError:
        note = "Кнопка устарела"
    tg.call("answerCallbackQuery", callback_query_id=cq["id"], text=note, show_alert=bool(note))


def admin(uid, cmd, args):
    """Команды администратора. True = команда обработана."""
    if cmd == "/confirm" and args.isdigit():
        tg.send(uid, "Зачислено" if shop.complete_payment(int(args)) else "Не найдено или уже оплачено")
    elif cmd == "/reply":
        to, _, text = args.partition(" ")
        if to.isdigit() and text:
            db.run("INSERT INTO support(user_id,from_admin,text,created) VALUES(?,1,?,?)", int(to), text, db.now())
            tg.send(int(to), f"💬 Поддержка:\n{text}")
    elif cmd == "/add":      # /add категория|название|подзаголовок|цена|#цвет|описание
        parts = [x.strip() for x in args.split("|")]
        if len(parts) == 6 and parts[3].isdigit() and int(parts[3]) > 0:
            pid = db.run("""INSERT INTO products(category,title,subtitle,price,color,description,icon,warranty)
                            VALUES(?,?,?,?,?,?,?,?)""", parts[0][:20], parts[1], parts[2], int(parts[3]),
                         parts[4], parts[5], parts[1][:1].upper(), "Гарантия 24 часа")
            tg.send(uid, f"Товар №{pid} добавлен. Склад: /stock {pid} и коды с новой строки")
        else:
            tg.send(uid, "/add категория|название|подзаголовок|цена|#цвет|описание")
    elif cmd == "/stock":    # /stock id, затем по одному коду на строке
        head, *codes = args.split("\n")
        codes = [c.strip() for c in codes if c.strip()]
        p = db.one("SELECT * FROM products WHERE id=?", int(head)) if head.strip().isdigit() else None
        if not p or not codes:
            tg.send(uid, "/stock ID\nкод1\nкод2")
            return True
        for c in codes:
            db.run("INSERT INTO stock(product_id,content) VALUES(?,?)", p["id"], c)
        for w in db.q("SELECT user_id FROM waitlist WHERE product_id=?", p["id"]):
            tg.send(w["user_id"], f"🔔 {p['title']} снова в наличии", [[b("Открыть", f"p:{p['id']}")]])
        db.run("DELETE FROM waitlist WHERE product_id=?", p["id"])
        tg.send(uid, f"Добавлено: {len(codes)}")
    else:
        return False
    return True


def on_message(m):
    if m.get("chat", {}).get("type") != "private":
        return
    uid, text = m["from"]["id"], m.get("text", "")
    name = m["from"].get("first_name", "")
    if "successful_payment" in m:
        sp = m["successful_payment"]
        shop.complete_payment(int(sp["invoice_payload"]), sp["telegram_payment_charge_id"])
        return
    cmd, _, args = text.partition(" ") if not text.startswith("/stock\n") else ("/stock", "", text[6:])
    if cmd == "/stock" and args.startswith("\n"):
        args = args[1:]
    if cmd == "/start":
        ref = args[4:] if args.startswith("ref_") else ""
        user = shop.ensure_user(uid, name, int(ref) if ref.isdigit() else None)
        waiting.pop(uid, None)
        home(user)
        return
    user = shop.ensure_user(uid, name)
    if cmd == "/paysupport":
        waiting[uid] = "support"
        tg.send(uid, "Опишите проблему с платежом одним сообщением.", [[HOME]])
        return
    if uid in config.ADMIN_IDS and admin(uid, cmd, args):
        return
    state = waiting.pop(uid, "")
    try:
        if state.startswith("amount:"):
            digits = text.replace(" ", "")
            if not digits.isdecimal():
                raise shop.ShopError("Нужно целое число")
            shop.create_payment(uid, state[7:], int(digits))
        elif state == "search":
            found = [p for p in shop.products() if text.lower() in f"{p['title']} {p['subtitle']}".lower()]
            tg.send(uid, "Нашлось:" if found else "Ничего не найдено", plist(user, found) + [[HOME]])
        elif state.startswith("review:"):
            db.run("UPDATE reviews SET text=? WHERE order_id=? AND user_id=?", text[:500], int(state[7:]), uid)
            tg.send(uid, "Отзыв сохранён", [[HOME]])
        elif state == "support":
            shop.support_message(uid, text)
            tg.send(uid, "Отправлено, ответим здесь.", [[HOME]])
        else:
            home(user)
    except shop.ShopError as e:
        waiting[uid] = state
        tg.send(uid, str(e), [[HOME]])


def on_update(u):
    if "callback_query" in u:
        on_callback(u["callback_query"])
    elif "message" in u:
        on_message(u["message"])
    elif "pre_checkout_query" in u:
        pq = u["pre_checkout_query"]
        p = db.one("SELECT * FROM payments WHERE id=?", int(pq["invoice_payload"]))
        ok = bool(p and p["status"] == "new" and p["user_id"] == pq["from"]["id"]
                  and pq["currency"] == "XTR" and p["total"] == pq["total_amount"])
        tg.call("answerPreCheckoutQuery", pre_checkout_query_id=pq["id"], ok=ok,
                error_message=None if ok else "Счёт устарел")


def poll():
    global bot_username
    me = tg.call("getMe")
    if not me:
        raise SystemExit("Не удалось подключиться: проверьте BOT_TOKEN и сеть")
    bot_username = me["username"]
    if config.WEBAPP_URL:
        tg.call("setChatMenuButton", menu_button={"type": "web_app", "text": "Магазин",
                                                   "web_app": {"url": config.WEBAPP_URL + "/"}})
    offset = 0
    while True:
        updates = tg.call("getUpdates", offset=offset, timeout=30, _timeout=40)
        if updates is None:
            time.sleep(3)
            continue
        for u in updates:
            offset = u["update_id"] + 1
            try:
                on_update(u)
            except Exception:
                logging.exception("Ошибка обработки апдейта")
