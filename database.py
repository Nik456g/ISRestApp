"""Подключение и запросы к существующей RestaurantDB, а также функции паролей."""
import os
from pathlib import Path
import hashlib
import hmac
import pyodbc
from contextlib import closing

ROOT = Path(__file__).resolve().parent
for _line in (ROOT / ".env").read_text(encoding="utf-8-sig").splitlines() if (ROOT / ".env").exists() else []:
    _line = _line.strip()
    if _line and not _line.startswith("#") and "=" in _line:
        _key, _value = _line.split("=", 1)
        os.environ.setdefault(_key.strip(), _value.strip().strip('"').strip("'"))

DRIVER = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
SERVER = os.getenv("DB_SERVER", r"localhost")
DATABASE = os.getenv("DB_NAME", "RestaurantDB")
AUTH = os.getenv("DB_AUTH", "windows").lower()
USER = os.getenv("DB_USER", "")
PASSWORD = os.getenv("DB_PASSWORD", "")
ENCRYPT = os.getenv("DB_ENCRYPT", "yes")
TRUST_CERT = os.getenv("DB_TRUST_CERT", "yes")
ITERATIONS = 240_000

def connection_string():
    parts = [f"DRIVER={{{DRIVER}}}", f"SERVER={SERVER}", f"DATABASE={DATABASE}",
             f"Encrypt={ENCRYPT}", f"TrustServerCertificate={TRUST_CERT}"]
    if AUTH == "sql":
        if not USER: raise ValueError("Укажите DB_USER в файле .env")
        parts += [f"UID={USER}", f"PWD={PASSWORD}"]
    else: parts.append("Trusted_Connection=yes")
    return ";".join(parts) + ";"

def hash_password(password):
    if not password: raise ValueError("Пароль не может быть пустым.")
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${salt.hex()}${digest.hex()}"

def verify_password(password, stored):
    try:
        prefix, rounds, salt, digest = stored.split("$", 3)
        if prefix == "pbkdf2_sha256":
            actual = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(rounds)).hex()
            return hmac.compare_digest(actual, digest), False
    except (ValueError, TypeError, AttributeError): pass
    if stored and len(stored) == 64:
        actual = hashlib.sha256(password.encode()).hexdigest()
        if hmac.compare_digest(actual.lower(), stored.lower()): return True, True
    return False, False

ENTITY = {
    "Пользователи": {
        "key": "КодПользователя", "fields": ["ФИО", "Логин", "ПарольХеш", "Роль"],
        "select": "SELECT КодПользователя, ФИО, Логин, Роль FROM dbo.Пользователи ORDER BY ФИО",
    },
    "Столики": {
        "key": "КодСтолика", "fields": ["Номер", "Мест"],
        "select": "SELECT КодСтолика, Номер, Мест FROM dbo.Столики ORDER BY Номер",
    },
    "Категории": {
        "table": "КатегорииМеню", "key": "КодКатегории", "fields": ["Название"],
        "select": "SELECT КодКатегории, Название FROM dbo.КатегорииМеню ORDER BY Название",
    },
    "Блюда": {
        "key": "КодБлюда", "fields": ["КодКатегории", "Название", "Описание", "Цена", "ДоступноДляЗаказа"],
        "select": """SELECT d.КодБлюда, d.КодКатегории, c.Название AS Категория,
                       d.Название, d.Описание, d.Цена, d.ДоступноДляЗаказа
                       FROM dbo.Блюда d JOIN dbo.КатегорииМеню c
                       ON c.КодКатегории=d.КодКатегории ORDER BY d.Название""",
    },
}

