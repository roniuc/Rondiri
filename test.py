"""python test.py — проверка логики с поддельным Telegram."""
import hashlib, hmac, json, threading, time, urllib.parse, urllib.request
import config
config.BOT_TOKEN, config.ADMIN_IDS, config.PORT, config.WEBAPP_URL = "1:test", {99}, 0, "https://x.test"
import tg
sent = []
tg.call = lambda method, _files=None, _timeout=0, **p: sent.append((method, p)) or {"message_id": 1, "photo": [{"file_id": "f"}]}
import bot, db, demo, shop, web
db.init(":memory:")
for cat, title, sub, price, color, icon, n in demo.ITEMS:
    pid = db.run("INSERT INTO products(category,title,subtitle,description,price,color,icon,warranty) VALUES(?,?,?,?,?,?,?,?)",
                 cat, title, sub, "Описание", price, color, icon, "Гарантия")
    for i in range(n):
        db.run("INSERT INTO stock(product_id,content) VALUES(?,?)", pid, f"CODE-{pid}-{i}")

def msg(uid, text):
    bot.on_update({"message": {"chat": {"type": "private"}, "from": {"id": uid}, "text": text}})
def press(uid, data):
    bot.on_update({"callback_query": {"id": "1", "from": {"id": uid}, "data": data, "message": {"message_id": 1}}})
def bal(uid):
    return db.one("SELECT balance FROM users WHERE id=?", uid)["balance"]

msg(1, "/start"); msg(2, "/start ref_1")
# все кнопки всех экранов отрабатывают без ошибок
for d in ["home","cat","c:Игры","hits","p:1","buy:1","wait","stock","search","topup","pm:sbp","pm:card_int","po:sbp",
          "orders","profile","cur","cur","ref","api","services","help","sellers","lang","soon","w:5"]:
    press(2, d)
# пополнение Stars зачисляется один раз
shop.create_payment(2, "stars", 2000)
pay = {"message": {"chat": {"type": "private"}, "from": {"id": 2}, "successful_payment": {"invoice_payload": "1", "telegram_payment_charge_id": "c1"}}}
bot.on_update(pay); bot.on_update(pay)
assert bal(2) == 2000
# комиссия и ручное подтверждение только админом
shop.create_payment(2, "sbp", 1000)
assert db.one("SELECT total FROM payments WHERE id=2")["total"] == 1045
msg(2, "/confirm 2"); assert bal(2) == 2000
msg(99, "/confirm 2"); assert bal(2) == 3000
# покупка, реферальные, нехватка денег откатывает всю корзину
press(2, "yes:1"); assert bal(2) == 2501
try:
    shop.buy(2, [4, 4, 4]); raise AssertionError
except shop.ShopError:
    pass
assert bal(2) == 2501
db.run("UPDATE ref_rewards SET due=0"); shop.pay_referrals(); shop.pay_referrals()
assert bal(1) == 7
msg(99, "/stock 5\nA\nB"); assert db.one("SELECT COUNT(*) n FROM stock WHERE product_id=5")["n"] == 2
press(2, "rate:1:5"); msg(2, "отлично")
# веб: подпись обязательна
srv = web.serve(); threading.Thread(target=srv.serve_forever, daemon=True).start()
data = {"auth_date": str(int(time.time())), "user": json.dumps({"id": 2})}
secret = hmac.new(b"WebAppData", b"1:test", hashlib.sha256).digest()
data["hash"] = hmac.new(secret, "\n".join(f"{k}={v}" for k, v in sorted(data.items())).encode(), hashlib.sha256).hexdigest()
def post(path, init):
    req = urllib.request.Request(f"http://127.0.0.1:{srv.server_port}{path}", b"{}", {"X-Init-Data": init})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req) as r: return r.status, json.load(r)
    except urllib.error.HTTPError as e: return e.code, None
assert post("/api/state", "user=%7B%22id%22%3A2%7D&hash=bad")[0] == 401
code, st = post("/api/state", urllib.parse.urlencode(data))
assert code == 200 and st["balance"] == 2501 and st["reviews"][0]["text"] == "отлично"
srv.shutdown()

if __name__ == "__main__":
    print("Все проверки пройдены")
    import sys
    if "--shots" in sys.argv:
        from playwright.sync_api import sync_playwright
        srv = web.serve(); threading.Thread(target=srv.serve_forever, daemon=True).start()
        with sync_playwright() as p:
            br = p.chromium.launch()
            pg = br.new_page(viewport={"width": 390, "height": 844})
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))
            pg.route("**/telegram-web-app.js", lambda r: r.fulfill(body=
                f"window.Telegram={{WebApp:{{initData:{json.dumps(urllib.parse.urlencode(data))},ready(){{}},expand(){{}}}}}}"))
            pg.goto(f"http://127.0.0.1:{srv.server_port}/"); pg.wait_for_selector("#hero h1")
            pg.screenshot(path=sys.argv[-1] + "/home.png")
            for name, sel in [("catalog", "nav [data-go=catalog]"), ("cart", "nav [data-go=cart]"),
                              ("orders", "nav [data-go=orders]"), ("balance", "header [data-sheet=balance]"),
                              ("topup", "#sheet [data-sheet=topup]")]:
                pg.click(sel); pg.screenshot(path=f"{sys.argv[-1]}/{name}.png")
            br.close()
        print("Ошибки JS:", errors)
