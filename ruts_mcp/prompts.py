import re
from pathlib import Path

from .inputs import FILE_SCHEME, is_link

READ_WARNINGS = (
    "Сначала прочитай warnings в ответах инструментов: они говорят, когда значения неустойчивы "
    "или не посчитаны (короткий текст, не скачанные словари). Не делай выводов "
    "по значениям, которые предупреждения ставят под сомнение, и скажи об этом."
)
FROM_CONVERSATION = (
    "Текст для разбора - в предыдущих сообщениях разговора: вставленный текст или приложенный "
    "файл. Если текста там нет, попроси пользователя прислать его и не вызывай инструменты."
)
COMPARE_FROM_CONVERSATION = (
    "Тексты A и B - в предыдущих сообщениях разговора: первый текст - A, второй - B. "
    "Если двух текстов там нет, попроси пользователя прислать их и не вызывай инструменты."
)
COMPARE_ONE_FROM_CONVERSATION = (
    "Текст {label} - в предыдущих сообщениях разговора: вставленный текст или приложенный файл. "
    "Если его там нет, попроси пользователя прислать его и не вызывай инструменты."
)
SOURCE = "Текст - в {source}: инструменты прочитают его по path."
QUOTES = (
    "Цитаты бери из самого текста: прочитай файл или найди строки через kwic (window до 50), "
    "по памяти не цитируй."
)
COMPARE_SOURCE = "Текст {label} - в {source}: передай это в {paths}, а не текстом."
COMPARE_PATHS = {
    "A": "a_paths у compare_texts и path у keyness",
    "B": "b_paths у compare_texts и reference_path у keyness",
}
TRUNCATED = (
    "Аргумент промпта пришел неполным ({arguments}): клиент, например Claude Code, мог обрезать "
    "его по первому пробелу. {from_conversation} Подскажи, что длинный текст нужно вставлять "
    "сообщением, а промпт вызывать без аргументов."
)
LIKE_FILE = (
    "Аргумент промпта {argument} похож на имя файла или адрес страницы. Инструменты читают файл "
    "по абсолютному пути в path: найди путь, а если не получается, спроси его у пользователя; "
    "страницу передай ее текстом."
)
# письмо.txt, ./письмо, @письма/письмо, https://example.org/a, example.org/a
FILE_NAME = re.compile(
    r"@\S*[/\\]\S*|(?:\.{1,2}[/\\]|https?://)\S+|(?:[\w-]+\.)+[A-Za-z]{2,}/\S*|\S+\.[A-Za-z]\w{1,4}"
)


def is_text(argument: str) -> bool:
    """Текст ли в аргументе промпта: одно слово - это обрезанный клиентом аргумент"""
    return len(argument.split()) > 1


def is_source(argument: str) -> bool:
    """
    Место ли текста в аргументе промпта: абсолютный путь к файлу или ссылка на набор данных

    Аргументы:
        argument (str): Аргумент промпта

    Вывод:
        bool: True - одна строка с абсолютным путем (допускаются «~/» и file://) или ссылкой
            ruts://datasets/... (is_link)

    Пример использования:
        >>> is_source("~/Мои эссе/письмо.txt"), is_source("ruts://datasets/poetry_corpus?author=Пушкин")
        (True, True)
        >>> is_source('"Мама'), is_source("Мама мыла раму.")
        (False, False)
    """
    line = argument.strip()
    # Не всякая строка с «~» в начале - путь: ~ Глава первая ~
    is_path = line.startswith(("~/", "~\\", FILE_SCHEME)) or Path(line).is_absolute()
    return "\n" not in line and (is_link(line) or is_path)


def unquoted(argument: str) -> str:
    """Аргумент промпта без кавычек вокруг пути"""
    line = argument.strip()
    return line[1:-1] if len(line) > 2 and line[0] == line[-1] and line[0] in "\"'" else line