class Database:
    def connect(self):
        return pyodbc.connect(connection_string(), timeout=7)

    def rows(self, sql, params=()):
        with closing(self.connect()) as con:
            cur = con.cursor()
            cur.execute(sql, params)
            names = [c[0] for c in cur.description] if cur.description else []
            return [dict(zip(names, row)) for row in cur.fetchall()] if names else []

    def execute(self, sql, params=()):
        with closing(self.connect()) as con:
            cur = con.cursor()
            cur.execute(sql, params)
            con.commit()
            return cur.rowcount

    def test(self):
        return self.rows("SELECT @@SERVERNAME AS Сервер, DB_NAME() AS База")[0]

    def user(self, login):
        data = self.rows("""SELECT КодПользователя, ФИО, Логин, ПарольХеш, Роль
                           FROM dbo.Пользователи WHERE Логин=?""", (login,))
        return data[0] if data else None

    def update_hash(self, user_id, value):
        self.execute("UPDATE dbo.Пользователи SET ПарольХеш=? WHERE КодПользователя=?", (value, user_id))

    def tables(self, free_only=False):
        sql = "SELECT s.КодСтолика, s.Номер, s.Мест FROM dbo.Столики s"
        if free_only:
            sql += """ WHERE NOT EXISTS (SELECT 1 FROM dbo.Заказы o
                       WHERE o.КодСтолика=s.КодСтолика
                       AND o.Статус NOT IN (N'Завершён',N'Отменён'))"""
        return self.rows(sql + " ORDER BY s.Номер")

    def categories(self):
        return self.rows("SELECT КодКатегории, Название FROM dbo.КатегорииМеню ORDER BY Название")

    def menu(self, available=True):
        sql = """SELECT d.КодБлюда,d.КодКатегории,c.Название AS Категория,
                 d.Название,d.Описание,d.Цена,d.ДоступноДляЗаказа
                 FROM dbo.Блюда d JOIN dbo.КатегорииМеню c ON c.КодКатегории=d.КодКатегории"""
        if available:
            sql += " WHERE d.ДоступноДляЗаказа=1"
        return self.rows(sql + " ORDER BY d.Название")

    def orders(self, active=False, kitchen=False):
        sql = """SELECT o.КодЗаказа,s.Номер AS Столик,o.КоличествоПосетителей,
                 o.Статус,o.ДатаСоздания,u.ФИО AS Официант
                 FROM dbo.Заказы o JOIN dbo.Столики s ON s.КодСтолика=o.КодСтолика
                 JOIN dbo.Пользователи u ON u.КодПользователя=o.КодОфицианта"""
        if kitchen:
            sql += " WHERE o.Статус IN (N'Новый',N'Готовится')"
        elif active:
            sql += " WHERE o.Статус NOT IN (N'Завершён',N'Отменён')"
        return self.rows(sql + " ORDER BY o.ДатаСоздания DESC")

    def order_items(self, order_id):
        return self.rows("""SELECT d.Название,p.Количество,p.ЦенаНаМоментЗаказа,
              CAST(p.Количество*p.ЦенаНаМоментЗаказа AS DECIMAL(12,2)) AS Сумма
              FROM dbo.ПозицииЗаказа p JOIN dbo.Блюда d ON d.КодБлюда=p.КодБлюда
              WHERE p.КодЗаказа=? ORDER BY d.Название""", (order_id,))

    def create_order(self, table_id, waiter_id, guests, items):
        if not items:
            raise ValueError("Добавьте хотя бы одно блюдо.")
        with closing(self.connect()) as con:
            cur = con.cursor()
            cur.execute("""INSERT INTO dbo.Заказы
                (КодСтолика,КодОфицианта,КоличествоПосетителей)
                OUTPUT INSERTED.КодЗаказа VALUES (?,?,?)""", (table_id, waiter_id, guests))
            order_id = cur.fetchone()[0]
            for item in items:
                cur.execute("""INSERT INTO dbo.ПозицииЗаказа
                    (КодЗаказа,КодБлюда,Количество,ЦенаНаМоментЗаказа)
                    VALUES (?,?,?,?)""",
                    (order_id,item["id"],item["qty"],item["price"]))
            con.commit()
            return order_id

    def set_status(self, order_id, status):
        transitions = {"Готовится": ("Новый",), "Готов": ("Готовится",),
                       "Завершён": ("Готов",), "Отменён": ("Новый", "Готовится", "Готов")}
        allowed = transitions.get(status)
        if not allowed:
            raise ValueError("Недопустимый статус.")
        marks = ",".join("?" for _ in allowed)
        count = self.execute(
            f"UPDATE dbo.Заказы SET Статус=?, ДатаИзменения=SYSDATETIME() "
            f"WHERE КодЗаказа=? AND Статус IN ({marks})", (status, order_id, *allowed))
        if count == 0:
            raise ValueError("Переход статуса невозможен: заказ уже изменён или находится в другом состоянии.")

    def admin_list(self, entity):
        return self.rows(ENTITY[entity]["select"])

    def admin_save(self, entity, key, values):
        spec = ENTITY[entity]
        table = spec.get("table", entity)
        fields = spec["fields"]
        if entity == "Пользователи" and not values[2] and key:
            fields, values = ["ФИО", "Логин", "Роль"], [values[0], values[1], values[3]]
        cols = ",".join(f"[{c}]" for c in fields)
        params = tuple(values)
        if key:
            assignments = ",".join(f"[{c}]=?" for c in fields)
            self.execute(f"UPDATE dbo.[{table}] SET {assignments} WHERE [{spec['key']}]=?", params + (key,))
        else:
            marks = ",".join("?" for _ in fields)
            self.execute(f"INSERT INTO dbo.[{table}] ({cols}) VALUES ({marks})", params)

    def admin_delete(self, entity, key):
        spec = ENTITY[entity]
        table = spec.get("table", entity)
        self.execute(f"DELETE FROM dbo.[{table}] WHERE [{spec['key']}]=?", (key,))

def create_demo_users():
    """Создаёт демонстрационные логины только при их отсутствии."""
    db = Database()
    for name, login, password, role in [("Администратор", "admin", "admin123", "Администратор"),
            ("Официант", "waiter", "waiter123", "Официант"), ("Повар", "cook", "cook123", "Повар")]:
        if not db.user(login):
            db.admin_save("Пользователи", None, [name, login, hash_password(password), role])
            print(f"Создан пользователь {login} / {password}")
        else:
            print(f"Пользователь {login} уже существует — пропуск")

if __name__ == "__main__":
    create_demo_users()
