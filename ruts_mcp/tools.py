import re
from collections import Counter
from functools import partial
from typing import Annotated, Any, cast

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import UNDEFINED_PREFIX, Analysis, NormsGenre, Options, Preset, clean
from .datasets import STANZA_WARNING, is_poetry
from .errors import ruts_errors
from .groups import DEFAULT_GROUPS, GROUPS, Group
from .inputs import DATASET_SCHEME, PATH, TEXT, load_ruts, read_source, read_sources
from .language import language_warnings

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Частоты статистики-словаря по корпусу: у top_words сотен текстов ключей тысячи
TOTALS_TOP = 20


def analyze_text(
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    groups: Annotated[
        tuple[Group, ...],
        Field(description="Группы статистик; каждая - ключ результата", min_length=1),
    ] = DEFAULT_GROUPS,
    distributions: Annotated[
        bool,
        Field(
            description="Добавить распределения слов по числу букв и слогов "
            "и знаков препинания по типам (группа basic)"
        ),
    ] = False,
    readability_preset: Annotated[
        Preset,
        Field(
            description="Коэффициенты теста Флеша-Кинкайда (у academic - и индекса Флеша), "
            "группа readability: plainrussian откалиброван по школьным классам и подходит "
            "для любых текстов, в том числе художественных; fiction - коэффициенты Оборневой "
            "по художественным текстам, дает класс на несколько лет выше; academic - "
            "Соловьёва, Иванова и Солнышкиной по учебникам 5-11 классов. Без особой причины "
            "оставляйте plainrussian"
        ),
    ] = "plainrussian",
    reader_grade: Annotated[
        int | None,
        Field(
            description="Класс читателя для норм ступени (признаки level_* группы readability); "
            "не задан - сводный класс текста. Сводный класс учебные тексты завышает, а тексты "
            "старших классов занижает: если класс, для которого написан текст, известен, задайте его",
            ge=1,
            le=11,
        ),
    ] = None,
    norms_genre: Annotated[
        NormsGenre,
        Field(
            description="Жанр норм ступени (группа readability): fiction - художественные "
            "тексты, нормы есть для 1-3, 4-6 и 10-11-го класса; textbook - учебные тексты, "
            "нормы для всех ступеней 1-11-го класса"
        ),
    ] = "fiction",
    blank_lines: Annotated[
        bool,
        Field(
            description="Абзац - часть текста между пустыми строками, а не строка (группа "
            "cohesion): для текста, где строки переносятся внутри абзаца"
        ),
    ] = False,
    descriptions: Annotated[
        bool,
        Field(
            description="Добавить к статистикам описания; false - короче ответ, когда "
            "описания уже известны по прошлому вызову"
        ),
    ] = True,
    per_text: Annotated[
        tuple[str, ...],
        Field(
            description="Статистики «группа.ключ» по каждому тексту ссылки-запроса на набор "
            "данных в path (verse.meter, readability.consensus_grade): ответ - таблица текстов "
            "с этими значениями и сводка по корпусу вместо групп; groups тогда не нужны",
            max_length=10,
        ),
    ] = (),
) -> dict[str, Any]:
    """Измерить русский текст статистиками библиотеки ruTS.

    Используйте, чтобы получить точные числа о тексте, а не оценивать его на глаз. Считаются только запрошенные группы. Текст из файла передавайте через path, а не пересылайте целиком: так быстрее, и статистики считаются по исходному тексту.

    Группы статистик:
    - basic: предложения, слова, слоги, символы, буквы, пробелы и знаки препинания; уникальные, длинные (от 6 букв), сложные (от 4 слогов), простые, односложные и многосложные слова с долей от всех слов; энтропия длин слов в буквах и слогах.
    - readability: удобочитаемость - сводный класс и формулы Флеша-Кинкайда, Флеша, Колман-Лиау, SMOG, ARI, LIX, RIX, Соловьёва-Иванова-Солнышкиной, Мацковского, Тулдавы, Дейла-Чейла и Ганнинга, время чтения; формулы класса и сводный класс читаются классом школы и возрастом читателя, индекс Флеша, LIX и RIX - полосой своей шкалы, у формул Мацковского и Тулдавы и времени чтения шкалы нет. Признаки level_* - длина предложения в словах и слова в буквах, доля слов от пяти слогов, MTLD, а с reader_grade и сводный класс - читаются по нормам школьной ступени ruTS (квартили текстов ступени: ниже, в норме, выше) для класса reader_grade, а без него - для сводного класса, по жанру norms_genre; выше 11-го класса норм нет.
    - diversity: лексическое разнообразие - TTR и поправки к нему, MATTR, MSTTR, MTLD, HD-D, индексы Симпсона, Юла и Оноре, мера Орлова, энтропия, законы Ципфа и Хипса, взрывность частых слов.
    - morph: морфология по ruMorph в контексте предложения - части речи и 15 грамматических признаков (число и доля слов с каждым значением) и доли форм глагола: наклонения, инфинитив, причастия, деепричастия, совершенный вид, страдательные и возвратные формы.
    - phon: фоностатистики по буквам, без ударения, оглушения и редукции - доли гласных, сонорных, звонких и глухих согласных, тяжелые сочетания согласных, зияния внутри слов и на стыках слов, стыки слов с 4 и более согласными подряд, жесткость, открытые слоги, индексы аллитерации и ассонанса.
    - cohesion: связность по образцу Coh-Metrix и TAACO - повторы существительных, аргументов и знаменательных слов между предложениями (соседними, всеми парами, двумя следующими) и между соседними абзацами (абзац - строка текста, с blank_lines - часть между пустыми строками), местоимения, данность, повтор времени и вида, коннекторы на 1000 слов - межпредложенческие и внутрипредложенческие, по классам.
    - lexical: лексическая сложность по частотам языка - доля слов, найденных в частотном словаре Ляшевской и Шарова, средняя частотность (ipm) и ее логарифм, диапазон и дисперсия по корпусу, сюрпризал и перплексия, доли слов из 1000-10000 самых частых лемм, лексическая плотность, доли имен собственных и сокращений (аббревиатур, графических сокращений, инициалов). Метрикам по словарю нужен скачанный словарь.
    - verse: стих - строки и строфы, метр и число стоп, отклонения от метра и пропуски ударений, доля рифмованных строк и схемы рифмовки, мужские, женские и дактилические окончания. Нужен скачанный словарь ударений; знак ударения в тексте (замо́к) важнее словаря.
    - syntax: синтаксис по дереву зависимостей ruSyntax - длина зависимостей, глубина и ветвистость дерева, слова до вершины предложения, валентность глаголов, клаузы, придаточные и инфинитивные клаузы, индексы сложности L2SCA (T-единицы, глагольные, сочиненные и сложные именные группы), сочинительные цепочки, модификаторы существительного, предложные цепочки, цепочки родительных падежей и именные цепочки («рост цен на нефть»), причастные и деепричастные обороты, пассив, инфинитивы, отрицания, расщепленные сказуемые («оказать помощь»), порядок подлежащих и дополнений, схожесть соседних предложений, отношение существительных к глаголам. На длинном тексте разбор занимает секунды.
    - style: SEO-метрики по словоформам - классическая и академическая тошнота, водность с прочтением по нормам Advego и Text.ru, заспамленность и естественность по Ципфу без норм (нормы рассчитаны на тексты сайтов в несколько сотен слов, к художественной прозе неприменимы), самые частые словоформы и самые частые значимые слова, по которым считается академическая тошнота, лексические маркеры канцелярита с найденными словами и фразами: отглагольные существительные, производные предлоги, вводные слова, штампы. Синтаксические маркеры канцелярита - расщепленные сказуемые, цепочки родительных падежей, пассив, отношение существительных к глаголам - в группе syntax: для проверки на канцелярит берите style и syntax.
    - unadapted_readability: формулы удобочитаемости английского, немецкого и итальянского языков с исходными коэффициентами - FORCAST, Linsear Write, Пауэрса-Самнера-Керла, EFLAW, четыре Венские формулы, Дикеса-Штайвера, Gulpease, Фукса, Strain, ELF, Уилера-Смита; класса российской школы не дают, сравнивают русские тексты между собой и с другими инструментами.

    В результате по ключу на каждую запрошенную группу: статистика с ее значением "value", долей "share" или прочтением по шкале "interpretation", если они есть, и описанием "description" - что она считает; у маркеров канцелярита группы style еще число вхождений "count" и найденные слова и фразы "found". Значение null - статистика на этом тексте не определена. Ключ "warnings" - причины, по которым значения могут быть неустойчивы или не иметь смысла для этого текста: короткий текст, текст не на русском языке, не скачанные словари (тогда предупреждение называет команду, которая их скачивает). Прочитайте предупреждения, прежде чем делать выводы. С per_text ответ - "per_text" вместо групп: "rows" - строка на текст (ссылка "path", название "title", значения по ключам «группа.ключ»), "summary" - сводка по корпусу: у чисел число текстов "n", средняя "mean", наименьшее "min" и наибольшее "max", у строк (метр) - "n" и частоты значений "counts", у словарей (части речи, схемы рифмовки) - "n" и сложенные частоты "totals", до 20 самых частых; у текста, где группа статистику не дает, значение null. Предупреждения текстов приходят по одному с числом текстов, у которых они есть, а разные числа в них - диапазоном.
    """
    load_ruts()
    options = Options(
        distributions=distributions,
        preset=readability_preset,
        reader_grade=reader_grade,
        norms_genre=norms_genre,
        blank_lines=blank_lines,
    )
    if per_text:
        return texts_table(text, path, per_text, options)
    text = read_source(text, path)
    analysis = Analysis(text, options)
    result: dict[str, Any] = {}
    warnings = language_warnings(text)
    with ruts_errors():
        for group in dict.fromkeys(groups):
            result[group], group_warnings = GROUPS[group](analysis)
            warnings += group_warnings
    if "verse" in groups and is_poetry(path):
        warnings.append(STANZA_WARNING)
    if not descriptions:
        for stats in result.values():
            for item in stats.values():
                item.pop("description", None)
    return result | {"warnings": warnings}


