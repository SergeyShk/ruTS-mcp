# ruTS-mcp

![ruTS-mcp](img/ruts-mcp.svg)

**ruTS-mcp** - [MCP](https://modelcontextprotocol.io)-сервер для [ruTS](https://sergeyshk.github.io/ruTS/), библиотеки статистик русского текста. Он дает LLM-агенту инструменты, чтобы измерить текст, а не оценивать его на глаз: удобочитаемость, лексическое разнообразие, морфологию, синтаксис, стих, сравнение корпусов - каждое значение вместе со шкалой, по которой его читать, и границами применимости.

## Возможности { #features }

<div class="grid cards" markdown>

-   :material-chart-box-outline:{ .lg .middle } __Статистики текста__

    ---

    Одиннадцать групп статистик ruTS: базовые, удобочитаемость с классом школы, возрастом читателя и нормами ступеней, лексическое разнообразие, морфология, фоностатистики, связность, стиль и канцелярит, лексическая сложность, стих, синтаксис, формулы удобочитаемости других языков

    [:octicons-arrow-right-24: `analyze_text`](tools/analyze_text.md)

-   :material-text-search:{ .lg .middle } __Конкорданс__

    ---

    Все вхождения слова или словосочетания с контекстом, по словоформе или по лемме

    [:octicons-arrow-right-24: `kwic`](tools/kwic.md)

-   :material-link-variant:{ .lg .middle } __Коллокации__

    ---

    Устойчивые сочетания и сочетаемость слова по восьми мерам ассоциации

    [:octicons-arrow-right-24: `collocations`](tools/collocations.md)

-   :material-chart-scatter-plot:{ .lg .middle } __Дисперсия слов__

    ---

    Насколько равномерно слова распределены по тексту: меры Гриса и другие

    [:octicons-arrow-right-24: `dispersion`](tools/dispersion.md)

-   :material-key-variant:{ .lg .middle } __Ключевые слова__

    ---

    Слова, которые в тексте чаще, чем в русском языке или в другом тексте

    [:octicons-arrow-right-24: `keyness`](tools/keyness.md)

-   :material-compare-horizontal:{ .lg .middle } __Сравнение корпусов__

    ---

    Чем различаются два корпуса текстов по признакам стиля: атрибуция авторства, жанры, тексты человека и модели

    [:octicons-arrow-right-24: `compare_texts`](tools/compare_texts.md)

-   :material-chart-line:{ .lg .middle } __Графики текста__

    ---

    Закон Ципфа, длины предложений, места слов, ритм стиха - картинкой со сводкой числами

    [:octicons-arrow-right-24: `visualize`](tools/visualize.md)

-   :material-bookshelf:{ .lg .middle } __Тексты наборов данных__

    ---

    Эталонные тексты из наборов ruTS: стихи поэтов, проза классиков, тексты для класса школы

    [:octicons-arrow-right-24: `find_texts`](tools/find_texts.md)

-   :material-ruler:{ .lg .middle } __Ресурсы__

    ---

    Шкалы удобочитаемости, нормы стиля и состояние словарей

    [:octicons-arrow-right-24: Ресурсы](resources.md#resources)

-   :material-message-text-outline:{ .lg .middle } __Промпты__

    ---

    Типовые разборы: удобочитаемость, канцелярит, стихотворение, SEO-проверка, сравнение двух текстов

    [:octicons-arrow-right-24: Промпты](resources.md#prompts)

</div>

## Пример { #example }

На вопрос «для какого читателя написан этот текст?» агент вызывает `analyze_text` с группой `readability` и получает не только числа, но и их прочтение и оговорки. Текст - одно предложение канцелярита:

=== "Вызов"

    ``` json
    {
      "name": "analyze_text",
      "arguments": {
        "text": "В целях повышения качества обслуживания клиентов в кратчайшие сроки осуществляется проведение мероприятий по модернизации оборудования, предусмотренных утвержденным планом развития организации на текущий период.",
        "groups": ["readability"],
        "descriptions": false
      }
    }
    ```

=== "Результат"

    ``` json
    {
      "readability": {
        "consensus_grade": {"value": 25.5, "interpretation": "аспирантура (старше 22 лет)"},
        "flesch_kincaid_grade": {"value": 28.06, "interpretation": "аспирантура (старше 22 лет)"},
        "flesch_reading_ease": {"value": -39.95, "interpretation": "выпускник университета"},
        "coleman_liau_index": {"value": 22.87, "interpretation": "аспирантура (старше 22 лет)"},
        "smog_index": {"value": 26.57, "interpretation": "аспирантура (старше 22 лет)"},
        "automated_readability_index": {"value": 26.31, "interpretation": "аспирантура (старше 22 лет)"},
        "lix": {"value": 88.22, "interpretation": "очень сложные тексты, законы и канцелярский язык"},
        "rix": {"value": 15.0, "interpretation": "университет и выше"},
        "sis_grade": {"value": 15.3, "interpretation": "4-6-й курс вуза (20-22 года)"},
        "matskovsky_index": {"value": 20.73},
        "tuldava": {"value": 4.914},
        "dale_chall_index": {"value": 27.88, "interpretation": "аспирантура (старше 22 лет)"},
        "gunning_fog_index": {"value": 24.85, "interpretation": "аспирантура (старше 22 лет)"},
        "reading_time": {"value": 0.1278}
      },
      "warnings": [
        "Норм ступени аспирантура (старше 22 лет) для жанра fiction (художественные тексты) в ruTS нет: признаки level_* не посчитаны",
        "Ступень норм взята по сводному классу, а он учебные тексты завышает и художественные тексты старших классов занижает: у читателей ступень может быть другой. Задайте reader_grade - класс, для которого написан текст: без него нет и level_consensus_grade",
        "Предложений в тексте: 1, меньше 30. Формулы удобочитаемости опираются на среднюю длину предложения, исходный SMOG - на выборку из 30 предложений: на коротком тексте значения неустойчивы, включая сводный класс, это грубая оценка"
      ]
    }
    ```

## Быстрый старт { #quickstart }

Подключение к Claude Code и загрузка словарей для групп `lexical` и `verse`:

```bash
claude mcp add ruts -- uvx ruts-mcp
uvx ruts-mcp download
```

Подключение к Claude Desktop, Cursor и другим клиентам и настройки сервера - на странице [Установка](installation.md).