def source(text: str) -> str:
    """
    Конец промпта: переданный текст или указание, откуда его взять

    Описание:
        Путь к файлу или ссылка на набор данных значат, что инструменты прочитают
        текст по path, пустой аргумент - что текст уже прислан в разговоре, имя
        файла - что модель найдет его путь, другой аргумент из одного слова - что
        клиент обрезал текст; тогда модель берет текст из разговора и подсказывает,
        как вызывать промпт

    Аргументы:
        text (str): Текст из аргумента промпта

    Вывод:
        str: Текст под заголовком или указание взять его по пути или из разговора

    Пример использования:
        >>> source("Мама мыла раму.")
        'Текст:\\n\\nМама мыла раму.'
        >>> source("ruts://datasets/poetry_corpus/12")
        'Текст - в ruts://datasets/poetry_corpus/12: инструменты прочитают его по path. Цитаты бери ...'
        >>> source(" ") == FROM_CONVERSATION
        True
        >>> source('"Мама').startswith('Аргумент промпта пришел неполным ("Мама)')
        True
    """
    path = unquoted(text)
    if is_source(path):
        return f"{SOURCE.format(source=path)} {QUOTES}"
    if is_text(text):
        return f"Текст:\n\n{text}"
    if not text.strip():
        return FROM_CONVERSATION
    if FILE_NAME.fullmatch(path):
        return f"{LIKE_FILE.format(argument=path)} {QUOTES}"
    return TRUNCATED.format(arguments=text.strip(), from_conversation=FROM_CONVERSATION)


def readability_review(text: str = "") -> str:
    """Оценить, для какого читателя написан текст, и предложить, как его упростить.

    :param text: Текст на русском языке, абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    """
    return f"""Оцени удобочитаемость текста.

1. Вызови analyze_text с группами basic, readability и syntax. Если известен класс, для которого написан текст, передай его в reader_grade, а жанр текста - в norms_genre: fiction или textbook (учебный текст).
2. {READ_WARNINGS}
3. По сводному классу и его прочтению назови ступень обучения и возраст читателя. Если формулы класса заметно расходятся, скажи об этом. Признаки level_* сравни с нормами ступени: что ниже, что выше нормы. Шкалы и нормы - в ресурсе ruts://scales/readability.
4. Объясни, что делает текст трудным: длина предложений, длинные и сложные слова, длина зависимостей и глубина дерева, придаточные и обороты. Опирайся на значения, а не на впечатление.
5. Предложи конкретные правки с цитатами из текста: какие предложения разбить, какие слова заменить.

{source(text)}"""


def officialese_review(text: str = "") -> str:
    """Найти в тексте канцелярит и предложить живые замены.

    :param text: Текст на русском языке, абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    """
    return f"""Проверь текст на канцелярит.

1. Вызови analyze_text с группами style и syntax.
2. {READ_WARNINGS}
3. Оцени маркеры канцелярита: отглагольные существительные, производные предлоги, вводные слова и штампы (style), расщепленные сказуемые, цепочки родительных падежей и именные цепочки, пассив и отношение существительных к глаголам (syntax).
4. Приведи примеры: слова и фразы маркеров style - в их found, конструкции syntax найди в тексте; чтобы показать все вхождения слова в контексте, вызови kwic.
5. Для каждого примера предложи живую замену: «оказать помощь» - «помочь», «в целях повышения» - «чтобы повысить».

{source(text)}"""


def verse_review(text: str = "") -> str:
    """Разобрать стихотворение: метр, рифму, окончания строк и звукопись.

    :param text: Текст на русском языке, абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    """
    return f"""Разбери стихотворение.

1. Вызови analyze_text с группами verse и phon. Заголовок и имя автора считаются строками стиха: если они есть, передай строки стихотворения без них в text, а файл для этого прочитай сам.
2. {READ_WARNINGS}
3. Назови метр и число стоп, оцени отклонения от метра и пропуски ударений; если метр не определен, предположи, что это за стих (дольник, акцентный стих, верлибр).
4. Опиши рифмовку по схемам строф и окончания строк: мужские, женские, дактилические.
5. Приведи строки, где звуки повторяются. Индексы аллитерации и ассонанса группы phon говорят только о том, собраны ли повторы местами, и только на тексте от 100 слов: что аллитерации в стихотворении нет, из них не следует.
6. Если ритм стоит показать, вызови visualize с chart = rhythm.

{source(text)}"""