def texts_table(
    text: str, path: str | None, names: tuple[str, ...], options: Options
) -> dict[str, Any]:
    """
    Статистики по каждому тексту ссылки на набор данных

    Описание:
        Группы, нужные статистикам «группа.ключ», считаются по каждому тексту ссылки
        отдельно. Строка таблицы - ссылка и название текста и значения статистик; у текста,
        где группа статистику не дает (level_* без норм ступени), значение None. Сводка -
        column_summary. Предупреждения текстов сводятся merge_warnings, а о неопределенных
        статистиках остаются только запрошенные

    Аргументы:
        text (str): Текст из аргумента; таблица считается только по ссылке на набор
        path (str | None): Ссылка ruts://datasets/... на запрос или запись
        names (tuple[str, ...]): Статистики «группа.ключ»
        options (Options): Настройки групп

    Вывод:
        dict[str, Any]: Таблица "per_text" со статистиками, строками и сводкой и "warnings"

    Исключения:
        ToolError: Если path - не ссылка на набор, статистика задана неверно или ее нет
            в группе ни у одного текста
    """
    if text or path is None or not path.startswith(DATASET_SCHEME):
        raise ToolError(
            "per_text считается по ссылке на набор данных в path (ruts://datasets/... "
            "из find_texts), без text"
        )
    wanted: dict[str, list[str]] = {}
    for name in dict.fromkeys(names):
        group, _, key = name.partition(".")
        if group not in GROUPS or not key:
            raise ToolError(
                f"Статистика per_text {name!r} - не «группа.ключ»; группы: {', '.join(GROUPS)}"
            )
        wanted.setdefault(group, []).append(key)
    rows = []
    known: dict[str, dict[str, None]] = {group: {} for group in wanted}
    collected: list[str] = []
    for source in read_sources(text, path):
        analysis = Analysis(source.text, options)
        found = language_warnings(source.text)
        row: dict[str, Any] = {"path": source.link, "title": source.title}
        for group, keys in wanted.items():
            with ruts_errors():
                stats, group_warnings = GROUPS[cast(Group, group)](analysis)
            known[group].update(dict.fromkeys(stats))
            found += [item for item in map(partial(requested, keys), group_warnings) if item]
            for key in keys:
                row[f"{group}.{key}"] = stats[key]["value"] if key in stats else None
        collected += dict.fromkeys(found)
        rows.append(row)
    for group, keys in wanted.items():
        # Группа без словаря не дает статистик вовсе, и почему - говорит ее предупреждение
        missing = [key for key in keys if known[group] and key not in known[group]]
        if missing:
            raise ToolError(
                f"Статистики {group}.{missing[0]} нет ни у одного текста; группа {group} дала: "
                f"{', '.join(known[group])}"
            )
    if "verse" in wanted and is_poetry(path):
        collected += [STANZA_WARNING] * len(rows)
    summary = {name: column_summary([row[name] for row in rows]) for name in dict.fromkeys(names)}
    return {
        "per_text": {"stats": list(dict.fromkeys(names)), "rows": rows, "summary": summary},
        "warnings": merge_warnings(collected),
    }


