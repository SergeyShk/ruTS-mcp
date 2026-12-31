from pathlib import Path

import pytest

PUSHKIN = """Мой дядя самых честных правил,
Когда не в шутку занемог,
Он уважать себя заставил
И лучше выдумать не мог."""
CAT = "Кот сидел на окне и смотрел на птиц"
# Лемма, часть речи, ipm, диапазон R, коэффициент D, число текстов - как в словаре Ляшевской и Шарова
FREQ_ROWS = (
    ("и", "conj", 35000.0, 100, 98, 30000),
    ("кот", "s", 40.3, 98, 90, 1500),
    ("на", "pr", 30000.0, 100, 98, 30000),
    ("окно", "s", 100.0, 90, 80, 3000),
    ("птица", "s", 50.0, 80, 70, 1200),
    ("сидеть", "v", 200.0, 100, 95, 6000),
    ("смотреть", "v", 300.0, 100, 96, 7000),
)
STRESS_ROWS = (
    ("выдумать", "в^ыдумать"),
    ("дядя", "д^ядя"),
    ("заставил", "заст^авил"),
    ("занемог", "занем^ог"),
    ("когда", "когд^а"),
    ("лучше", "л^учше"),
    ("правил", "пр^авил"),
    ("самых", "с^амых"),
    ("себя", "себ^я"),
    ("уважать", "уваж^ать"),
    ("честных", "ч^естных"),
    ("шутку", "ш^утку"),
)


@pytest.fixture(scope="session")
def chekhov():
    """Начало рассказа Чехова «Толстый и тонкий»: 240 слов, 41 предложение"""
    return (Path(__file__).parent / "data" / "chekhov.txt").read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def data_dir(tmp_path, monkeypatch):
    """Каталог данных теста вместо каталога пользователя: словарей в нем нет, пока их не запишут"""
    path = tmp_path / "data"
    monkeypatch.setenv("RUTS_DATA_DIR", str(path))
    return path


@pytest.fixture
def dicts(data_dir):
    """Маленькие частотный словарь и словарь ударений в каталоге данных теста"""
    path = data_dir / "dicts"
    path.mkdir(parents=True)
    freq = ["Lemma\tPoS\tFreq(ipm)\tR\tD\tDoc"] + ["\t".join(map(str, row)) for row in FREQ_ROWS]
    path.joinpath("freqrnc2011.csv").write_text("\n".join(freq) + "\n", encoding="utf-8")
    stress = ["\t".join(row) for row in sorted(STRESS_ROWS)]
    path.joinpath("all_accents.tsv").write_text("\n".join(stress) + "\n", encoding="utf-8")
    return path


@pytest.fixture
def damaged_dict(data_dir):
    """Усеченный файл частотного словаря: строка без полей ipm, R, D и числа текстов"""
    path = data_dir / "dicts"
    path.mkdir(parents=True)
    path.joinpath("freqrnc2011.csv").write_text("Lemma\tPoS\nкот\ts\n", encoding="utf-8")
    return path


@pytest.fixture
def texts_by_grade(data_dir):
    """Набор TextsByGrade в формате ruTS: в каждом файле записи заголовки и короткий текст"""
    from ruts.datasets import texts_by_grade
    from ruts.datasets.texts_by_grade import FILE_COUNTS

    from ruts_mcp.datasets import _records

    _records.cache_clear()
    root = data_dir / "texts" / f"{texts_by_grade.NAME}_v{texts_by_grade.VERSION}"
    for folder, count in FILE_COUNTS.items():
        grade = folder.split("_")[1]
        (root / folder).mkdir(parents=True)
        for number in range(1, count + 1):
            header = f"Grade: {grade}\nSubject: Текст {grade}-{number}\nSource: -\nFile: -\n\n"
            body = f"{CAT}. " * number
            (root / folder / str(number)).write_text(header + body, encoding="utf-8")
    yield root
    _records.cache_clear()


@pytest.fixture
def poetry_corpus(data_dir):
    """Корпус PoetryCorpus в формате ruTS: один XML, у записей нет файлов"""
    from ruts.datasets.poetry_corpus import FILENAME

    from ruts_mcp.datasets import _records

    _records.cache_clear()
    items = [
        ("Александр Пушкин", "Зимнее утро", "1829", PUSHKIN, "О природе"),
        ("Михаил Лермонтов", "Парус", "1832", "Белеет парус одинокой\nВ тумане моря голубом.", ""),
        ("Александр Пушкин", "Зимнее утро", "1829", "Мороз и солнце; день чудесный!", "О природе"),
        ("Александр Пушкин", "Мороз и солнце", "1829", "МОРОЗ и  солнце;\nдень чудесный!", ""),
    ]
    xml = "".join(
        f"<item><themes>{f'<item>{theme}</item>' if theme else ''}</themes><author>{author}</author>"
        f"<date_from>{year}</date_from><text>{text}</text><name>{title}</name>"
        f"<date_to>{year}</date_to></item>"
        for author, title, year, text, theme in items
    )
    path = data_dir / "texts" / FILENAME
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'<?xml version="1.0" encoding="UTF-8"?><items>{xml}</items>', "utf-8")
    yield path
    _records.cache_clear()
