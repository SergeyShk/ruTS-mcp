import re
from collections import Counter
from collections.abc import Sequence
from typing import Annotated, Any, cast

from fastmcp.exceptions import ToolError
from pydantic import Field

from .analysis import (
    RESPONSE_BUDGET,
    Analysis,
    NormsGenre,
    Options,
    Preset,
    StatsWarning,
    clean,
    within_budget,
)
from .datasets import STANZA_WARNING, is_poetry
from .errors import ruts_errors
from .groups import DEFAULT_GROUPS, GROUPS, Group
from .groups.basic import BASIC_DISTRIBUTIONS
from .inputs import DATASET_SCHEME, PATH, TEXT, load_ruts, read_source, read_sources
from .language import language_warnings, markup_warnings

NUMBER = re.compile(r"\d+(?:[.,]\d+)?")
# Частоты статистики-словаря по корпусу: у top_words сотен текстов ключей тысячи
TOTALS_TOP = 20


def analyze_text(
    text: Annotated[str, Field(description=TEXT)] = "",
    path: Annotated[str | None, Field(description=PATH)] = None,
    groups: Annotated[
        tuple[Group, ...],
        Field(description="Группы статистик; каждая - ключ результата"),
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
            "не задан - сводный класс текста. Сводный класс учебные тексты завышает, а "
            "художественные тексты старших классов занижает: если класс, для которого написан "
            "текст, известен, задайте его",
            ge=1,
            le=11,
        ),
    ] = None,
    norms_genre: Annotated[
        NormsGenre | None,
        Field(
            description="Жанр норм ступени (группа readability): fiction - художественные "
            "тексты, нормы есть для 1-3, 4-6 и 10-11-го класса; textbook - учебные тексты, "
            "нормы для всех ступеней 1-11-го класса; не задан - fiction с предупреждением"
        ),
    ] = None,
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

    В результате по ключу на каждую запрошенную группу: статистика с ее значением "value", долей "share" или прочтением по шкале "interpretation", если они есть, и описанием "description" - что она считает; у маркеров канцелярита группы style еще число вхождений "count" и найденное "found", у признаков level_* группы readability - норма "norm" (квартили), ее ступень "stage" и жанр "genre". Значение null - статистика на этом тексте не определена. Ключ "warnings" - причины, по которым значения могут быть неустойчивы или не иметь смысла для этого текста: короткий текст, текст не на русском языке, не скачанный словарь (тогда предупреждение называет команду, которая его скачивает). Прочитайте предупреждения, прежде чем делать выводы.

    С per_text ответ - "per_text" вместо групп: "rows" - у каждого текста ссылка "path", название "title" и значения по ключам «группа.ключ» (null, если у текста значения нет), "summary" - по всем текстам: "n" - у скольких текстов значение есть, "mean", "min" и "max" чисел, "counts" строк, "totals" словарей.

    Группы статистик:
    - basic: предложения, слова, слоги, буквы и знаки препинания; уникальные, длинные (от 6 букв), сложные (от 4 слогов) и односложные слова с долями.
    - readability: формулы удобочитаемости для русского и сводный класс - класс школы и возраст читателя или полоса шкалы, числа словами не считаются (Флеш-Кинкайд, Флеш, Колман-Лиау, SMOG, ARI, LIX, RIX, Соловьёв-Иванов-Солнышкина, Мацковский, Тулдава, Дейл-Чейл, Ганнинг); время чтения; признаки level_* - длина предложения и слова, доля слов от 5 слогов и MTLD против норм школьной ступени reader_grade и жанра norms_genre.
    - diversity: лексическое разнообразие - TTR и поправки к нему, MATTR, MTLD, HD-D, энтропия, законы Ципфа и Хипса.
    - morph: части речи и 15 грамматических признаков в контексте предложения; доли наклонений, инфинитива, причастий и деепричастий, совершенного вида, страдательных и возвратных форм.
    - phon: звучание по буквам, без оглушения и редукции - гласные, сонорные, звонкие и глухие, стечения согласных, зияния, слоги, аллитерация и ассонанс.
    - cohesion: связи между предложениями по образцу Coh-Metrix - повторы существительных и знаменательных слов между предложениями и между абзацами (строками текста, с blank_lines - частями между пустыми строками), местоимения, данность, повтор времени и вида, коннекторы по классам.
    - lexical: насколько редки слова по частотному словарю Ляшевской и Шарова, который надо скачать; доли слов из 1000-10000 самых частых лемм, лексическая плотность, имена собственные и сокращения.
    - verse: метр и число стоп, отклонения от метра и пропуски ударений, рифма и схемы рифмовки, окончания строк, строфы. Нужен скачанный словарь ударений; знак ударения в тексте (замо́к) важнее словаря. Переносы строк сохраняйте, а заголовок и автора не включайте.
    - syntax: длина зависимостей и глубина дерева, клаузы и T-единицы, цепочки родительных падежей («повышение эффективности использования ресурсов») и именные цепочки («рост цен на нефть»), причастные и деепричастные обороты, пассив, отрицания, расщепленные сказуемые («оказать помощь»), порядок слов, отношение существительных к глаголам.
    - style: отглагольные существительные, производные предлоги, вводные слова и штампы канцелярита; SEO-метрики (тошнота, водность, заспамленность), у тошноты и водности с нормами Advego и Text.ru для текстов сайтов. Для проверки на канцелярит берите style и syntax.
    - unadapted_readability: формулы английского, немецкого и итальянского языков с исходными коэффициентами - для сравнения текстов между собой и с другими инструментами; класса российской школы не дают.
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
    if not groups:
        raise ToolError(f"Группы статистик не заданы; группы: {', '.join(GROUPS)}")
    text = read_source(text, path)
    analysis = Analysis(text, options)
    result: dict[str, Any] = {}
    warnings = language_warnings(text) + markup_warnings(text)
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
    # О длине предложений предупреждают несколько групп
    return result | {"warnings": list(dict.fromkeys(warnings))}