def requested(keys: list[str], warning: str) -> str | None:
    """
    Предупреждение группы для таблицы per_text: о неопределенных - только запрошенные

    Аргументы:
        keys (list[str]): Запрошенные ключи группы
        warning (str): Предупреждение группы

    Вывод:
        str | None: Предупреждение; None - среди неопределенных нет запрошенных

    Пример использования:
        >>> requested(["mtld"], "Не определены на этом тексте: hdd, mtld - текст короткий")
        'Не определены на этом тексте: mtld - текст короткий'
        >>> requested(["ttr"], "Не определены на этом тексте: hdd - текст короткий") is None
        True
    """
    if not warning.startswith(UNDEFINED_PREFIX):
        return warning
    names, _, reason = warning.removeprefix(UNDEFINED_PREFIX).partition(" - ")
    shown = [name for name in names.split(", ") if name in keys]
    return f"{UNDEFINED_PREFIX}{', '.join(shown)} - {reason}" if shown else None


def merge_warnings(warnings: list[str]) -> list[str]:
    """
    Одинаковые предупреждения разных текстов одной строкой с числом текстов

    Описание:
        Предупреждения, которые различаются только числами (число слов текста),
        сводятся в одно: разные числа - диапазоном от наименьшего до наибольшего

    Аргументы:
        warnings (list[str]): Предупреждения всех текстов, у каждого текста без повторов

    Вывод:
        list[str]: Предупреждения по убыванию числа текстов

    Пример использования:
        >>> merge_warnings(["Слов: 12, меньше 100", "Слов: 40, меньше 100", "Нет метра"])
        ['Слов: 12-40, меньше 100 (текстов: 2)', 'Нет метра (текстов: 1)']
    """
    templates: dict[str, list[list[str]]] = {}
    for warning in warnings:
        template = NUMBER.sub("{}", warning.replace("{", "{{").replace("}", "}}"))
        templates.setdefault(template, []).append(NUMBER.findall(warning))
    merged = []
    for template, numbers in sorted(templates.items(), key=lambda item: -len(item[1])):
        values = []
        for column in zip(*numbers, strict=True):
            low, high = min(column, key=to_number), max(column, key=to_number)
            values.append(low if low == high else f"{low}-{high}")
        merged.append(f"{template.format(*values)} (текстов: {len(numbers)})")
    return merged


