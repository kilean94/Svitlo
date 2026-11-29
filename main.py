"""Точка входа: первый запуск -> мастер настройки, затем хмаринка."""
import socket
import tkinter as tk
import traceback

from . import storage

LOCK_PORT = 48213           # чтобы не запускалось две копии


def single_instance():
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", LOCK_PORT))
    except OSError:
        return None
    return s


def main():
    from .setup import run_setup
    from .ui import App

    lock = single_instance()
    if lock is None:
        return                      # уже запущено
    root = tk.Tk()
    root.withdraw()                 # пока не готово — ничего не показываем
    settings = storage.load_settings()
    if not storage.is_configured(settings):
        res = run_setup(root, settings, first_run=True)
        if not res:                 # закрыли мастер без сохранения
            root.destroy()
            return
        settings.update(res)
        storage.save_settings(settings)
    App(root, settings)
    root.mainloop()
    lock.close()


def run():
    """Запуск с записью ошибок в data/error.log (под pythonw окна консоли нет)."""
    try:
        main()
    except Exception:
        text = traceback.format_exc()
        storage.log_error(text)
        try:
            from tkinter import messagebox
            r = tk.Tk()
            r.withdraw()
            messagebox.showerror(
                "Свет — ошибка",
                f"Программа остановилась.\nПодробности: {storage.ERROR_LOG}\n\n"
                + text.strip().splitlines()[-1])
        except Exception:
            pass
