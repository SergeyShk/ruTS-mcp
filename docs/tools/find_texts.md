# Тексты наборов данных

``` {.python .signature}
find_texts(dataset, author=null, genre=null, theme=null, category=null, text_type=null, title=null, grade=null, volume=null, year=null, year_from=null, year_to=null, min_len=null, max_len=null, limit=20, offset=0)
```

Поиск текстов в наборах данных ruTS: эталон для [`keyness`](keyness.md) и [`compare_texts`](compare_texts.md) или образец для [`analyze_text`](analyze_text.md) без поиска текстов в сети. Сами тексты в ответ не попадают: инструмент отдает [ссылки](#links) на них, и любой инструмент принимает их вместо пути к файлу.

| Набор | Что в нем | Фильтры | На диске |
| :---- | :-------- | :------ | :------- |
| `texts_by_grade` | 68 текстов с меткой класса школы или курса вуза (Plain Russian Language) | `grade` | 1 МБ |
| `sov_chrest_lit` | 179 текстов хрестоматии «Родная речь» для 1-го класса | `author`, `category`, `text_type`, `grade`, `year` | 1 МБ |
| `stalin_works` | 1243 текста полного собрания сочинений И.В. Сталина | `text_type`, `volume`, `year` | 15 МБ |
| `poetry_corpus` | 16 405 стихотворений 194 поэтов XVIII-XX веков | `author`, `theme`, `year_from`, `year_to` | 26 МБ |
| `russian_literature` | 373 произведения 12 классиков XIX - начала XX века | `author`, `genre`, `year_from`, `year_to` | 67 МБ |

У всех наборов есть фильтр названия `title` - часть названия без учета регистра и ё - и фильтры длины `min_len` и `max_len`. Фильтр, которого у набора нет, дает ошибку со списком доступных. `text_type` - точное значение из списка набора («Рассказ», «Доклад»), неверное значение дает ошибку с этим списком. Если ничего не нашлось, `warnings` называет темы или разделы набора и самых близких к запросу авторов и названия; следующую страницу ответа дает `offset`. В текстах `poetry_corpus` строфы не размечены, и группа `verse` видит стихотворение одной строфой: ответ `analyze_text` об этом предупреждает. У части прозы `russian_literature` строки перенесены внутри абзацев, и группа `cohesion` считает абзацами строки. Описания наборов и их лицензии - на странице ruTS [Наборы данных](https://sergeyshk.github.io/ruTS/datasets/sovchlit/).

Наборы не входят в пакет и в образ Docker. Как скачать набор - в разделе [Словари](../installation.md#data), как подключить его к образу - в разделе [Образ Docker](../installation.md#docker), а что скачано, показывает ресурс [`ruts://datasets`](../resources.md#resources).

Ошибки - [общие для инструментов](index.md#errors), не скачанный набор, фильтр, которого у набора нет, и неверное значение фильтра: наименьший год больше наибольшего или наименьшая длина больше наибольшей.

## Ссылки { #links }

Ссылки передаются в `path`, `reference_path`, `a_paths` и `b_paths` других инструментов:

| Ссылка | Тексты |
| :----- | :----- |
| `ruts://datasets/<набор>/<номер>` | Один текст |
| `ruts://datasets/<набор>/<номер>?part=<k>` | Часть текста длиннее лимита сервера (романы `russian_literature`); число частей - `parts` в ответе |
| `ruts://datasets/<набор>?<фильтры>` | Все найденные тексты, `query` в ответе |
| `ruts://datasets/<набор>?<фильтры>&limit=<n>` | Первые `n` найденных текстов |

Как инструменты читают тексты ссылки-запроса:

- [`analyze_text`](analyze_text.md) - одним текстом, а с `per_text` - таблицей статистик по каждому тексту со сводкой по корпусу;
- [`kwic`](kwic.md), [`collocations`](collocations.md), [`dispersion`](dispersion.md) и [`keyness`](keyness.md) тексты различают: строка конкорданса называет свой текст, пары и словосочетания не переходят из текста в текст, частями дисперсии служат тексты;
- [`compare_texts`](compare_texts.md) - отдельными текстами корпуса.

Длина текстов вместе, `query_chars` в ответе, ограничена лимитом сервера на текст `max_text_length`.

## Параметры

| Параметр | Тип | По умолчанию | Описание |
| :------- | :-- | :----------- | :------- |
| `dataset` | `string` | - | Набор данных: `texts_by_grade`, `sov_chrest_lit`, `stalin_works`, `poetry_corpus`, `russian_literature` |
| `author` | `string` | `null` | Автор, целые слова имени в любом порядке, инициал вместо слова, без учета регистра и ё: «Л. Толстой» находит Льва Толстого, «Толст» - никого |
| `genre` | `string` | `null` | Жанр `russian_literature`: `prose`, `poems`, `publicism`, `drama` |
| `theme` | `string` | `null` | Тема `poetry_corpus`: «О любви», «Военные», «О природе» |
| `category` | `string` | `null` | Раздел `sov_chrest_lit`: «Весна», «Зима» |
| `text_type` | `string` | `null` | Тип текста `sov_chrest_lit` и `stalin_works`: «Рассказ», «Статья» |
| `title` | `string` | `null` | Часть названия текста без учета регистра и ё, у всех наборов |
| `grade` | `integer` | `null` | Класс у `texts_by_grade` и `sov_chrest_lit` |
| `volume` | `integer` | `null` | Том `stalin_works` |
| `year` | `integer` | `null` | Год у `sov_chrest_lit` и `stalin_works` |
| `year_from` | `integer` | `null` | Наименьший год у `poetry_corpus` и `russian_literature` |
| `year_to` | `integer` | `null` | Наибольший год у `poetry_corpus` и `russian_literature` |
| `min_len` | `integer` | `null` | Наименьшая длина текста в символах |
| `max_len` | `integer` | `null` | Наибольшая длина текста в символах |
| `limit` | `integer` | `20` | Число текстов в ответе, до 200 |
| `offset` | `integer` | `0` | Сколько найденных текстов пропустить: следующая страница ответа |

## Результат { #result }

| Поле | Тип | Описание |
| :--- | :-- | :------- |
| `dataset` | `string` | Набор данных |
| `n_found` | `integer` | Сколько текстов нашлось |
| `query` | `string` | Ссылка на все найденные тексты |
| `query_chars` | `integer` | Длина всех найденных текстов вместе в символах, с пустыми строками между ними |
| `max_text_length` | `integer` | Лимит сервера на текст в символах (`RUTS_MCP_MAX_TEXT_LENGTH`) |
| `texts` | `array[object]` | `limit` текстов после первых `offset`, меньше, если они занимают больше 40 000 символов: ссылка `path`, поля записи набора из таблицы ниже, длина `n_chars` в символах, а у текста длиннее лимита - число частей `parts` |
| `warnings` | `array[string]` | Подсказки, если ничего не нашлось, сколько текстов осталось за страницей, как взять тексты запроса длиннее лимита |

| Набор | Поля записи |
| :---- | :---------- |
| `texts_by_grade` | `grade` - класс школы, 12-17 - курсы вуза, `title`, `source` |
| `sov_chrest_lit` | `grade`, `book`, `year`, `category` - раздел книги, `type`, `title`, `author` |
| `stalin_works` | `volume`, `year`, `type`, `is_translation` - перевод ли это, `source` - где напечатан, `title`, `topic` |
| `poetry_corpus` | `author`, `title`, `themes`, `year_from` и `year_to` - годы написания, `null`, если неизвестны |
| `russian_literature` | `genre`, `author`, `title`, `year_from` и `year_to` - так же |
