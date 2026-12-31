from typing import Any

from ..analysis import Analysis, GroupResult, StatsWarning, reason_warnings, stat

MIN_WORDS = 100
REPETITION_INDICES = ("alliteration", "assonance")

# Пояснения к описаниям ruTS там, где по названию метрику не прочитать
PHON_NOTES = {
    "p_vowels": "среди звуков, ь и ъ не звуки",
    "p_sonorants": "л, м, н, р, й среди звуков",
    "p_voiced": "б, в, г, д, ж, з среди звуков",
    "p_voiceless": "к, п, с, т, ф, х, ц, ч, ш, щ среди звуков",
    "p_heavy_clusters": "среди групп согласных внутри слова, включая одиночные согласные",
    "cv_entropy": "чем выше, тем разнообразнее фонетическая форма слов",
    "hardness": "глухие шумные согласные на гласные и сонорные; чем выше, тем жестче звучание",
    "alliteration": "окна из {window} слов с повтором согласной относительно случайного "
    "порядка тех же слов: заметно больше 1 - повторы собраны местами; текст, который повторяет "
    "звук весь, дает около 1 и меньше",
    "assonance": "то же для гласных",
    "p_junction_hiatus": "стык - два слова одного предложения подряд, без знака и переноса "
    "строки между ними; зияние - гласная в конце первого слова и в начале второго, кроме "
    "е, ё, ю, я; от 0 до 1",
    "p_junction_clusters": "согласные конца первого слова и начала второго («текст стал»); "
    "от 0 до 1",
}
JUNCTION_REASON = "в тексте нет двух слов со звуками подряд без знака и переноса строки"
REPETITION_REASON = "текст короче окна, или ни один такой звук не встречается в двух его словах"
PHON_REASONS = {
    "p_junction_hiatus": JUNCTION_REASON,
    "p_junction_clusters": JUNCTION_REASON,
    "alliteration": REPETITION_REASON,
    "assonance": REPETITION_REASON,
}
NO_SOUNDS_REASON = "в тексте нет звуков, по которым считается метрика; у чисел их нет"


def phon_group(analysis: Analysis) -> GroupResult:
    """
    Фоностатистики текста

    Описание:
        Метрики PhonStats из ruTS по буквам, без ударения, оглушения и редукции;
        описание ruTS дополнено пояснением, если по названию метрику не прочитать.
        Метрики, не определенные на тексте (текст короче окна аллитерации, ни
        один звук не встречается в двух словах текста, нет гласных, нет стыков
        слов), отдаются как None и перечисляются в предупреждениях по причинам.
        Текст короче 100 слов получает предупреждение об индексах аллитерации
        и ассонанса

    Аргументы:
        analysis (Analysis): Текст и настройки

    Вывод:
        tuple[dict[str, Any], list[str]]: Имя метрики ruTS - ее значение и описание;
            предупреждения

    Исключения:
        SourceError: Если в тексте нет слов

    Пример использования:
        >>> stats, warnings = phon_group(Analysis("Мама мыла раму"))
        >>> stats["p_vowels"]
        {'value': 0.5, 'description': 'Доля гласных: среди звуков, ь и ъ не звуки'}
    """
    from ruts import PhonStats
    from ruts.constants import PHON_STATS_DESC

    ps = PhonStats(analysis.text)
    stats: dict[str, Any] = {}
    for name, value in ps.get_stats().items():
        note = PHON_NOTES.get(name, "").format(window=ps.window_len)
        stats[name] = stat(value, ": ".join(filter(None, (PHON_STATS_DESC[name], note))))
    warnings = []
    indices = [name for name in REPETITION_INDICES if stats[name]["value"] is not None]
    if indices and len(ps.words) < MIN_WORDS:
        warnings.append(
            StatsWarning(
                f"Слов в тексте: {len(ps.words)}, меньше {MIN_WORDS}. Индексы аллитерации "
                "и ассонанса на коротком тексте случайны: повторы звуков ищите в самих строках",
                indices,
            )
        )
    return stats, warnings + reason_warnings(stats, PHON_REASONS, NO_SOUNDS_REASON)
