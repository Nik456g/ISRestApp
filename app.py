"""Окно авторизации и рабочие места трёх ролей."""
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal, InvalidOperation

from database import Database, ENTITY, hash_password, verify_password
from forms import Form, OrderForm

ROLES = ("Администратор", "Официант", "Повар")

class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.db = Database(); self.user = None
        self.title("Управление заказами в ресторане"); self.geometry("1000x640"); self.minsize(800, 500)
        self.login_screen()

    def error(self, exc):
        messagebox.showerror("Ошибка", f"Операция не выполнена. Проверьте подключение и структуру RestaurantDB.\n\n{exc}", parent=self)

    def clear(self):
        for child in self.winfo_children(): child.destroy()

    def login_screen(self):
        self.clear(); self.geometry("410x260"); box = ttk.Frame(self, padding=24); box.pack(expand=True)
        ttk.Label(box, text="Информационная система ресторана", font=("TkDefaultFont", 12, "bold")).pack(pady=12)
        form = ttk.Frame(box); form.pack()
        ttk.Label(form, text="Логин").grid(row=0, column=0, padx=6, pady=6, sticky="w")
        self.login = ttk.Entry(form, width=28); self.login.grid(row=0, column=1, pady=6)
        ttk.Label(form, text="Пароль").grid(row=1, column=0, padx=6, pady=6, sticky="w")
        self.password = ttk.Entry(form, width=28, show="*"); self.password.grid(row=1, column=1, pady=6)
        ttk.Button(box, text="Войти", command=self.authenticate).pack(pady=12)
        self.password.bind("<Return>", lambda _e: self.authenticate()); self.login.focus_set()

    def authenticate(self):
        try: user = self.db.user(self.login.get().strip())
        except Exception as e: return self.error(e)
        if not user: return messagebox.showerror("Вход", "Пользователь не найден.", parent=self)
        valid, upgrade = verify_password(self.password.get(), user["ПарольХеш"])
        if not valid: return messagebox.showerror("Вход", "Неверный логин или пароль.", parent=self)
        if user["Роль"] not in ROLES: return messagebox.showerror("Вход", "Неизвестная роль пользователя.", parent=self)
        if upgrade:
            try: self.db.update_hash(user["КодПользователя"], hash_password(self.password.get()))
            except Exception: pass
        self.user = user; self.workspace()

    def tree(self, parent, columns, widths=None):
        frame = ttk.Frame(parent); frame.pack(fill="both", expand=True)
        view = ttk.Treeview(frame, columns=columns, show="headings")
        for i, col in enumerate(columns):
            view.heading(col, text=col); view.column(col, width=(widths or [130]*len(columns))[i], anchor="center")
        bar = ttk.Scrollbar(frame, orient="vertical", command=view.yview); view.configure(yscrollcommand=bar.set)
        view.pack(side="left", fill="both", expand=True); bar.pack(side="right", fill="y")
        return view

    def workspace(self):
        self.clear(); self.geometry("1000x640")
        head = ttk.Frame(self, padding=8); head.pack(fill="x")
        ttk.Label(head, text=f"{self.user['ФИО']} — {self.user['Роль']}", font=("TkDefaultFont", 10, "bold")).pack(side="left")
        ttk.Button(head, text="Обновить", command=self.refresh).pack(side="right", padx=4)
        ttk.Button(head, text="Выйти", command=self.login_screen).pack(side="right", padx=4)
        self.body = ttk.Frame(self, padding=8); self.body.pack(fill="both", expand=True)
        role = self.user["Роль"]
        if role == "Администратор": self.admin_screen()
        elif role == "Официант": self.waiter_screen()
        else: self.cook_screen()

    def admin_screen(self):
        self.tabs = ttk.Notebook(self.body); self.tabs.pack(fill="both", expand=True); self.views = {}
        self.admin_kinds = ["Пользователи", "Столики", "Категории", "Блюда"]
        columns = {"Пользователи": ("Код", "ФИО", "Логин", "Роль"), "Столики": ("Код", "Номер", "Мест"),
                   "Категории": ("Код", "Название"), "Блюда": ("Код", "Категория", "Название", "Описание", "Цена", "Доступно")}
        for kind in self.admin_kinds:
            tab = ttk.Frame(self.tabs, padding=7); self.tabs.add(tab, text=kind)
            self.views[kind] = self.tree(tab, columns[kind])
            actions = ttk.Frame(tab); actions.pack(fill="x", pady=7)
            for label, fn in [("Добавить", lambda k=kind: self.edit_entity(k)),
                              ("Изменить", lambda k=kind: self.edit_entity(k, True)),
                              ("Удалить", lambda k=kind: self.delete_entity(k))]:
                ttk.Button(actions, text=label, command=fn).pack(side="left", padx=3)
        tab = ttk.Frame(self.tabs, padding=7); self.tabs.add(tab, text="Заказы")
        self.views["Заказы"] = self.tree(tab, ("Код", "Столик", "Посетители", "Статус", "Дата", "Официант"))
        self.refresh()

    def entity_form(self, kind, row=None):
        if kind == "Пользователи":
            fields = [("ФИО", "ФИО", "entry", None), ("Логин", "Логин", "entry", None),
                      ("Пароль", "Пароль (при изменении пусто — без изменения)", "password", None), ("Роль", "Роль", "combo", ROLES)]
            values = row or {}
        elif kind == "Столики":
            fields = [("Номер", "Номер столика", "entry", None), ("Мест", "Количество мест", "entry", None)]; values = row or {}
        elif kind == "Категории":
            fields = [("Название", "Название категории", "entry", None)]; values = row or {}
        else:
            cats = self.db.categories(); mapping = {str(c["КодКатегории"]): c["Название"] for c in cats}
            fields = [("КодКатегории", "Код категории", "combo", list(mapping)), ("Название", "Название блюда", "entry", None),
                      ("Описание", "Описание", "entry", None), ("Цена", "Цена", "entry", None),
                      ("ДоступноДляЗаказа", "Доступно (1/0)", "combo", ["1", "0"])]
            values = row or {}
        form = Form(self, kind, fields, values); self.wait_window(form); return form.result

    def edit_entity(self, kind, editing=False):
        view = self.views[kind]; selected = view.selection()
        row = None; key = None
        if editing:
            if not selected: return messagebox.showwarning(kind, "Выберите запись.", parent=self)
            key = int(selected[0]); row = next((r for r in self.db.admin_list(kind) if r[ENTITY[kind]["key"]] == key), None)
            if kind == "Блюда" and row: row["ДоступноДляЗаказа"] = str(int(row["ДоступноДляЗаказа"]))
        data = self.entity_form(kind, row)
        if not data: return
        try:
            if kind == "Пользователи":
                pwd = hash_password(data["Пароль"]) if data["Пароль"] else ""
                if not data["ФИО"] or not data["Логин"] or (not editing and not pwd): raise ValueError("Заполните ФИО, логин и пароль.")
                vals = [data["ФИО"], data["Логин"], pwd, data["Роль"]]
            elif kind == "Столики":
                vals = [int(data["Номер"]), int(data["Мест"])]
                if min(vals) <= 0: raise ValueError("Номер и количество мест должны быть больше нуля.")
            elif kind == "Категории": vals = [data["Название"]]
            else:
                price = Decimal(data["Цена"].replace(",", "."))
                vals = [int(data["КодКатегории"]), data["Название"], data["Описание"], price, int(data["ДоступноДляЗаказа"])]
                if price < 0: raise ValueError("Цена не может быть отрицательной.")
            self.db.admin_save(kind, key, vals); self.refresh()
        except (ValueError, InvalidOperation) as e: messagebox.showwarning(kind, str(e), parent=self)
        except Exception as e: self.error(e)

    def delete_entity(self, kind):
        selected = self.views[kind].selection()
        if not selected: return messagebox.showwarning(kind, "Выберите запись.", parent=self)
        key = int(selected[0])
        if kind == "Пользователи" and key == self.user["КодПользователя"]:
            return messagebox.showwarning(kind, "Нельзя удалить текущего пользователя.", parent=self)
        if messagebox.askyesno("Удаление", "Удалить выбранную запись?", parent=self):
            try: self.db.admin_delete(kind, key); self.refresh()
            except Exception as e: self.error(e)

    def waiter_screen(self):
        bar = ttk.Frame(self.body); bar.pack(fill="x", pady=(0, 7))
        ttk.Button(bar, text="Новый заказ", command=lambda: OrderForm(self)).pack(side="left", padx=3)
        ttk.Button(bar, text="Завершить", command=lambda: self.change_status("Завершён")).pack(side="left", padx=3)
        ttk.Button(bar, text="Отменить", command=lambda: self.change_status("Отменён")).pack(side="left", padx=3)
        self.order_view = self.tree(self.body, ("Код", "Столик", "Посетители", "Статус", "Дата", "Официант"))
        self.order_view.bind("<<TreeviewSelect>>", self.details)
        self.detail = tk.Text(self.body, height=5, wrap="word"); self.detail.pack(fill="x", pady=6)
        self.refresh()

    def cook_screen(self):
        bar = ttk.Frame(self.body); bar.pack(fill="x", pady=(0, 7))
        ttk.Button(bar, text="Начать приготовление", command=lambda: self.change_status("Готовится")).pack(side="left", padx=3)
        ttk.Button(bar, text="Готов", command=lambda: self.change_status("Готов")).pack(side="left", padx=3)
        self.order_view = self.tree(self.body, ("Код", "Столик", "Посетители", "Статус", "Дата", "Официант"))
        self.order_view.bind("<<TreeviewSelect>>", self.details)
        self.detail = tk.Text(self.body, height=6, wrap="word"); self.detail.pack(fill="x", pady=6)
        self.refresh()

    def details(self, _event=None):
        selected = self.order_view.selection()
        if not selected: return
        try: rows = self.db.order_items(int(selected[0]))
        except Exception as e: return self.error(e)
        total = sum((Decimal(r["Сумма"]) for r in rows), Decimal("0"))
        text = "\n".join(f"{r['Название']} — {r['Количество']} × {Decimal(r['ЦенаНаМоментЗаказа']):.2f} = {Decimal(r['Сумма']):.2f} руб." for r in rows)
        self.detail.delete("1.0", "end"); self.detail.insert("1.0", text + f"\n\nИтого: {total:.2f} руб.")

    def change_status(self, status):
        selected = self.order_view.selection()
        if not selected: return messagebox.showwarning("Заказы", "Выберите заказ.", parent=self)
        try: self.db.set_status(int(selected[0]), status); self.refresh()
        except Exception as e: messagebox.showerror("Статус заказа", str(e), parent=self)

    def refresh(self):
        try:
            if self.user["Роль"] == "Администратор":
                for kind, view in self.views.items():
                    rows = self.db.orders() if kind == "Заказы" else self.db.admin_list(kind)
                    view.delete(*view.get_children())
                    for row in rows:
                        if kind == "Заказы": vals = (row["КодЗаказа"], row["Столик"], row["КоличествоПосетителей"], row["Статус"], row["ДатаСоздания"], row["Официант"]); key = row["КодЗаказа"]
                        else:
                            key = row[ENTITY[kind]["key"]]
                            if kind == "Блюда":
                                vals = (key, row["Категория"], row["Название"], row["Описание"] or "",
                                        f"{Decimal(row['Цена']):.2f}", "Да" if row["ДоступноДляЗаказа"] else "Нет")
                            else:
                                vals = tuple(row.values())
                        view.insert("", "end", iid=str(key), values=vals)
            else:
                rows = self.db.orders(kitchen=self.user["Роль"] == "Повар")
                view = self.order_view; view.delete(*view.get_children())
                if self.user["Роль"] == "Повар": rows = [r for r in rows if r["Статус"] in ("Новый", "Готовится")]
                for r in rows:
                    view.insert("", "end", iid=str(r["КодЗаказа"]), values=(r["КодЗаказа"],r["Столик"],r["КоличествоПосетителей"],r["Статус"],r["ДатаСоздания"],r["Официант"]))
        except Exception as e: self.error(e)
