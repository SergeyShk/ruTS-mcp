# Тексты наборов данных

``` {.python .signature}
find_texts(dataset, author=null, genre=null, theme=null, category=null, text_type=null, subject=null, grade=null, volume=null, year=null, year_from=null, year_to=null, min_len=null, max_len=null, limit=20)
```

Поиск текстов в наборах данных ruTS: эталон для [`keyness`](keyness.md) и [`compare_texts`](compare_texts.md) или образец для [`analyze_text`](analyze_text.md) без поиска текстов в сети. Сами тексты в ответ не попадают: инструмент отдает ссылки на них, и эти ссылки передаются в `path`, `reference_path`, `a_paths` и `b_paths` любого инструмента вместо пути к файлу. Ссылка `ruts://datasets/<набор>/<номер>` - один текст. Ссылка-запрос `ruts://datasets/<набор>?<фильтры>` - все найденные тексты: в `path` и `reference_path` одним текстом, например эталон `keyness` из всех стихов поэта, а в `a_paths` и `b_paths` [`compare_texts`](compare_texts.md) - отдельными текстами корпуса. Длина текстов вместе - `query_chars` в ответе - ограничена лимитом сервера на текст.

| Набор | Что в нем | Фильтры |
| :---- | :-------- | :------ |
| `texts_by_grade` | 68 текстов с меткой класса школы или курса вуза (Plain Russian Language) | `subject`, `grade` |
| `sov_chrest_lit` | 179 текстов хрестоматии «Родная речь» для 1-го класса | `author`, `category`, `text_type`, `subject`, `grade`, `year` |
| `stalin_works` | 1243 текста полного собрания сочинений И.В. Сталина | `text_type`, `subject`, `volume`, `year` |
| `poetry_corpus` | 16 694 стихотворения 195 поэтов XVIII-XX веков | `author`, `theme`, `year_from`, `year_to` |
| `russian_literature` | 373 произведения 12 классиков XIX - начала XX века | `author`, `genre`, `year_from`, `year_to` |

У всех наборов есть фильтры длины `min_len` и `max_len`. Фильтр, которого у набора нет, дает ошибку со списком доступных. `text_type` - точное значение из списка набора («Рассказ», «Доклад»), неверное значение дает ошибку с этим списком. Описания наборов и их лицензии - на странице ruTS [Наборы данных](https://sergeyshk.github.io/ruTS/datasets/sovchlit/).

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
| `subject` | `string` | `null` | Часть названия у `texts_by_grade`, `sov_chrest_lit`, `stalin_works` |
| `grade` | `integer` | `null` | Класс у `texts_by_grade` и `sov_chrest_lit` |
| `volume` | `integer` | `null` | Том `stalin_works` |
| `year` | `integer` | `null` | Год у `sov_chrest_lit` и `stalin_works` |
| `year_from` | `integer` | `null` | Наименьший год у `poetry_corpus` и `russian_literature` |
| `year_to` | `integer` | `null` | Наибольший год у `poetry_corpus` и `russian_literature` |
| `min_len` | `integer` | `null` | Наименьшая длина текста в символах |
| `max_len` | `integer` | `null` | Наибольшая длина текста в символах |
| `limit` | `integer` | `20` | Число текстов в ответе, до 200 |

## Результат { #result }

| Поле | Тип | Описание |
| :--- | :-- | :------- |
| `dataset` | `string` | Набор данных |
| `n_found` | `integer` | Сколько текстов нашлось |
| `query` | `string` | Ссылка на все найденные тексты |
| `query_chars` | `integer` | Длина всех найденных текстов вместе в символах |
| `texts` | `array[object]` | Первые `limit` текстов: ссылка `path`, поля записи набора (автор, название, годы, жанр, класс) и длина `n_chars` в символах |
