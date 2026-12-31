"""Настройки из переменных окружения или файла .env"""
import os
from pathlib import Path

ROOT = Path(__file__).parent
if (ROOT / ".env").exists():
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_BASE = os.getenv("API_BASE", "https://api.telegram.org")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
SHOP_NAME = os.getenv("SHOP_NAME", "Nova Market")
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")   # https://ваш-домен
HOST = os.getenv("HOST", "127.0.0.1")
PORT = int(os.getenv("PORT", "8080"))
DB_PATH = os.getenv("DB_PATH", str(ROOT / "shop.db"))
CRYPTOBOT_TOKEN = os.getenv("CRYPTOBOT_TOKEN", "")
CRYPTOBOT_API = os.getenv("CRYPTOBOT_API", "https://pay.crypt.bot/api")
USD_RATE = float(os.getenv("USD_RATE", "80"))          # курс для показа цен в $
REF_PERCENT = float(os.getenv("REF_PERCENT", "1.5"))
REF_HOLD_MIN = int(os.getenv("REF_HOLD_MIN", "30"))
MIN_TOPUP, MAX_TOPUP = 50, 100_000

# id: (название, комиссия %, минимум ₽, тип). manual = подтверждает админ (/confirm)
METHODS = {
    "sbp":       ("СБП", 4.5, 50, "manual"),
    "card_ru":   ("Карта РФ или СБП", 4.0, 50, "manual"),
    "card_int":  ("Зарубежная карта", 0.0, 500, "manual"),
    "cryptobot": ("CryptoBot", 4.0, 50, "cryptobot"),
    "xrocket":   ("xRocket", 4.0, 50, "manual"),
    "cryptoway": ("Другая криптовалюта", 4.0, 200, "manual"),
    "stars":     ("Telegram Stars", 0.0, 50, "stars"),
}