def seo_review(text: str = "") -> str:
    """Проверить текст для сайта по SEO-метрикам и найти его ключевые слова.

    :param text: Текст на русском языке, абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    """
    return f"""Проверь текст для сайта по SEO-метрикам.

1. Вызови analyze_text с группой style и keyness без reference: эталоном станет частотный словарь русского языка.
2. {READ_WARNINGS}
3. Сравни тошноту и водность с нормами сервисов (прочтение в ответе, полосы - в ресурсе ruts://scales/style). Помни, что нормы рассчитаны на тексты сайтов в несколько сотен слов.
4. По ключевым словам скажи, о чем текст для поисковой системы, а по самым частым значимым словам (nausea_words группы style) - какие слова повторяются слишком часто.
5. Предложи правки: что сократить, какие повторы заменить синонимами.

{source(text)}"""


def compare_review(text_a: str = "", text_b: str = "") -> str:
    """Сравнить два текста по стилю и лексике.

    :param text_a: Первый текст (A), абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    :param text_b: Второй текст (B), абсолютный путь к файлу или ссылка ruts://datasets/...; не задан - текст из предыдущих сообщений разговора
    """
    arguments = {"A": text_a, "B": text_b}
    arguments = {
        label: unquoted(text) if is_source(unquoted(text)) else text
        for label, text in arguments.items()
    }
    given = {label: text for label, text in arguments.items() if is_text(text) or is_source(text)}
    files = {
        label: name
        for label, text in arguments.items()
        if label not in given and FILE_NAME.fullmatch(name := unquoted(text))
    }
    rest = {
        label: text.strip()
        for label, text in arguments.items()
        if label not in given and label not in files
    }
    notes = [f"Текст {label}. {LIKE_FILE.format(argument=name)}" for label, name in files.items()]
    if rest:
        missing = (
            COMPARE_FROM_CONVERSATION
            if len(rest) == len(arguments)
            else COMPARE_ONE_FROM_CONVERSATION.format(label=", ".join(rest))
        )
        if cut := ", ".join(filter(None, rest.values())):
            missing = TRUNCATED.format(arguments=cut, from_conversation=missing)
        notes.append(missing)
    if files or any(map(is_source, given.values())):
        notes.append(QUOTES)
    texts = "\n\n".join(
        notes
        + [
            COMPARE_SOURCE.format(label=label, source=text.strip(), paths=COMPARE_PATHS[label])
            if is_source(text)
            else f"Текст {label}:\n\n{text}"
            for label, text in given.items()
        ]
    )
    return f"""Сравни два текста по стилю и лексике.

1. Вызови compare_texts с a = [текст A] и b = [текст B]: размер окна подбирается по длине текстов. Если один текст хотя бы вдвое длиннее другого, возьми из него отрывок длиной с короткий, но не меньше 1000 слов (из файла - текстом в a или b, а не путем). Если compare_texts ответит, что окон меньше двух (в тексте меньше 200 слов), сравни результаты analyze_text для обоих текстов с группами basic, style, morph и syntax.
2. Вызови keyness с текстом A и reference = текст B, затем с positive = false: это слова, которые в A чаще и реже, чем в B.
3. {READ_WARNINGS} По одному тексту на корпус различия могут быть особенностями текста, а не автора или жанра.
4. Если значимых различий нет, скажи об этом сначала, а признаки приведи как наблюдения над этими текстами, а не различия стиля. Иначе опиши различия с p_holm меньше 0,05, начиная с наибольшей по модулю дельты Клиффа, и ключевые слова, с цитатами из обоих текстов.

{texts}"""
