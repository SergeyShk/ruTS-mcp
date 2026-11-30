# Тексты наборов данных

``` {.python .signature}
find_texts(dataset, author=null, genre=null, theme=null, category=null, text_type=null, title=null, grade=null, volume=null, year=null, year_from=null, year_to=null, min_len=null, max_len=null, limit=20, offset=0)
```

Поиск текстов в наборах данных ruTS: эталон для [`keyness`](keyness.md) и [`compare_texts`](compare_texts.md) или образец для [`analyze_text`](analyze_text.md) без поиска текстов в сети. Сами тексты в ответ не попадают: инструмент отдает ссылки на них, и эти ссылки передаются в `path`, `reference_path`, `a_paths` и `b_paths` любого инструмента вместо пути к файлу. Ссылка `ruts://datasets/<набор>/<номер>` - один текст. Ссылка-запрос `ruts://datasets/<набор>?<фильтры>` - все найденные тексты. [`analyze_text`](analyze_text.md) и [`collocations`](collocations.md) считают их одним текстом, а `analyze_text` с `per_text` дает таблицу статистик по каждому тексту со сводкой по корпусу. [`kwic`](kwic.md), [`dispersion`](dispersion.md) и [`keyness`](keyness.md) тексты различают: строка конкорданса называет свой текст, частями дисперсии служат тексты, словосочетания не переходят из текста в текст. В `a_paths` и `b_paths` [`compare_texts`](compare_texts.md) это отдельные тексты корпуса. Длина текстов вместе - `query_chars` в ответе - ограничена лимитом сервера на текст `max_text_length`. Текст длиннее лимита (роман `russian_literature`) берется по частям: в ответе у него есть число частей `parts`, а ссылка на часть - `ruts://datasets/<набор>/<номер>?part=<k>`.

| Набор | Что в нем | Фильтры | На диске |
| :---- | :-------- | :------ | :------- |
| `texts_by_grade` | 68 текстов с меткой класса школы или курса вуза (Plain Russian Language) | `grade` | 1 МБ |
| `sov_chrest_lit` | 179 текстов хрестоматии «Родная речь» для 1-го класса | `author`, `category`, `text_type`, `grade`, `year` | 1 МБ |
| `stalin_works` | 1243 текста полного собрания сочинений И.В. Сталина | `text_type`, `volume`, `year` | 19 МБ |
| `poetry_corpus` | 16 694 стихотворения 195 поэтов XVIII-XX веков | `author`, `theme`, `year_from`, `year_to` | 26 МБ |
| `russian_literature` | 373 произведения 12 классиков XIX - начала XX века | `author`, `genre`, `year_from`, `year_to` | 90 МБ |

У всех наборов есть фильтр названия `title` - часть названия без учета регистра и ё - и фильтры длины `min_len` и `max_len`. Фильтр, которого у набора нет, дает ошибку со списком доступных. `text_type` - точное значение из списка набора («Рассказ», «Доклад»), неверное значение дает ошибку с этим списком. Текст, который повторяет уже найденный (в `poetry_corpus` таких 288), в ответ не попадает. Если ничего не нашлось, `warnings` называет темы или разделы набора и авторов с той же фамилией; следующую страницу ответа дает `offset`. В текстах `poetry_corpus` строфы не размечены, и группа `verse` видит стихотворение одной строфой: ответ `analyze_text` об этом предупреждает. Описания наборов и их лицензии - на странице ruTS [Наборы данных](https://sergeyshk.github.io/ruTS/datasets/sovchlit/).

Наборы не входят в пакет и в образ Docker. Набор скачивает команда `ruts-mcp download <набор>` (несколько наборов - через пробел), а что скачано, показывает ресурс [`ruts://datasets`](../resources.md#resources). Как подключить наборы к образу - в разделе [Сервер по HTTP](../installation.md#http).

Ошибки - [общие для инструментов](index.md#errors), не скачанный набор, фильтр, которого у набора нет, и неверное значение фильтра.

## Параметры

| Параметр | Тип | По умолчанию | Описание |
| :------- | :-- | :----------- | :------- |
| `dataset` | `string` | - | Набор данных: `texts_by_grade`, `sov_chrest_lit`, `stalin_works`, `poetry_corpus`, `russian_literature` |
| `author` | `string` | `null` | Автор, часть имени без учета регистра и ё |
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
| `query_chars` | `integer` | Длина всех найденных текстов вместе в символах |
| `max_text_length` | `integer` | Лимит сервера на текст в символах (`RUTS_MCP_MAX_TEXT_LENGTH`) |
| `texts` | `array[object]` | `limit` текстов после первых `offset`: ссылка `path`, поля записи набора (автор, название, годы, жанр, класс), длина `n_chars` в символах, а у текста длиннее лимита - число частей `parts` |
| `warnings` | `array[string]` | Подсказки, если ничего не нашлось, и сколько текстов осталось за страницей |
