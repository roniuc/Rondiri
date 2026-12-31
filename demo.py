"""Демо-товары. Замените на свои (или добавляйте через /add в боте)."""
import db

ITEMS = [
    ("Игры", "Game Key", "Код активации", 499, "#0f9f7f", "G", 8),
    ("Подписки", "Cloud Storage", "Код на 1 месяц", 299, "#d96c47", "C", 5),
    ("Подписки", "Music Plus", "Код на 1 месяц", 149, "#27b35a", "M", 4),
    ("Карты", "Gift Card", "Номинал 1000 ₽", 1050, "#7457e8", "★", 3),
    ("Софт", "Antivirus", "Лицензия на 1 год", 890, "#2787d8", "A", 0),
]

if __name__ == "__main__":
    db.init()
    if db.one("SELECT 1 x FROM products"):
        raise SystemExit("В базе уже есть товары")
    for cat, title, sub, price, color, icon, n in ITEMS:
        pid = db.run("""INSERT INTO products(category,title,subtitle,description,price,color,icon,warranty)
                        VALUES(?,?,?,?,?,?,?,?)""", cat, title, sub, "Демонстрационный товар.", price,
                     color, icon, "Гарантия 24 часа")
        for i in range(n):
            db.run("INSERT INTO stock(product_id,content) VALUES(?,?)", pid, f"DEMO-{pid}-{i + 1}")
    print("Готово")
