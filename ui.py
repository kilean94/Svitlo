"""Хмаринка-виджет, всплывающие уведомления, окно «график на сутки» и трей."""
import queue
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog

from . import core, regions, storage
from .cloud import (BG, GREEN, PAL, RED, TRANS, draw_bar, draw_cloud,
                    make_tray_icon)
from .setup import run_setup

try:  # значок в трее — необязательно (pip install pystray pillow)
    import pystray
    from PIL import Image  # noqa: F401  (проверка, что Pillow установлен)
    HAVE_TRAY = True
except Exception:
    HAVE_TRAY = False

REFRESH_MINUTES = 30
PRE_ALERT_MIN = 10          # за сколько минут предупреждать о событии
TOAST_SECONDS = 10
FG = "#e8eaed"
MUTED = "#9aa0a6"


class App:
    def __init__(self, root, settings):
        self.root = root
        self.cfg = settings
        self.url = ""
        self.compact = bool(self.cfg.get("compact"))
        self.data = None
        self.stale = False
        self.note = ""
        self.error = ""
        self.fetching_url = None
        self.timer = None
        self.prev_off = None
        self.alerted = set()
        self.last_key = None
        self.det = None
        self.toasts = []
        self.tray = None
        self.cmds = queue.Queue()

        root.overrideredirect(True)
        self.topmost = tk.BooleanVar(value=bool(self.cfg.get("topmost", True)))
        root.attributes("-topmost", self.topmost.get())
        self.transparent = True
        try:
            root.configure(bg=TRANS)
            root.attributes("-transparentcolor", TRANS)
        except tk.TclError:
            self.transparent = False
            root.configure(bg=BG)
        bg = TRANS if self.transparent else BG
        self.canvas = tk.Canvas(root, bg=bg, highlightthickness=0)
        self.canvas.pack()
        self.apply_size(first=True)

        self.canvas.bind("<ButtonPress-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", lambda e: self.persist())
        self.canvas.bind("<Double-Button-1>", lambda e: self.open_details())
        for b in ("<Button-3>", "<Button-2>"):
            self.canvas.bind(b, self.show_menu)

        self.auto_var = tk.BooleanVar(value=storage.autostart_enabled())
        self.menu = tk.Menu(root, tearoff=0)
        self.menu.add_command(label="График на сутки…", command=self.open_details)
        self.menu.add_command(label="Обновить", command=self.refresh)
        self.menu.add_command(label="Настройки (область, группа)…",
                              command=self.open_settings)
        self.menu.add_command(label="Данные из файла…", command=self.load_file)
        self.menu.add_separator()
        self.menu.add_command(label="Маленькая / большая", command=self.toggle_compact)
        self.menu.add_checkbutton(label="Поверх всех окон", variable=self.topmost,
                                  command=self.apply_topmost)
        self.menu.add_checkbutton(label="Запускать с Windows", variable=self.auto_var,
                                  command=self.toggle_autostart)
        self.menu.add_separator()
        if HAVE_TRAY:
            self.menu.add_command(label="Спрятать в трей", command=self.toggle_visible)
            self.start_tray()
        self.menu.add_command(label="Закрыть совсем", command=self.quit)

        self.set_target()
        self.tick()
        root.deiconify()

    # --- настройки / выбранная группа ---
    def label(self):
        place = (self.cfg.get("place") or "").strip()
        if place:
            return place
        r = regions.region_by_id(self.cfg.get("country"), self.cfg.get("region_id"))
        return r[1] if r else ""

    def set_target(self):
        """Применяет выбранные область/группу: адрес, кэш, первая загрузка."""
        self.url = regions.page_url(
            self.cfg.get("country"), self.cfg.get("region_id"), self.cfg.get("group"))
        self.data, self.stale = None, False
        self.note = self.error = ""
        self.prev_off = None
        self.alerted.clear()
        self.last_key = None
        payload, saved = storage.load_cache(self.url)
        if payload:
            self.apply(payload,
                       f"кэш от {datetime.fromtimestamp(saved):%d.%m %H:%M}")
        self.update_main()
        self.refresh()
        self.retitle_details()

    def open_settings(self):
        res = run_setup(self.root, self.cfg, first_run=False)
        if res:
            self.cfg.update(res)
            storage.save_settings(self.cfg)
            self.set_target()

    # --- трей ---
    def start_tray(self):
        put = self.cmds.put
        menu = pystray.Menu(
            pystray.MenuItem("Показать / спрятать хмаринку",
                             lambda icon, item: put("toggle"), default=True),
            pystray.MenuItem("График на сутки", lambda icon, item: put("details")),
            pystray.MenuItem("Настройки…", lambda icon, item: put("settings")),
            pystray.MenuItem("Обновить", lambda icon, item: put("refresh")),
            pystray.MenuItem("Закрыть совсем", lambda icon, item: put("quit")),
        )
        self.tray = pystray.Icon("svitlo", make_tray_icon(False), "Свет", menu)
        self.tray.run_detached()

    def update_tray(self, off, title):
        if not self.tray:
            return
        try:
            self.tray.icon = make_tray_icon(off)
            self.tray.title = title[:120]
        except Exception:
            pass

    def toggle_visible(self):
        if self.root.state() == "withdrawn":
            self.root.deiconify()
            self.root.attributes("-topmost", self.topmost.get())
        else:
            self.root.withdraw()

    def process_commands(self):
        while True:
            try:
                cmd = self.cmds.get_nowait()
            except queue.Empty:
                return
            if cmd == "toggle":
                self.toggle_visible()
            elif cmd == "details":
                self.open_details()
            elif cmd == "settings":
                self.open_settings()
            elif cmd == "refresh":
                self.refresh()
            elif cmd == "quit":
                self.quit()

    def quit(self):
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    # --- окно ---
    def apply_size(self, first=False):
        s = 0.5 if self.compact else 1.0
        self.s = s
        w, h = int(400 * s), int(300 * s)
        self.canvas.config(width=w, height=h)
        if first and self.cfg.get("x") is not None:
            x, y = self.cfg["x"], self.cfg["y"]
        elif first:
            x = self.root.winfo_screenwidth() - w - 30
            y = 50
        else:
            x, y = self.root.winfo_x(), self.root.winfo_y()
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.last_key = None

    def toggle_compact(self):
        self.compact = not self.compact
        self.apply_size()
        self.update_main()
        self.persist()

    def apply_topmost(self):
        self.root.attributes("-topmost", self.topmost.get())
        self.persist()

    def toggle_autostart(self):
        if not storage.set_autostart(self.auto_var.get()):
            self.auto_var.set(False)
            self.error = "автозапуск работает только в Windows"
            self.draw_details()

    def persist(self):
        self.cfg.update(x=self.root.winfo_x(), y=self.root.winfo_y(),
                        compact=self.compact, topmost=bool(self.topmost.get()))
        storage.save_settings(self.cfg)

    def on_press(self, e):
        self._dx = e.x_root - self.root.winfo_x()
        self._dy = e.y_root - self.root.winfo_y()

    def on_drag(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def show_menu(self, e):
        self.menu.tk_popup(e.x_root, e.y_root)

    # --- получение данных ---
    def refresh(self):
        url = self.url
        if not url or self.fetching_url == url:
            return
        self.fetching_url = url
        threading.Thread(target=self._worker, args=(url,), daemon=True).start()

    def _worker(self, url):
        try:
            payload = core.parse_payload(core.fetch_html(url))
            storage.save_cache(url, payload)
            stamp = f"обновлено {datetime.now():%H:%M}"
            self.root.after(0, lambda: self.on_payload(url, payload, stamp))
        except Exception as e:
            msg = f"{type(e).__name__}: {e}"
            self.root.after(0, lambda: self.on_error(url, msg))
        finally:
            self.root.after(0, lambda: self.fetch_done(url))

    def fetch_done(self, url):
        if self.fetching_url == url:
            self.fetching_url = None
        if self.timer is not None:
            self.root.after_cancel(self.timer)
        self.timer = self.root.after(REFRESH_MINUTES * 60 * 1000, self.refresh)

    def on_payload(self, url, payload, note):
        if url == self.url:            # настройки могли смениться за это время
            self.apply(payload, note)

    def on_error(self, url, msg):
        if url == self.url:
            self.error = f"нет связи: {msg[:80]}"
            self.draw_details()

    def load_file(self):
        path = filedialog.askopenfilename(
            title="Сохранённая страница графика",
            filetypes=[("HTML", "*.html *.htm"), ("Все файлы", "*.*")])
        if not path:
            return
        try:
            html = Path(path).read_text(encoding="utf-8", errors="replace")
            payload = core.parse_payload(html)
            storage.save_cache(self.url, payload)
            self.apply(payload, "из файла")
        except Exception as e:
            self.error = f"файл: {e}"
            self.draw_details()

    def apply(self, payload, note):
        data = core.normalize(payload)
        data, self.stale = core.align_to_today(
            data, datetime.now().strftime("%d.%m.%Y"))
        self.data = data
        self.note = note
        self.error = ""
        self.last_key = None
        self.update_main()
        self.draw_details()

    # --- основная хмаринка ---
    def now_minutes(self):
        n = datetime.now()
        return n.hour * 60 + n.minute + n.second / 60

    def update_main(self):
        if not self.data:
            texts = ("Загрузка…", "", "", None, False, None)
        elif self.stale:
            texts = ("Нет данных", "график устарел", "", None, True, None)
        else:
            now_m = self.now_minutes()
            off, ev = core.status_now(self.data, now_m)
            state = "Света нет" if off else "Свет есть"
            if ev is None:
                l2, l3 = "изменений не будет", ""
            else:
                ev_m, kind = ev
                word = "включения" if kind == "on" else "отключения"
                when = core.fmt_min(ev_m % 1440) + (" завтра" if ev_m >= 1440 else "")
                l2 = f"до {word}: {core.fmt_dur(ev_m - now_m)}"
                l3 = f"в {when}"
            texts = (state, l2, l3, self.data["today"], off, int(now_m))
        if texts == self.last_key:
            return
        self.last_key = texts
        state, l2, l3, intervals, off, now_i = texts
        group = self.cfg.get("group", "")
        self.update_tray(off, f"{self.label()}, группа {group}. {state}. {l2} {l3}".strip())
        kind = "off" if off else "on"
        pal = PAL[kind]
        s = self.s
        c = self.canvas
        draw_cloud(c, kind, s)
        if self.compact:
            c.create_text(200 * s, 145 * s, text=state, fill=pal["text"],
                          font=("Segoe UI", 11, "bold"))
            c.create_text(200 * s, 185 * s,
                          text=l2.replace("до ", "", 1) if l2 else "",
                          fill=pal["sub"], font=("Segoe UI", 8))
            return
        c.create_text(200, 140, text=state, fill=pal["text"],
                      font=("Segoe UI", 21, "bold"))
        c.create_text(200, 174, text=l2, fill=pal["sub"], font=("Segoe UI", 12))
        c.create_text(200, 198, text=l3, fill=pal["sub"], font=("Segoe UI", 11))
        if intervals is not None:
            draw_bar(c, intervals, now_i, 1.0, pal)

    # --- уведомления ---
    def check_alerts(self):
        if not self.data or self.stale:
            return
        now_m = self.now_minutes()
        off, ev = core.status_now(self.data, now_m)
        if self.prev_off is not None and off != self.prev_off:
            if off:
                self.toast("off", "Свет отключили", "по графику")
            else:
                self.toast("on", "Свет включили", "по графику")
        self.prev_off = off
        if ev:
            ev_m, kind = ev
            left = ev_m - now_m
            key = (self.data["today_date"], ev_m, kind)
            if 0 < left <= PRE_ALERT_MIN and key not in self.alerted:
                self.alerted.add(key)
                mins = max(1, int(left + 0.99))
                sub = f"через {mins} мин · в {core.fmt_min(ev_m % 1440)}"
                if kind == "off":
                    self.toast("off", "Скоро отключение", sub)
                else:
                    self.toast("on", "Скоро включат", sub)

    def toast(self, kind, title, sub):
        s = 0.62
        w, h = int(400 * s), int(300 * s)
        top = tk.Toplevel(self.root)
        top.overrideredirect(True)
        top.attributes("-topmost", True)
        bg = TRANS if self.transparent else BG
        top.configure(bg=bg)
        if self.transparent:
            try:
                top.attributes("-transparentcolor", TRANS)
            except tk.TclError:
                pass
        sw, sh = top.winfo_screenwidth(), top.winfo_screenheight()
        offset = 20 + len(self.toasts) * (h - 40)
        top.geometry(f"{w}x{h}+{sw - w - 20}+{sh - h - 60 - offset}")
        cv = tk.Canvas(top, width=w, height=h, bg=bg, highlightthickness=0)
        cv.pack()
        draw_cloud(cv, kind, s)
        pal = PAL[kind]
        cv.create_text(200 * s, 150 * s, text=title, fill=pal["text"],
                       font=("Segoe UI", 12, "bold"))
        cv.create_text(200 * s, 185 * s, text=sub, fill=pal["sub"],
                       font=("Segoe UI", 9))

        def close(_=None):
            if top in self.toasts:
                self.toasts.remove(top)
            try:
                top.destroy()
            except tk.TclError:
                pass

        cv.bind("<Button-1>", close)
        top.after(TOAST_SECONDS * 1000, close)
        self.toasts.append(top)
        try:
            self.root.bell()
        except tk.TclError:
            pass

    # --- окно с графиком на сутки ---
    def details_title(self):
        return f"{self.label()} — группа {self.cfg.get('group', '')}"

    def retitle_details(self):
        if self.det:
            self.det["win"].title(self.details_title())

    def open_details(self):
        if self.det is not None:
            self.det["win"].lift()
            return
        win = tk.Toplevel(self.root)
        win.title(self.details_title())
        win.configure(bg=BG)
        win.resizable(False, False)
        view = tk.StringVar(value="today")
        tabs = tk.Frame(win, bg=BG)
        tabs.pack(anchor="w", padx=16, pady=(12, 4))
        mk = lambda t, v: tk.Radiobutton(
            tabs, text=t, variable=view, value=v, command=self.draw_details,
            bg=BG, fg=FG, selectcolor=BG, activebackground=BG,
            activeforeground=FG, font=("Segoe UI", 10, "bold"))
        rb_t, rb_m = mk("Сегодня", "today"), mk("Завтра", "tomorrow")
        rb_t.pack(side="left")
        rb_m.pack(side="left", padx=(10, 0))
        lbl_date = tk.Label(tabs, bg=BG, fg=MUTED, font=("Segoe UI", 10))
        lbl_date.pack(side="left", padx=(14, 0))
        cv = tk.Canvas(win, width=560, height=80, bg=BG, highlightthickness=0)
        cv.pack(padx=16)
        lbl_sum = tk.Label(win, bg=BG, fg=MUTED, font=("Segoe UI", 10))
        lbl_sum.pack(anchor="w", padx=16, pady=(4, 0))
        lbl_list = tk.Label(win, bg=BG, fg=FG, font=("Consolas", 11),
                            justify="left", anchor="w")
        lbl_list.pack(anchor="w", padx=16, pady=(6, 0))
        lbl_info = tk.Label(win, bg=BG, fg=MUTED, font=("Segoe UI", 9))
        lbl_info.pack(anchor="w", padx=16, pady=(8, 12))
        win.protocol("WM_DELETE_WINDOW", self.close_details)
        self.det = dict(win=win, view=view, rb_m=rb_m, cv=cv, date=lbl_date,
                        sum=lbl_sum, list=lbl_list, info=lbl_info)
        self.draw_details()

    def close_details(self):
        if self.det:
            self.det["win"].destroy()
        self.det = None

    def draw_details(self):
        d = self.det
        if not d:
            return
        data = self.data
        c = d["cv"]
        c.delete("all")
        info = self.error or (f"данные за {data['today_date']} устарели"
                              if data and self.stale else self.note)
        d["info"].config(text=info, fg=RED if self.error or self.stale else MUTED)
        if not data:
            d["sum"].config(text="")
            d["list"].config(text="")
            return
        d["rb_m"].config(
            state="normal" if data["tomorrow"] is not None else "disabled")
        if data["tomorrow"] is None and d["view"].get() == "tomorrow":
            d["view"].set("today")
        day = d["view"].get()
        intervals = data["today"] if day == "today" else data["tomorrow"]
        date = data["today_date"] if day == "today" else data["tomorrow_date"]
        d["date"].config(text=date)
        if intervals is None:
            return
        W, H = 560, 54
        x = lambda m: m / 1440 * W
        c.create_rectangle(0, 0, W, H, fill=GREEN, outline="")
        for f, t in intervals:
            c.create_rectangle(x(f), 0, x(t), H, fill=RED, outline="")
            if x(t) - x(f) > 70:
                c.create_text((x(f) + x(t)) / 2, H / 2,
                              text=f"{core.fmt_min(f)}–{core.fmt_min(t)}",
                              fill="white", font=("Segoe UI", 9, "bold"))
        for h in range(0, 25, 3):
            px = min(x(h * 60), W - 1)
            c.create_line(px, H, px, H + 5, fill=MUTED)
            anchor = "w" if h == 0 else ("e" if h == 24 else "center")
            c.create_text(px, H + 16, text=f"{h:02d}", fill=MUTED,
                          font=("Segoe UI", 8), anchor=anchor)
        if date == datetime.now().strftime("%d.%m.%Y"):
            px = x(self.now_minutes())
            c.create_line(px, -2, px, H + 2, fill="white", width=2)
        on, off = core.totals(intervals)
        d["sum"].config(
            text=f"Свет есть: {core.fmt_dur(on)}    Света нет: {core.fmt_dur(off)}")
        d["list"].config(
            text="\n".join(f"● {core.fmt_min(f)} – {core.fmt_min(t)}"
                           for f, t in intervals)
            or "Отключений не запланировано")

    def tick(self):
        self.process_commands()
        self.update_main()
        self.check_alerts()
        if datetime.now().second < 2:
            self.draw_details()
        self.root.after(1000, self.tick)
