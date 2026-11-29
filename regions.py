"""Страны, области и группы (очереди), доступные в утилите.

Источник данных — energy-ua.info: у каждой области свой поддомен,
график группы лежит по адресу <поддомен>/cherga/<очередь>-<подгруппа>,
например https://chernigiv.energy-ua.info/cherga/6-2 для группы 6.2.
"""

COUNTRIES = {"UA": "Україна"}

# (id, название, адрес сайта области)
_UA = [
    ("dnipro", "Дніпропетровська", "https://dnipro.energy-ua.info"),
    ("zhytomyr", "Житомирська", "https://zhytomyr.energy-ua.info"),
    ("zakarpat", "Закарпатська", "https://zakarpat.energy-ua.info"),
    ("zap", "Запорізька", "https://zap.energy-ua.info"),
    ("prykarpattya", "Івано-Франківська", "https://prykarpattya.energy-ua.info"),
    ("kyiv", "Київ та область", "https://kyiv.energy-ua.info"),
    ("krop", "Кіровоградська", "https://krop.energy-ua.info"),
    ("lviv", "Львівська", "https://lviv.energy-ua.info"),
    ("poltava", "Полтавська", "https://energy-ua.info"),
    ("rivne", "Рівненська", "https://rivne.energy-ua.info"),
    ("sumy", "Сумська", "https://sumy.energy-ua.info"),
    ("ternopil", "Тернопільська", "https://ternopil.energy-ua.info"),
    ("kharkiv", "Харківська", "https://kharkiv.energy-ua.info"),
    ("khmel", "Хмельницька", "https://khmel.energy-ua.info"),
    ("cherkasy", "Черкаська", "https://cherkasy.energy-ua.info"),
    ("chernivtsi", "Чернівецька", "https://chernivtsi.energy-ua.info"),
    ("chernigiv", "Чернігівська", "https://chernigiv.energy-ua.info"),
]
REGIONS = {"UA": _UA}

# Группы: 1.1 ... 6.2
GROUPS = [f"{a}.{b}" for a in range(1, 7) for b in (1, 2)]


def regions_of(country):
    return REGIONS.get(country, [])


def region_by_id(country, region_id):
    for rid, name, base in regions_of(country):
        if rid == region_id:
            return rid, name, base
    return None


def region_by_name(country, name):
    for rid, n, base in regions_of(country):
        if n == name:
            return rid, n, base
    return None


def page_url(country, region_id, group):
    """Адрес страницы с графиком выбранной группы."""
    r = region_by_id(country, region_id)
    if not r or not group:
        return ""
    return f"{r[2]}/cherga/{group.replace('.', '-')}"