def texts_table(
    text: str, path: str | None, names: tuple[str, ...], options: Options
) -> dict[str, Any]:
    """
    Статистики по каждому тексту ссылки на набор данных

    Описание:
        Группы, нужные статистикам «группа.ключ», считаются по каждому тексту ссылки
        отдельно. Строка таблицы - ссылка и название текста и значения статистик; у текста,
        где группа статистику не дает (level_* без норм ступени), значение None. Сводка -
        column_summary. Предупреждения о других статистиках групп (StatsWarning) опускаются,
        остальные сводятся merge_warnings. Строки ограничены RESPONSE_BUDGET символами,
        сводка - по всем текстам

    Аргументы:
        text (str): Текст из аргумента; таблица считается только по ссылке на набор
        path (str | None): Ссылка ruts://datasets/... на запрос или запись
        names (tuple[str, ...]): Статистики «группа.ключ»
        options (Options): Настройки групп

    Вывод:
        dict[str, Any]: Таблица "per_text" со статистиками, строками и сводкой и "warnings"

    Исключения:
        ToolError: Если path - не ссылка на набор, статистика задана неверно или ее нет
            в группе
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
        found = language_warnings(source.text) + markup_warnings(source.text)
        row: dict[str, Any] = {"path": source.link, "title": source.title}
        for group, keys in wanted.items():
            with ruts_errors():
                stats, group_warnings = GROUPS[cast(Group, group)](analysis)
            known[group].update(dict.fromkeys(stats))
            for warning in group_warnings:
                about = warning.only(keys) if isinstance(warning, StatsWarning) else warning
                found += [about] if about else []
            for key in keys:
                row[f"{group}.{key}"] = stats[key]["value"] if key in stats else None
        collected += dict.fromkeys(found)
        rows.append(row)
    # Почему статистики нет ни у одного текста (level_* без норм ступени), говорит предупреждение
    explained = {
        name: None for item in collected if isinstance(item, StatsWarning) for name in item.names
    }
    for group, keys in wanted.items():
        # Группа без словаря не дает статистик вовсе, и почему - говорит ее предупреждение
        missing = [key for key in keys if known[group] and key not in known[group] | explained]
        if missing:
            hint = ""
            if (
                group == "basic"
                and missing[0] in BASIC_DISTRIBUTIONS
                and not options.distributions
            ):
                hint = "; распределения дает distributions=true"
            raise ToolError(
                f"Статистики {group}.{missing[0]} нет ни у одного текста; группа {group} дала: "
                f"{', '.join(known[group])}{hint}"
            )
    stanzas = STANZA_WARNING.only(wanted.get("verse", ()))
    if stanzas and is_poetry(path):
        collected += [stanzas] * len(rows)
    summary = {name: column_summary([row[name] for row in rows]) for name in dict.fromkeys(names)}
    shown = within_budget(rows, RESPONSE_BUDGET)
    warnings = merge_warnings(collected)
    if len(shown) < len(rows):
        warnings.insert(
            0,
            f"Показано строк: {len(shown)} из {len(rows)}: ответ ограничен {RESPONSE_BUDGET} "
            "символами строк, а сводка - по всем текстам; чтобы увидеть больше строк, сузьте "
            "запрос или задайте меньше статистик",
        )
    return {
        "per_text": {"stats": list(dict.fromkeys(names)), "rows": shown, "summary": summary},
        "warnings": warnings,
    }


def merge_warnings(warnings: Sequence[str]) -> list[str]:
    """
    Одинаковые предупреждения разных текстов одной строкой с числом текстов

    Описание:
        Предупреждения, которые различаются только числами (число слов текста),
        сводятся в одно: разные числа - диапазоном от наименьшего до наибольшего

    Аргументы:
        warnings (Sequence[str]): Предупреждения всех текстов, у каждого текста без повторов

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
