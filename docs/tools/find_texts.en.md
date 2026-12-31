# Dataset texts

``` {.python .signature}
find_texts(dataset, author=null, genre=null, theme=null, category=null, text_type=null, title=null, grade=null, volume=null, year=null, year_from=null, year_to=null, min_len=null, max_len=null, limit=20, offset=0)
```

A search for texts in the ruTS datasets: a reference for [`keyness`](keyness.md) and [`compare_texts`](compare_texts.md) or a sample for [`analyze_text`](analyze_text.md) without searching the web. The texts themselves are not in the response: the tool returns [links](#links) to them, which any tool takes instead of a file path.

| Dataset | What it contains | Filters | On disk |
| :------ | :--------------- | :------ | :------ |
| `texts_by_grade` | 68 texts labelled with a school grade or university year (Plain Russian Language) | `grade` | 1 MB |
| `sov_chrest_lit` | 179 texts of the «Родная речь» reader for grade 1 | `author`, `category`, `text_type`, `grade`, `year` | 1 MB |
| `stalin_works` | 1243 texts of the complete works of J.V. Stalin | `text_type`, `volume`, `year` | 15 MB |
| `poetry_corpus` | 16,405 poems by 194 poets of the 18th-20th centuries | `author`, `theme`, `year_from`, `year_to` | 26 MB |
| `russian_literature` | 373 works by 12 classics of the 19th - early 20th century | `author`, `genre`, `year_from`, `year_to` | 67 MB |

All datasets have the title filter `title` - a part of the title ignoring case and ё - and the length filters `min_len` and `max_len`. A filter the dataset does not have gives an error listing the available ones. `text_type` is an exact value from the list of the dataset («Рассказ», «Доклад»), a wrong value gives an error with this list. If nothing is found, `warnings` names the themes or sections of the dataset and the authors and titles closest to the query; `offset` gives the next page of the response. The stanzas are not marked in the texts of `poetry_corpus`, and the `verse` group sees a poem as one stanza: the `analyze_text` response warns about it. In some of the prose of `russian_literature` the lines are wrapped inside paragraphs, and the `cohesion` group takes the lines for paragraphs. The descriptions of the datasets and their licenses are on the ruTS page [Datasets](https://sergeyshk.github.io/ruTS/en/datasets/sovchlit/).

The datasets are not part of the package or of the Docker image. How to download a dataset is described in [Dictionaries](../installation.md#data), how to mount it into the image in [Docker image](../installation.md#docker), and the [`ruts://datasets`](../resources.md#resources) resource shows what is downloaded.

Errors are the [ones common to the tools](index.md#errors), a dataset not downloaded, a filter the dataset does not have and a wrong filter value: the earliest year later than the latest one or the least length greater than the greatest one.

## Links { #links }

The links are passed to `path`, `reference_path`, `a_paths` and `b_paths` of the other tools:

| Link | Texts |
| :--- | :---- |
| `ruts://datasets/<dataset>/<number>` | One text |
| `ruts://datasets/<dataset>/<number>?part=<k>` | A part of a text longer than the server limit (the novels of `russian_literature`); `parts` in the response is the number of the parts |
| `ruts://datasets/<dataset>?<filters>` | All the texts found, `query` in the response |
| `ruts://datasets/<dataset>?<filters>&limit=<n>` | The first `n` texts found |

How the tools take the texts of a query link:

- [`analyze_text`](analyze_text.md) - as one text, and with `per_text` as a table of statistics for every text with a summary over the corpus;
- [`kwic`](kwic.md), [`collocations`](collocations.md), [`dispersion`](dispersion.md) and [`keyness`](keyness.md) tell the texts apart: a concordance line names its text, pairs and phrases do not run from one text into another, the texts are the parts of the dispersion;
- [`compare_texts`](compare_texts.md) - as separate texts of the corpus.

The length of the texts together, `query_chars` in the response, is limited by the server limit on a text `max_text_length`.

## Parameters

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `dataset` | `string` | - | Dataset: `texts_by_grade`, `sov_chrest_lit`, `stalin_works`, `poetry_corpus`, `russian_literature` |
| `author` | `string` | `null` | Author, whole words of the name in any order, an initial standing for a word, ignoring case and ё: «Л. Толстой» finds Лев Толстой, «Толст» finds nobody |
| `genre` | `string` | `null` | Genre of `russian_literature`: `prose`, `poems`, `publicism`, `drama` |
| `theme` | `string` | `null` | Theme of `poetry_corpus`: «О любви», «Военные», «О природе» |
| `category` | `string` | `null` | Section of `sov_chrest_lit`: «Весна», «Зима» |
| `text_type` | `string` | `null` | Text type of `sov_chrest_lit` and `stalin_works`: «Рассказ», «Статья» |
| `title` | `string` | `null` | A part of the title of a text ignoring case and ё, in all datasets |
| `grade` | `integer` | `null` | Grade for `texts_by_grade` and `sov_chrest_lit` |
| `volume` | `integer` | `null` | Volume of `stalin_works` |
| `year` | `integer` | `null` | Year for `sov_chrest_lit` and `stalin_works` |
| `year_from` | `integer` | `null` | Earliest year for `poetry_corpus` and `russian_literature` |
| `year_to` | `integer` | `null` | Latest year for `poetry_corpus` and `russian_literature` |
| `min_len` | `integer` | `null` | Least text length in characters |
| `max_len` | `integer` | `null` | Greatest text length in characters |
| `limit` | `integer` | `20` | Number of texts in the response, up to 200 |
| `offset` | `integer` | `0` | How many texts found to skip: the next page of the response |

## Result { #result }

| Field | Type | Description |
| :---- | :--- | :---------- |
| `dataset` | `string` | Dataset |
| `n_found` | `integer` | How many texts were found |
| `query` | `string` | Link to all the texts found |
| `query_chars` | `integer` | Length of all the texts found together in characters, with the blank lines between them |
| `max_text_length` | `integer` | The server limit on a text in characters (`RUTS_MCP_MAX_TEXT_LENGTH`) |
| `texts` | `array[object]` | `limit` texts after the first `offset`, fewer if they take over about 40,000 characters: the link `path`, the fields of the dataset record below, the length `n_chars` in characters and, for a text longer than the limit, the number of parts `parts` |
| `warnings` | `array[string]` | Hints if nothing is found, how many texts are left beyond the page, how to take the texts of a query longer than the limit |

| Dataset | Fields of a record |
| :------ | :----------------- |
| `texts_by_grade` | `grade` - the school grade, 12-17 are university years, `title`, `source` |
| `sov_chrest_lit` | `grade`, `book`, `year`, `category` - the section of the book, `type`, `title`, `author` |
| `stalin_works` | `volume`, `year`, `type`, `is_translation` - whether it is a translation, `source` - where it was printed, `title`, `topic` |
| `poetry_corpus` | `author`, `title`, `themes`, `year_from` and `year_to` - the years of writing, `null` if unknown |
| `russian_literature` | `genre`, `author`, `title`, `year_from` and `year_to` - the same |
