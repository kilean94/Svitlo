"""Загрузка графика с сайта и расчёт состояния (без tkinter)."""
import json
import re
import urllib.request


def fetch_html(url):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
            ),
            "Accept-Language": "uk,ru;q=0.8,en;q=0.5",
            "Accept": "text/html,application/xhtml+xml",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read().decode("utf-8", errors="replace")


def parse_payload(html):
    """Достаёт JSON из <script id="schedulePayload"> на странице."""
    m = re.search(
        r'<script[^>]*id="schedulePayload"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        raise ValueError("на странице нет графика (блок schedulePayload)")
    return json.loads(m.group(1))


def normalize(payload):
    """{'today_date', 'tomorrow_date', 'today': [(от, до)], 'tomorrow': [...] | None}
    Время — минуты от полуночи, только интервалы без света."""
    def clean(lst):
        return sorted(
            (int(i["from"]), int(i["to"]))
            for i in lst
            if i.get("status", "red") == "red"
        )

    avail = bool(payload.get("tomorrowAvailable"))
    dates = payload.get("dates", {})
    return {
        "today_date": dates.get("today", ""),
        "tomorrow_date": dates.get("tomorrow", ""),
        "today": clean(payload.get("today", [])),
        "tomorrow": clean(payload.get("tomorrow", [])) if avail else None,
    }


def align_to_today(data, real_today):
    """Если данные устарели на сутки — «завтра» становится «сегодня».
    Возвращает (данные, устарели_ли)."""
    if data["today_date"] == real_today:
        return data, False
    if data["tomorrow_date"] == real_today and data["tomorrow"] is not None:
        return {
            "today_date": data["tomorrow_date"],
            "tomorrow_date": "",
            "today": data["tomorrow"],
            "tomorrow": None,
        }, False
    return data, True


def merge_segments(data):
    """Отключения на двух сутках в абсолютных минутах; стыки склеиваются."""
    segs = list(data["today"])
    if data["tomorrow"] is not None:
        segs += [(f + 1440, t + 1440) for f, t in data["tomorrow"]]
    segs.sort()
    merged = []
    for f, t in segs:
        if merged and f <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], t))
        else:
            merged.append((f, t))
    return merged


def status_now(data, now_m):
    """(света нет?, ближайшее событие или None); событие = (минута, 'on'|'off')."""
    segs = merge_segments(data)
    for f, t in segs:
        if f <= now_m < t:
            return True, (t, "on")
    for f, t in segs:
        if f > now_m:
            return False, (f, "off")
    return False, None


def fmt_min(m):
    m = int(m)
    return f"{m // 60:02d}:{m % 60:02d}"


def fmt_dur(minutes):
    h, mm = divmod(int(round(minutes)), 60)
    if h and mm:
        return f"{h} ч {mm} мин"
    if h:
        return f"{h} ч"
    return f"{mm} мин"


def totals(intervals):
    """(минут со светом, минут без света) за сутки."""
    off = sum(t - f for f, t in intervals)
    return 1440 - off, off
