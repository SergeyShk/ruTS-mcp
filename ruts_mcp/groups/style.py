from collections import Counter

from ..analysis import Analysis, GroupResult, StatsWarning, reason_warnings, stat

MIN_WORDS = 200
MAX_WORDS = 1000
TOP_FOUND = 20
# У первых трех есть нормы сервисов
SEO_METRICS = ("classic_nausea", "academic_nausea", "water", "spam", "zipf_naturalness")

# Пояснения к описаниям ruTS: что считает метрика
STYLE_NOTES = {
    "classic_nausea": "квадратный корень из числа вхождений самого частого слова; растет "
    "с длиной текста",
    "academic_nausea": "доля вхождений {top_n} самых частых значимых слов (nausea_words) "
    "среди всех слов",
    "water": "доля незначимых слов - союзов с вводными словами, частиц, "
    "местоимений-существительных, междометий; предлоги водой не считаются",
    "spam": "доля повторов - вхождений слова, кроме первого; растет с длиной текста",
    "zipf_naturalness": "согласие частот {top_n} самых частых слов с законом Ципфа",
    "verbal_nouns": "существительные на -ние, -нье, -тие, -тье, -ствие, -ция и на -ство из списка "
    "ruTS (производство, руководство), кроме частых слов не о действии (здание, станция); маркер "
    "канцелярита",
    "compound_prepositions": "в целях, в связи с, в рамках и т. п.; маркер канцелярита",
    "parentheticals": "таким образом, как правило, конечно и т. п.; маркер канцелярита",
    "cliches": "из списка ruTS - на сегодняшний день, в настоящее время и т. п.; "
    "маркер канцелярита",
}
FOUND_NOTE = (
    "count - число вхождений, found - найденные слова и фразы с частотами (до {top} самых частых)"
)
STYLE_REASONS = {
    "zipf_naturalness": "все слова текста встречаются по одному разу или в нем одно и то же слово",
    "verbal_nouns": "в тексте нет нарицательных существительных",
}


def style_group(analysis: Analysis) -> GroupResult:
    """
    SEO-метрики стиля и маркеры канцелярита с прочтением по нормам сервисов

    Описание:
        Метрики StyleStats из ruTS по словоформам в нижнем регистре, без
        лемматизации; описание ruTS дополнено пояснением, что считает метрика.
        Прочтение дает ruTS (describe): тошнота - по нормам Advego, водность -
        по Text.ru; у заспамленности, естественности по Ципфу и маркеров
        канцелярита норм нет, у маркеров зато есть число вхождений и найденные
        слова и фразы (StyleStats.markers). Добавлены число слов,
        самые частые словоформы, по которым считаются классическая тошнота
        и естественность по Ципфу, и самые частые значимые словоформы, по которым
        считается академическая тошнота (StyleStats.nausea_words). Текст короче
        200 или длиннее 1000 слов получает предупреждение: нормы рассчитаны
        на тексты в несколько сотен слов, а классическая тошнота растет
        с длиной текста

    Аргументы:
        analysis (Analysis): Текст и настройки

    Вывод:
        tuple[dict[str, Any], list[str]]: Имя метрики ruTS - ее значение, прочтение
            и описание; предупреждения

    Исключения:
        SourceError: Если в тексте нет слов

    Пример использования:
        >>> stats, warnings = style_group(Analysis("Мама мыла раму, а папа мыл окно."))
        >>> stats["water"]["value"], stats["water"]["interpretation"]
        (14.29, 'естественная водность по Text.ru')
    """
    from ruts import StyleStats
    from ruts.constants import STYLE_STATS_DESC

    ss = StyleStats(analysis.text)
    n_words = len(ss.words)
    found = ss.markers()
    stats = {
        "n_words": stat(n_words, "Число слов, по которым считаются метрики"),
        "top_words": stat(
            dict(Counter(ss.words).most_common(ss.top_n)),
            f"{ss.top_n} самых частых словоформ с частотами: по ним считается естественность "
            "по Ципфу, по первой - классическая тошнота",
        ),
        "nausea_words": stat(
            ss.nausea_words(),
            f"{ss.top_n} самых частых значимых словоформ с частотами, без союзов, предлогов, "
            "частиц, местоимений и других стоп-слов: по ним считается академическая тошнота",
        ),
    }
    for name, value in ss.get_stats().items():
        note = STYLE_NOTES.get(name, "").format(top_n=ss.top_n)
        details = None
        if name in found:
            note += "; " + FOUND_NOTE.format(top=TOP_FOUND)
            counts = Counter(found[name])
            details = {"count": len(found[name]), "found": dict(counts.most_common(TOP_FOUND))}
        description = ": ".join(filter(None, (STYLE_STATS_DESC[name], note)))
        stats[name] = stat(value, description, interpretation=ss.describe(name), details=details)
    warnings: list[str] = []
    if n_words < MIN_WORDS:
        warnings.append(
            StatsWarning(
                f"Слов в тексте: {n_words}, меньше {MIN_WORDS}. Нормы сервисов рассчитаны "
                "на тексты сайтов в несколько сотен слов: на коротком тексте тошнота, "
                "заспамленность и естественность по Ципфу неинформативны, прочтение тошноты "
                "и водности по нормам - грубая оценка",
                SEO_METRICS,
            )
        )
    elif n_words > MAX_WORDS:
        warnings.append(
            StatsWarning(
                f"Слов в тексте: {n_words}, больше {MAX_WORDS}. Классическая тошнота "
                "растет с длиной текста, а нормы сервисов рассчитаны на тексты "
                "сайтов в несколько сотен слов: выход за норму на длинном тексте ожидаем, "
                "прочтение по нормам - грубая оценка",
                SEO_METRICS[:3],
            )
        )
    return stats, warnings + reason_warnings(stats, STYLE_REASONS)
