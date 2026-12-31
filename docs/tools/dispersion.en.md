# Word dispersion

``` {.python .signature}
dispersion(text="", path=null, words=null, parts=10, lemmatize=true, top_n=20)
```

Dispersion - how evenly a word is spread over the text: it tells a word that runs through the whole text from a word concentrated in one place, although their frequency does not. The text is split into `parts` parts of about equal size, while the texts of a [query link](find_texts.md) are parts on their own: the measure shows whether a word runs through the texts of the corpus. The measures of Gries and other dispersion measures are computed for every word. The definitions and formulas of the measures are on the ruTS page [Word dispersion](https://sergeyshk.github.io/ruTS/en/corpus/dispersion/).

A word with a frequency below the number of parts cannot fall into all the parts, and its measures show concentration even with the most even spread: the response warns about such words. A word absent from the text has frequency 0 and `null` measures. With `lemmatize` a word of `words` goes by one lemma, as `node` of [`collocations`](collocations.md) does, and `word` in the response is that lemma.

Errors - [those common to the tools](index.md#errors), a text without words, more parts than words and a word in `words` that is not one word.

=== "Call"

    ``` json
    {
      "name": "dispersion",
      "arguments": {
        "text": "Кот сидел на окне и смотрел на птиц. Птицы улетели, и кот уснул на окне. Завтра кот снова будет сидеть на окне и смотреть на птиц.",
        "words": ["кот", "птица"],
        "parts": 3
      }
    }
    ```

=== "Result"

    ``` json
    {
      "n_words": 26,
      "n_parts": 3,
      "words": [
        {
          "word": "кот",
          "freq": 3,
          "dp": 0.3205,
          "dp_norm": 0.463,
          "juilland_d": 0.4226,
          "carroll_d2": 0.5794,
          "rosengren_s": 0.6725,
          "kl_divergence": 0.6122
        },
        {
          "word": "птица",
          "freq": 3,
          "dp": 0.3462,
          "dp_norm": 0.5,
          "juilland_d": 0.4443,
          "carroll_d2": 0.5948,
          "rosengren_s": 0.641,
          "kl_divergence": 0.6689
        }
      ],
      "warnings": []
    }
    ```

## Parameters

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `text` | `string` | `""` | Text |
| `path` | `string` | `null` | Absolute path to a file with the text or a [link](find_texts.md) `ruts://datasets/...` instead of `text` |
| `words` | `array[string]` | `null` | Words whose dispersion is needed, up to 200; not given - the most frequent words |
| `parts` | `integer` | `10` | Number of parts of the text, from 2 to 100; the texts of a query link are the parts |
| `lemmatize` | `boolean` | `true` | Compare lemmas: the forms of a word count as one word |
| `top_n` | `integer` | `20` | Number of the most frequent words if `words` is not given, up to 200 |

## Result { #result }

| Field | Type | Description |
| :---- | :--- | :---------- |
| `n_words` | `integer` | Number of words in the text |
| `n_parts` | `integer` | Number of parts: `parts` or the number of texts of the query link |
| `words` | `array[object]` | Words in the order of the request or by descending frequency: the word `word`, the frequency `freq` and the dispersion measures below |
| `warnings` | `array[string]` | The text is not in Russian, words are not in the text or their forms have other lemmas there, word frequencies are below the number of parts |

| Measure | Values |
| :------ | :----- |
| `dp` | Deviation of proportions DP of Gries, the main measure: 0 - the word is spread in proportion to the part sizes, the greatest value about 1 - 1/`n_parts` - all occurrences in one part |
| `dp_norm` | DP divided by its greatest possible value: 1 - all occurrences in the smallest part |
| `juilland_d` | Juilland's D: 1 - even, 0 - in one part |
| `carroll_d2` | Carroll's D2 by the entropy of the distribution: 1 - even, 0 - in one part |
| `rosengren_s` | Rosengren's S: 1 - proportional, about 1/`n_parts` - in one part |
| `kl_divergence` | Kullback-Leibler divergence in bits: 0 - proportional, grows with concentration |
