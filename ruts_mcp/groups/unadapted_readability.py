from ..analysis import NO_WORDS_WARNING, Analysis, GroupResult, sentence_warnings, stat

HARDER = "чем больше, тем сложнее текст"
# Язык, читатели и направление шкалы - по таблице метрик документации ruTS
UNADAPTED_NOTES = {
    "forcast": f"английские технические тексты, класс от 5 до 20; {HARDER}",
    "linsear_write": f"английский, класс; {HARDER}",
    "powers_sumner_kearl": f"английские тексты начальной школы, класс; {HARDER}",
    "eflaw": f"английский для изучающих его как иностранный; {HARDER}",
    "wiener_sachtextformel_1": f"немецкие нехудожественные тексты, класс от 4 до 15; {HARDER}",
    "wiener_sachtextformel_2": f"немецкие нехудожественные тексты, класс от 4 до 15; {HARDER}",
    "wiener_sachtextformel_3": f"немецкие нехудожественные тексты, класс от 4 до 15; {HARDER}",
    "wiener_sachtextformel_4": f"немецкие нехудожественные тексты, класс от 4 до 15; {HARDER}",
    "dickes_steiwer": "немецкий, без слогов; чем больше, тем легче текст",
    "gulpease": "итальянский, по буквам, от 0 до 100 у большинства текстов; чем больше, тем "
    "легче текст",
    "fucks": f"немецкий, слоги на предложение; {HARDER}",
    "strain_index": f"английский; {HARDER}",
    "elf": f"английские тексты для чтения вслух; {HARDER}",
    "wheeler_smith": f"английские тексты начальной школы; {HARDER}",
}
# FORCAST считается только по односложным словам
SENTENCE_FORMULAS = tuple(name for name in UNADAPTED_NOTES if name != "forcast")


def unadapted_readability_group(analysis: Analysis) -> GroupResult:
    """
    Формулы удобочитаемости других языков с исходными коэффициентами

    Описание:
        Метрики UnadaptedReadabilityStats из ruTS: формулы английского, немецкого
        и итальянского языков считаются по буквам и слогам русских слов без
        калибровки. Значения сравнивают русские тексты между собой и с другими
        инструментами, но класса российской школы не дают и прочтения по шкале
        у них нет. Числа словами не считаются, как в группе readability: у числа
        нет слогов

    Аргументы:
        analysis (Analysis): Текст и настройки

    Вывод:
        tuple[dict[str, Any], list[str]]: Имя метрики ruTS - ее значение и описание;
            предупреждения

    Пример использования:
        >>> stats, _ = unadapted_readability_group(Analysis("Мама мыла раму. Папа читал газету."))
        >>> stats["gulpease"]["value"]
        144.0
    """
    from ruts import UnadaptedReadabilityStats
    from ruts.constants import UNADAPTED_READABILITY_STATS_DESC
    from ruts.exceptions import SourceError

    try:
        urs = UnadaptedReadabilityStats(analysis.text, filter_nums=True)
    except SourceError:
        return {}, [NO_WORDS_WARNING.format(group="unadapted_readability")]
    return {
        name: stat(value, f"{UNADAPTED_READABILITY_STATS_DESC[name]}: {UNADAPTED_NOTES[name]}")
        for name, value in urs.get_stats().items()
    }, [
        "Формулы unadapted_readability созданы для других языков: класса российской школы они "
        "не дают, значения сравнивают русские тексты между собой",
        *sentence_warnings(urs.bs.n_words / urs.bs.n_sents, SENTENCE_FORMULAS),
    ]