def to_number(value: str) -> float:
    """Число из записи с точкой или запятой"""
    return float(value.replace(",", "."))


def column_summary(values: list[Any]) -> dict[str, Any]:
    """
    Сводка столбца таблицы per_text

    Аргументы:
        values (list[Any]): Значения статистики по текстам; None - не определена

    Вывод:
        dict[str, Any]: Число определенных значений и средняя, наименьшее и наибольшее для
            чисел, частоты значений для строк или сложенные частоты, до TOTALS_TOP самых
            частых, для словарей (части речи, схемы рифмовки)

    Пример использования:
        >>> column_summary([1, 2, None]), column_summary(["ямб", "хорей", "ямб"])
        ({'n': 2, 'mean': 1.5, 'min': 1, 'max': 2}, {'n': 3, 'counts': {'ямб': 2, 'хорей': 1}})
        >>> column_summary([{"Глагол": 2, "Предлог": 1}, {"Глагол": 3}])
        {'n': 2, 'totals': {'Глагол': 5, 'Предлог': 1}}
    """
    defined = [value for value in values if value is not None]
    if defined and all(isinstance(value, dict) for value in defined):
        totals: Counter[str] = Counter()
        for value in defined:
            totals.update(value)
        return {"n": len(defined), "totals": dict(totals.most_common(TOTALS_TOP))}
    if defined and all(isinstance(value, (int, float)) for value in defined):
        return {
            "n": len(defined),
            "mean": clean(sum(defined) / len(defined)),
            "min": min(defined),
            "max": max(defined),
        }
    counts = Counter(str(value) for value in defined)
    return {"n": len(defined), "counts": dict(counts.most_common())}
