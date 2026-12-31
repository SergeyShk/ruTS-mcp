# Text statistics

``` {.python .signature}
analyze_text(text="", path=null, groups=["basic", "readability"], distributions=false, readability_preset="plainrussian", reader_grade=null, norms_genre=null, blank_lines=false, descriptions=true, per_text=[])
```

Measures a text with the statistics of ruTS by groups: only the requested groups are computed, and each one becomes a key of the response. A statistic comes with its value, share or reading by a scale, if there is one, and with a description of what it computes. The `warnings` key tells when the values are unstable or meaningless for this text. Descriptions known from a previous call need not be requested again: `descriptions=false` gives a shorter response. For a [query link](find_texts.md) the groups are computed over all its texts together, and `per_text` gives the chosen statistics for every text as a table with a summary over the corpus.

Errors - [those common to the tools](index.md#errors) and:

- a text without words for the `basic`, `diversity`, `morph`, `phon`, `cohesion`, `style` and `syntax` groups; the `readability`, `lexical`, `verse` and `unadapted_readability` groups of such a text are empty, and a warning says why;
- an empty `groups` without `per_text`;
- `per_text` without a link to a dataset in `path`, a statistic of `per_text` that is not «group.key» or that no text has (the distributions of the `basic` group need `distributions=true`).

=== "Call"

    ``` json
    {
      "name": "analyze_text",
      "arguments": {
        "text": "В целях повышения качества обслуживания клиентов в кратчайшие сроки осуществляется проведение мероприятий по модернизации оборудования, предусмотренных утвержденным планом развития организации на текущий период.",
        "groups": ["style"],
        "descriptions": false
      }
    }
    ```

=== "Result"

    ``` json
    {
      "style": {
        "n_words": {"value": 23},
        "top_words": {
          "value": {
            "в": 2,
            "целях": 1,
            "повышения": 1,
            "качества": 1,
            "обслуживания": 1,
            "клиентов": 1,
            "кратчайшие": 1,
            "сроки": 1,
            "осуществляется": 1,
            "проведение": 1
          }
        },
        "nausea_words": {
          "value": {
            "целях": 1,
            "повышения": 1,
            "качества": 1,
            "обслуживания": 1,
            "клиентов": 1,
            "кратчайшие": 1,
            "сроки": 1,
            "осуществляется": 1,
            "проведение": 1,
            "мероприятий": 1
          }
        },
        "classic_nausea": {"value": 1.414, "interpretation": "норма Advego"},
        "academic_nausea": {"value": 43.48, "interpretation": "выше нормы Advego"},
        "water": {"value": 0.0, "interpretation": "естественная водность по Text.ru"},
        "spam": {"value": 4.348},
        "zipf_naturalness": {"value": 100.0},
        "verbal_nouns": {
          "value": 57.14,
          "count": 8,
          "found": {
            "повышения": 1,
            "обслуживания": 1,
            "проведение": 1,
            "мероприятий": 1,
            "модернизации": 1,
            "оборудования": 1,
            "развития": 1,
            "организации": 1
          }
        },
        "compound_prepositions": {"value": 4.348, "count": 1, "found": {"в целях": 1}},
        "parentheticals": {"value": 0.0, "count": 0, "found": {}},
        "cliches": {"value": 4.348, "count": 1, "found": {"в кратчайшие сроки": 1}}
      },
      "warnings": [
        "Слов в тексте: 23, меньше 200. Нормы сервисов рассчитаны на тексты сайтов в несколько сотен слов: на коротком тексте тошнота, заспамленность и естественность по Ципфу неинформативны, прочтение тошноты и водности по нормам - грубая оценка"
      ]
    }
    ```

## Parameters

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `text` | `string` | `""` | Text in Russian |
| `path` | `string` | `null` | Absolute path to a file with the text or a [link](find_texts.md) `ruts://datasets/...` instead of `text` |
| `groups` | `array[string]` | `["basic", "readability"]` | [Groups](#groups) of statistics; each is a key of the response |
| `distributions` | `boolean` | `false` | Add the distributions of words by letters and syllables and of punctuation marks by type (the `basic` group) |
| `readability_preset` | `string` | `"plainrussian"` | Coefficients of the Flesch-Kincaid test (with `academic` also of the Flesch index), on which the consensus grade depends as well: `plainrussian` is calibrated by school grades and fits any text; `fiction` - Oborneva's coefficients from fiction, gives a grade several years higher; `academic` - the coefficients of Solovyev, Ivanov and Solnyshkina from textbooks for grades 5-11 |
| `reader_grade` | `integer` | `null` | Reader's grade, from 1 to 11, for the stage norms (the `level_*` features of the `readability` group); not given - the consensus grade of the text, with a warning |
| `norms_genre` | `string` | `null` | Genre of the stage norms: `fiction` - fiction texts (norms for grades 1-3, 4-6 and 10-11), `textbook` - textbooks (all stages of grades 1-11); not given - `fiction`, with a warning |
| `blank_lines` | `boolean` | `false` | A paragraph is the part of the text between blank lines rather than a line (the `cohesion` group) |
| `descriptions` | `boolean` | `true` | Add descriptions to the statistics |
| `per_text` | `array[string]` | `[]` | Statistics «group.key» (`verse.meter`, `readability.consensus_grade`), up to 10, for every text of the query link in `path`: the response is a table of texts instead of the groups |

## Groups { #groups }

| Group | What it computes | Data |
| :---- | :--------------- | :--- |
| [`basic`](#basic) | Sentences, words, syllables, characters, long and complex words | - |
| [`readability`](#readability) | Consensus grade and readability formulas with the school grade and reader age | - |
| [`diversity`](#diversity) | Lexical diversity | - |
| [`morph`](#morph) | Parts of speech, grammatical features, verb forms | - |
| [`phon`](#phon) | Sound classes, consonant clusters, word junctions, alliteration and assonance | - |
| [`cohesion`](#cohesion) | Cohesion: overlaps between sentences and paragraphs, givenness, connectives | - |
| [`style`](#style) | SEO metrics with the norms of services and officialese markers | - |
| [`lexical`](#lexical) | Word frequency, frequency bands, surprisal | frequency dictionary |
| [`verse`](#verse) | Meter, rhyme schemes, line endings | stress dictionary |
| [`syntax`](#syntax) | Syntax by the dependency tree | - |
| [`unadapted_readability`](#unadapted_readability) | Readability formulas of other languages | - |

How to download the dictionaries is described in [Dictionaries](../installation.md#data). Without a dictionary a group does not fail: the metrics that need it are not computed, and a warning names the command that downloads it.

<div class="metric-card" markdown>

### Basic statistics { #basic }

`basic` · [BasicStats](https://sergeyshk.github.io/ruTS/en/stats/basic_stats/)
{ .metric-meta }

Sentences, words, syllables, characters, letters, spaces and punctuation marks; unique, long (from 6 letters), complex (from 4 syllables), simple, monosyllabic and polysyllabic words; the entropy of word lengths in letters and syllables. A count of words or characters comes with its share of all words or characters (`share`). With `distributions=true` the group adds the distributions of words by letters and syllables and of punctuation marks by type.

</div>

<div class="metric-card" markdown>

### Readability { #readability }

`readability` · [ReadabilityStats](https://sergeyshk.github.io/ruTS/en/stats/readability_stats/) · [`ruts://scales/readability`](../resources.md#resources)
{ .metric-meta }

Consensus grade and the formulas of Flesch-Kincaid, Flesch, Coleman-Liau, SMOG, ARI, LIX, RIX, Solovyev-Ivanov-Solnyshkina, Matskovsky, Tuldava, Dale-Chall and Gunning, reading time. The grade formulas and the consensus grade read as a school grade and reader age, the Flesch index, LIX and RIX as a band of their own scale; the Matskovsky and Tuldava formulas and the reading time have no scale. The coefficients of the Flesch-Kincaid test and the Flesch index are set by `readability_preset`, the other formulas do not depend on it. Numbers are not counted as words. On a text shorter than 30 sentences the formulas are unstable, and on a text whose punctuation is lost they mean nothing: the response warns about both.

The `level_*` features - words per sentence, letters per word, the share of words of five syllables and more, MTLD and, with `reader_grade`, the consensus grade - are compared with the texts of a school stage in ruTS: `norm` holds their quartiles, `stage` and `genre` name the stage and the genre, and the reading is below, within or above the norm of the stage. The stage is that of `reader_grade`, or without it that of the consensus grade, which is too high for textbooks and too low for the texts of the senior grades: the response warns about it. There are no norms for the fiction of grades 7-9 and above grade 11; they do not fit a text shorter than 100 words.

</div>

<div class="metric-card" markdown>

### Lexical diversity { #diversity }

`diversity` · [DiversityStats](https://sergeyshk.github.io/ruTS/en/stats/diversity_stats/)
{ .metric-meta }

TTR and its corrections, MATTR, MSTTR, MTLD, HD-D, the indices of Simpson, Yule and Honoré, Orlov's Z, entropy, the laws of Zipf and Heaps, burstiness of frequent words. On a text shorter than 50 words the measures are unstable, and on a text shorter than 200 words texts are better compared by MATTR, MTLD and HD-D: the response warns about it.

</div>

<div class="metric-card" markdown>

### Morphology { #morph }

`morph` · [MorphStats](https://sergeyshk.github.io/ruTS/en/stats/morph_stats/)
{ .metric-meta }

Parts of speech and grammatical features by ruMorph in the context of the sentence and the shares of verb forms: moods, infinitive, participles, converbs, perfective aspect, passive and reflexive forms. The value of a feature is the number of words with each of its values, labeled as in ruTS, and `share` gives their shares of all words.

</div>

<div class="metric-card" markdown>

### Phonostatistics { #phon }

`phon` · [PhonStats](https://sergeyshk.github.io/ruTS/en/stats/phon_stats/)
{ .metric-meta }

Shares of vowels, sonorant, voiced and voiceless consonants, heavy consonant clusters, hiatuses inside words and at word junctions, junctions of words with 4 or more consonants in a row, harshness, open syllables, the indices of alliteration and assonance. Computed by letters, without stress, devoicing and reduction. The indices of alliteration and assonance are random on a text shorter than 100 words, and the response warns about it.

</div>

<div class="metric-card" markdown>

### Cohesion { #cohesion }

`cohesion` · [CohesionStats](https://sergeyshk.github.io/ruTS/en/stats/cohesion_stats/)
{ .metric-meta }

Cohesion after Coh-Metrix and TAACO: overlaps of nouns, arguments and content words between sentences - adjacent ones, all pairs and the next two - and between adjacent paragraphs, pronouns, givenness, repetition of tense and aspect, connectives by class per 1000 words. A paragraph is a line of the text, with `blank_lines` the part of the text between blank lines. Connectives are split by their place in the sentence: intersentential ones open it («Однако», «Поэтому»), the others are intrasentential, including subordinating conjunctions and prepositions at the start of a sentence («Когда он пришел»).

</div>

<div class="metric-card" markdown>

### Style { #style }

`style` · [StyleStats](https://sergeyshk.github.io/ruTS/en/stats/style_stats/) · [`ruts://scales/style`](../resources.md#resources)
{ .metric-meta }

SEO metrics by word forms - classic and academic nausea and water content read by the norms of Advego and Text.ru, spam score and naturalness by Zipf's law without norms - and the lexical markers of officialese: verbal nouns, compound prepositions, parenthetical words, clichés. The norms are meant for website texts of a few hundred words and do not apply to fiction; on a text shorter than 200 or longer than 1000 words the response warns about it.

Beyond the metrics of ruTS the group gives the number of words `n_words`, the most frequent word forms `top_words` and the most frequent content words `nausea_words`, by which the academic nausea is computed. The officialese markers come with the number of occurrences `count` and the words and phrases found `found`. The syntactic markers of officialese are in the [`syntax`](#syntax) group: to check a text for officialese, take both groups.

</div>

<div class="metric-card" markdown>

### Lexical sophistication { #lexical }

`lexical` · [LexicalStats](https://sergeyshk.github.io/ruTS/en/stats/lexical_stats/) · frequency dictionary
{ .metric-meta }

Share of words found in the frequency dictionary of Lyashevskaya and Sharoff, mean frequency (ipm) and its logarithm, range and dispersion over the corpus, surprisal and perplexity, shares of words from the 1000-10000 most frequent lemmas, lexical density, the shares of proper nouns and abbreviations (acronyms, graphic abbreviations, initials). Without the dictionary the group computes only the shares of frequency bands, the lexical density and the shares of proper nouns and abbreviations.

</div>

<div class="metric-card" markdown>

### Verse { #verse }

`verse` · [VerseStats](https://sergeyshk.github.io/ruTS/en/stats/verse_stats/) · stress dictionary
{ .metric-meta }

Lines and stanzas, meter and number of feet, deviations from the meter and skipped stresses, share of rhymed lines and rhyme schemes, masculine, feminine and dactylic endings. A line of the text is a line of verse, a blank line separates stanzas; a title and the name of the author count as lines too, so leave them out. A stress mark in the text («замо́к») outweighs the dictionary.

</div>

<div class="metric-card" markdown>

### Syntax { #syntax }

`syntax` · [SyntaxStats](https://sergeyshk.github.io/ruTS/en/stats/syntax_stats/)
{ .metric-meta }

Syntax by the dependency tree of ruSyntax: dependency length, depth and branching of the tree, words before the head of the sentence, verb valency, clauses, subordinate and infinitive clauses, the L2SCA complexity indices (T-units, verb, coordinate and complex nominal phrases), coordination chains, noun modifiers, prepositional chains, chains of genitives and nominal chains («рост цен на нефть»), participial and adverbial phrases, passive, infinitives, negations, split predicates («оказать помощь»), the order of subjects and objects, the similarity of adjacent sentences, the ratio of nouns to verbs. An infinitive clause («хочу спать», «пришел, чтобы помочь») is a clause of its own but not a subordinate one, while a modal or phasal combination («может уйти», «начал читать») is one clause. On a long text parsing takes seconds.

</div>

<div class="metric-card" markdown>

### Formulas of other languages { #unadapted_readability }

`unadapted_readability` · [UnadaptedReadabilityStats](https://sergeyshk.github.io/ruTS/en/stats/unadapted_readability_stats/)
{ .metric-meta }

Readability formulas of English, German and Italian with their original coefficients: FORCAST, Linsear Write, Powers-Sumner-Kearl, EFLAW, four Vienna formulas, Dickes-Steiwer, Gulpease, Fucks, Strain, ELF and Wheeler-Smith. They are computed from the letters and syllables of Russian words without calibration: the values compare Russian texts with each other and with other tools but give no Russian school grade and have no scale. The description of every formula names its language and direction: the greater, the harder or the easier the text.

</div>

## Result { #result }

A key for each requested group and `warnings`. A statistic of a group is an object with the fields:

| Field | Type | Description |
| :---- | :--- | :---------- |
| `value` | `number` / `string` / `object` | Value; `null` - the statistic is undefined on this text |
| `share` | `number` / `object` | Share of all words or characters, if there is one |
| `interpretation` | `string` | Reading by a scale or a norm of ruTS, if there is a scale: the grade and age of the reader, the band of the Flesch index, the Text.ru norm |
| `count` | `integer` | For the officialese markers of the `style` group: the number of occurrences |
| `found` | `object` | For the officialese markers of the `style` group: the words and phrases found with their frequencies, up to the 20 most frequent |
| `stage` | `string` | For the `level_*` features: the school stage whose norm they are compared with |
| `genre` | `string` | For the `level_*` features: the genre of the norm |
| `norm` | `array[number]` | For the `level_*` features: the norm, the quartiles of the texts of the stage |
| `description` | `string` | What the statistic computes; absent with `descriptions=false` |

With `per_text` the response has the keys `per_text` and `warnings`. In `per_text`:

| Field | Type | Description |
| :---- | :--- | :---------- |
| `stats` | `array[string]` | The requested statistics |
| `rows` | `array[object]` | A row per text: the link `path`, the title `title` and the values by the keys «group.key», `null` where the group does not give the statistic; the rows are limited to about 40,000 characters, and a warning tells how many are shown |
| `summary` | `object` | A summary of every statistic over all the texts: the number of texts `n` and for numbers the mean `mean`, the smallest `min` and the largest `max`, for strings (the meter) the frequencies of the values `counts`, for dictionaries (parts of speech, rhyme schemes) the summed frequencies `totals`, up to the 20 most frequent |

A warning that several texts have comes once with the number of the texts, and the differing numbers in it as a range («Предложений в тексте: 1-3, меньше 30... (текстов: 30)»).
