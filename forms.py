"""Две стандартные формы Tkinter: универсальная форма записи и заказа."""
import tkinter as tk
from tkinter import ttk, messagebox
from decimal import Decimal

class Form(tk.Toplevel):
    def __init__(self, parent, title, fields, values=None):
        super().__init__(parent)
        self.title(title); self.resizable(False, False); self.result = None
        self.vars = {}; values = values or {}
        box = ttk.Frame(self, padding=12); box.pack(fill="both", expand=True)
        for i, (key, label, kind, options) in enumerate(fields):
            ttk.Label(box, text=label).grid(row=i, column=0, sticky="w", padx=5, pady=5)
            var = tk.StringVar(value=str(values.get(key, "") or "")); self.vars[key] = var
            if kind == "combo":
                w = ttk.Combobox(box, textvariable=var, values=options, state="readonly", width=32)
            else:
                w = ttk.Entry(box, textvariable=var, width=35, show="*" if kind == "password" else "")
            w.grid(row=i, column=1, padx=5, pady=5)
        buttons = ttk.Frame(box); buttons.grid(row=len(fields), column=0, columnspan=2, sticky="e", pady=8)
        ttk.Button(buttons, text="Сохранить", command=self.accept).pack(side="left", padx=4)
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(side="left", padx=4)
        self.transient(parent); self.grab_set(); self.wait_visibility(); self.focus_set()

    def accept(self):
        self.result = {k: v.get().strip() for k, v in self.vars.items()}; self.destroy()

class OrderForm(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app); self.app = app; self.title("Новый заказ"); self.geometry("740x500")
        self.cart = {}; self.tables = {}; self.dishes = {}
        top = ttk.LabelFrame(self, text="Данные заказа", padding=8); top.pack(fill="x", padx=8, pady=8)
        ttk.Label(top, text="Столик").grid(row=0, column=0, padx=5)
        self.table = ttk.Combobox(top, state="readonly", width=30); self.table.grid(row=0, column=1, padx=5)
        ttk.Label(top, text="Посетителей").grid(row=0, column=2, padx=5)
        self.guests = ttk.Entry(top, width=6); self.guests.insert(0, "1"); self.guests.grid(row=0, column=3)
        add = ttk.LabelFrame(self, text="Добавить блюдо", padding=8); add.pack(fill="x", padx=8)
        self.dish = ttk.Combobox(add, state="readonly", width=48); self.dish.grid(row=0, column=0, padx=5)
        self.qty = ttk.Spinbox(add, from_=1, to=99, width=5); self.qty.grid(row=0, column=1, padx=5)
        ttk.Button(add, text="Добавить", command=self.add).grid(row=0, column=2, padx=5)
        self.tree = ttk.Treeview(self, columns=("Блюдо", "Кол-во", "Цена", "Сумма"), show="headings", height=11)
        for c, w in zip(("Блюдо", "Кол-во", "Цена", "Сумма"), (330, 90, 100, 110)):
            self.tree.heading(c, text=c); self.tree.column(c, width=w, anchor="center")
        self.tree.pack(fill="both", expand=True, padx=8, pady=8)
        bottom = ttk.Frame(self, padding=8); bottom.pack(fill="x")
        self.total = tk.StringVar(value="Итого: 0.00 руб.")
        ttk.Label(bottom, textvariable=self.total).pack(side="left")
        ttk.Button(bottom, text="Удалить позицию", command=self.remove).pack(side="right", padx=4)
        ttk.Button(bottom, text="Сохранить заказ", command=self.save).pack(side="right", padx=4)
        self.load()

    def load(self):
        try:
            rows = self.app.db.tables(True); menu = self.app.db.menu()
        except Exception as e:
            self.app.error(e); self.destroy(); return
        self.tables = {f"№{r['Номер']} (мест: {r['Мест']})": r for r in rows}
        self.table["values"] = list(self.tables)
        if self.table["values"]: self.table.current(0)
        self.dishes = {f"{r['Название']} — {Decimal(r['Цена']):.2f}": r for r in menu}
        self.dish["values"] = list(self.dishes)
        if self.dish["values"]: self.dish.current(0)

    def add(self):
        row = self.dishes.get(self.dish.get())
        if not row: return messagebox.showwarning("Заказ", "Выберите блюдо.", parent=self)
        try: qty = int(self.qty.get()); assert qty > 0
        except (ValueError, AssertionError): return messagebox.showwarning("Заказ", "Количество должно быть больше нуля.", parent=self)
        ident = row["КодБлюда"]
        if ident not in self.cart:
            self.cart[ident] = {"id": ident, "name": row["Название"], "price": Decimal(row["Цена"]), "qty": 0}
        self.cart[ident]["qty"] += qty; self.refresh()

    def remove(self):
        selected = self.tree.selection()
        if selected: self.cart.pop(int(selected[0]), None); self.refresh()

    def refresh(self):
        self.tree.delete(*self.tree.get_children()); total = Decimal("0")
        for ident, item in self.cart.items():
            amount = item["price"] * item["qty"]; total += amount
            self.tree.insert("", "end", iid=str(ident), values=(item["name"], item["qty"], f"{item['price']:.2f}", f"{amount:.2f}"))
        self.total.set(f"Итого: {total:.2f} руб.")

    def save(self):
        table = self.tables.get(self.table.get())
        try: guests = int(self.guests.get())
        except ValueError: return messagebox.showwarning("Заказ", "Введите количество посетителей.", parent=self)
        if not table: return messagebox.showwarning("Заказ", "Нет свободных столиков.", parent=self)
        if guests < 1 or guests > int(table["Мест"]):
            return messagebox.showwarning("Заказ", "Проверьте количество посетителей и вместимость столика.", parent=self)
        if not self.cart: return messagebox.showwarning("Заказ", "Добавьте хотя бы одно блюдо.", parent=self)
        try:
            number = self.app.db.create_order(table["КодСтолика"], self.app.user["КодПользователя"], guests, list(self.cart.values()))
            messagebox.showinfo("Заказ", f"Создан заказ №{number}.", parent=self)
            self.destroy(); self.app.refresh()
        except Exception as e: self.app.error(e)

