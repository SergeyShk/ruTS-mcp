from fastmcp import FastMCP

from . import __version__
from .compare import compare_texts, keyness
from .corpus import collocations, dispersion, kwic
from .datasets import datasets_status, find_texts
from .prompts import (
    compare_review,
    officialese_review,
    readability_review,
    seo_review,
    verse_review,
)
from .resources import data_status, readability_scales, style_norms
from .tools import analyze_text
from .visualize import visualize

INSTRUCTIONS = """Статистики русских текстов, которые считает библиотека ruTS. Инструменты измеряют текст, чтобы не оценивать его на глаз: у каждого значения есть описание того, что оно считает, а предупреждения результата говорят, когда значения не имеют смысла для текста.

Для каких задач вызывать:
- для какого возраста и класса текст, насколько он труден - analyze_text с группами basic и readability (и syntax);
- канцелярит и бюрократический стиль - analyze_text с группами style и syntax;
- метр, размер, рифма, окончания строк и звукопись стихотворения - analyze_text с группами verse и phon;
- морфология, лексическое разнообразие, связность, частотность лексики - analyze_text с группами morph, diversity, cohesion, lexical;
- SEO-метрики текста для сайта (тошнота, водность, заспамленность) - analyze_text с группой style;
- формулы удобочитаемости других языков для сравнения с другими инструментами - analyze_text с группой unadapted_readability;
- ключевые слова текста относительно языка или другого текста - keyness;
- как употребляется слово, цитаты с контекстом - kwic;
- устойчивые сочетания и сочетаемость слова - collocations; равномерность слова по тексту - dispersion;
- чем различаются два текста или корпуса по стилю, авторство, текст человека или модели - compare_texts;
- показать распределение картинкой (закон Ципфа, длины предложений, места слов, ритм стиха) - visualize;
- эталонный текст или корпус (стихи поэта, проза классика, тексты для класса школы) - find_texts, затем его ссылки в path, reference_path, a_paths или b_paths.

Текст из файла передавайте через path, а не пересылайте целиком. Шкалы прочтения - в ресурсах ruts://scales/readability и ruts://scales/style, скачаны ли словари - в ruts://data, наборы данных ruTS - в ruts://datasets."""
READ_ONLY = {"readOnlyHint": True, "idempotentHint": True, "openWorldHint": False}

mcp = FastMCP("ruTS-mcp", instructions=INSTRUCTIONS, version=__version__)
mcp.tool(analyze_text, title="Анализ русского текста", annotations=READ_ONLY)
mcp.tool(kwic, title="Конкорданс", annotations=READ_ONLY)
mcp.tool(collocations, title="Коллокации", annotations=READ_ONLY)
mcp.tool(dispersion, title="Дисперсия слов", annotations=READ_ONLY)
mcp.tool(keyness, title="Ключевые слова", annotations=READ_ONLY)
mcp.tool(compare_texts, title="Сравнение корпусов", annotations=READ_ONLY)
mcp.tool(visualize, title="Графики текста", annotations=READ_ONLY)
mcp.tool(find_texts, title="Тексты наборов данных", annotations=READ_ONLY)

mcp.resource(
    "ruts://scales/readability",
    title="Шкалы удобочитаемости",
    description="Классы и возраст читателя для формул класса, полосы индекса Флеша и LIX, "
    "классы RIX, нормы школьных ступеней по жанрам",
    mime_type="text/markdown",
)(readability_scales)
mcp.resource(
    "ruts://scales/style",
    title="Нормы стиля",
    description="Нормы SEO-сервисов для тошноты и водности",
    mime_type="text/markdown",
)(style_norms)
mcp.resource(
    "ruts://data",
    title="Данные сервера",
    description="Каталог данных и состояние словарей: что скачано и как скачать",
    mime_type="text/markdown",
)(data_status)
mcp.resource(
    "ruts://datasets",
    title="Наборы данных",
    description="Наборы текстов ruTS: что в них, фильтры find_texts и скачаны ли они",
    mime_type="text/markdown",
)(datasets_status)

mcp.prompt(readability_review, title="Удобочитаемость текста")
mcp.prompt(officialese_review, title="Канцелярит")
mcp.prompt(verse_review, title="Разбор стихотворения")
mcp.prompt(seo_review, title="SEO-проверка текста")
mcp.prompt(compare_review, title="Сравнение двух текстов")
