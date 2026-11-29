"""Окно настройки: страна, область, населённый пункт (подпись) и группа."""
import threading
import tkinter as tk
from tkinter import ttk

from . import core, regions

LIGHT_BG = "#f4f6fa"


class SetupDialog(tk.Toplevel):
    def __init__(self, root, settings, first_run):
        super().__init__(root)
        self.result = None
        self.first_run = first_run
        self.checking = False
        self.title("Добро пожаловать" if first_run else "Настройки")
        self.configure(bg=LIGHT_BG)
        self.resizable(False, False)
        self.attributes("-topmost", True)

        country = settings.get("country") or "UA"
        if country not in regions.COUNTRIES:
            country = "UA"
        self.country_code = country
        reg = regions.region_by_id(country, settings.get("region_id"))

        self.v_country = tk.StringVar(value=regions.COUNTRIES[country])
        self.v_region = tk.StringVar(value=reg[1] if reg else "")
        self.v_place = tk.StringVar(value=settings.get("place", ""))
        self.v_group = tk.StringVar(value=settings.get("group") or "")
        self.v_url = tk.StringVar(value="")
        self.v_status = tk.StringVar(value="")

        pad = dict(padx=18)
        head = ("Привет! Выберите, где вы живёте, и утилита покажет график "
                "отключений света для вашей группы." if first_run
                else "Измените область или группу — график загрузится заново.")
        tk.Label(self, text=head, bg=LIGHT_BG, fg="#1f2a3d", wraplength=380,
                 justify="left", font=("Segoe UI", 10)).pack(anchor="w", pady=(16, 8), **pad)

        form = tk.Frame(self, bg=LIGHT_BG)
        form.pack(fill="x", **pad)
        form.columnconfigure(1, weight=1)

        def row(i, text):
            tk.Label(form, text=text, bg=LIGHT_BG, fg="#1f2a3d",
                     font=("Segoe UI", 10)).grid(row=i, column=0, sticky="w", pady=5)

        row(0, "Страна")
        self.cb_country = ttk.Combobox(
            form, textvariable=self.v_country, state="readonly", width=30,
            values=list(regions.COUNTRIES.values()))
        self.cb_country.grid(row=0, column=1, sticky="ew", padx=(12, 0))

        row(1, "Область")
        self.cb_region = ttk.Combobox(
            form, textvariable=self.v_region, state="readonly", width=30,
            values=[r[1] for r in regions.regions_of(country)])
        self.cb_region.grid(row=1, column=1, sticky="ew", padx=(12, 0))

        row(2, "Группа (очередь)")
        self.cb_group = ttk.Combobox(
            form, textvariable=self.v_group, state="readonly", width=30,
            values=regions.GROUPS)
        self.cb_group.grid(row=2, column=1, sticky="ew", padx=(12, 0))

        row(3, "Мой город / село")
        self.e_place = ttk.Entry(form, textvariable=self.v_place, width=33)
        self.e_place.grid(row=3, column=1, sticky="ew", padx=(12, 0))

        tk.Label(
            self, bg=LIGHT_BG, fg="#5b667a", wraplength=380, justify="left",
            font=("Segoe UI", 9),
            text=("Сайт делит графики по областям и группам, отдельных страниц "
                  "городов на нём нет. Свою группу узнайте у облэнерго по адресу. "
                  "Поле «Мой город / село» необязательное — это просто подпись."),
        ).pack(anchor="w", pady=(8, 4), **pad)

        tk.Label(self, text="Страница графика:", bg=LIGHT_BG, fg="#5b667a",
                 font=("Segoe UI", 9)).pack(anchor="w", **pad)
        ttk.Entry(self, textvariable=self.v_url, state="readonly",
                  width=52).pack(anchor="w", pady=(0, 6), **pad)

        self.lbl_status = tk.Label(
            self, textvariable=self.v_status, bg=LIGHT_BG, fg="#5b667a",
            wraplength=380, justify="left", font=("Segoe UI", 9, "bold"))
        self.lbl_status.pack(anchor="w", **pad)

        btns = tk.Frame(self, bg=LIGHT_BG)
        btns.pack(fill="x", pady=(10, 16), **pad)
        self.btn_check = ttk.Button(btns, text="Проверить", command=self.check)
        self.btn_check.pack(side="left")
        ttk.Button(btns, text="Сохранить", command=self.save).pack(side="right")
        ttk.Button(btns, text="Отмена", command=self.cancel).pack(side="right", padx=(0, 8))

        for v in (self.v_region, self.v_group):
            v.trace_add("write", lambda *a: self.refresh_url())
        self.refresh_url()
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        try:
            self.grab_set()
        except tk.TclError:
            pass

    # --- выбор -> адрес ---
    def selection(self):
        reg = regions.region_by_name(self.country_code, self.v_region.get())
        group = self.v_group.get()
        return (reg[0] if reg else ""), group

    def refresh_url(self):
        rid, group = self.selection()
        self.v_url.set(regions.page_url(self.country_code, rid, group))
        self.set_status("", None)

    def set_status(self, text, color):
        self.v_status.set(text)
        if color:
            self.lbl_status.config(fg=color)

    # --- проверка страницы ---
    def check(self):
        url = self.v_url.get()
        if not url:
            self.set_status("Сначала выберите область и группу", "#b3261e")
            return
        if self.checking:
            return
        self.checking = True
        self.set_status("Проверяю…", "#5b667a")
        self.btn_check.config(state="disabled")
        threading.Thread(target=self._check_worker, args=(url,), daemon=True).start()

    def _check_worker(self, url):
        try:
            data = core.normalize(core.parse_payload(core.fetch_html(url)))
            msg, color = f"✔ График найден (на {data['today_date']})", "#1b7f4b"
        except Exception as e:
            msg, color = f"✖ Не получилось: {type(e).__name__}: {e}", "#b3261e"
        try:
            self.after(0, lambda: self._check_done(url, msg, color))
        except tk.TclError:
            pass

    def _check_done(self, url, msg, color):
        self.checking = False
        self.btn_check.config(state="normal")
        if url == self.v_url.get():       # выбор мог измениться за это время
            self.set_status(msg, color)

    # --- кнопки ---
    def save(self):
        rid, group = self.selection()
        if not rid:
            self.set_status("Выберите область", "#b3261e")
            return
        if not group:
            self.set_status("Выберите группу", "#b3261e")
            return
        self.result = {
            "country": self.country_code,
            "region_id": rid,
            "group": group,
            "place": self.v_place.get().strip(),
        }
        self.destroy()

    def cancel(self):
        self.result = None
        self.destroy()


def run_setup(root, settings, first_run):
    """Показывает окно настройки и ждёт. Возвращает новые настройки или None."""
    dlg = SetupDialog(root, settings, first_run)
    root.wait_window(dlg)
    return dlg.result
