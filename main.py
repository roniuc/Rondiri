import logging
import threading
import time

import bot
import config
import db
import shop
import web


def background():
    while True:
        try:
            shop.pay_referrals()
            shop.check_crypto()
        except Exception:
            logging.exception("Фоновая задача")
        time.sleep(15)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if not config.BOT_TOKEN:
        raise SystemExit("Заполните BOT_TOKEN в файле .env")
    db.init()
    server = web.serve()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=background, daemon=True).start()
    bot.poll()
