from pathlib import Path
from textwrap import dedent

import duckdb
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]
SOURCES = [
    "blog-page_14", "blog-page_21", "blog-page_991", "blog-page_12", "blog-page", "blog-page_75",
    "blog-page_7", "blog-page_20", "blog-page_18", "blog-page_78", "blog-page_15", "blog-page_3",
    "blog-page_19", "blog-page_28", "0-2",
]
TEXT = {
    "en": {
        "title": "Armenia NIH health analytics: DuckDB examples",
        "intro": "This notebook uses the collected Tableau snapshot: {sources} NIH-linked pages, {workbooks} workbooks, {states} states, {cells} raw cells and {observations} observations. All queries run locally against `data/arm_nih_data.duckdb`.",
        "inventory": "## 1. Source inventory\n\nAll 15 topics and the 11 canonical workbooks. `worksheet_rows` counts collected source rows; `observations` counts normalized value/alias fields.",
        "analytical": "## 2. One analytical view\n\n`v_observation` combines source, dashboard state, worksheet, field, year, region, value and trilingual labels. `field_label_*` describes the measure/dimension; `label_*` translates a categorical value when one exists.",
        "states": "## 3. Default and expanded states\n\nUse `v_default_observation` for initial/directly navigated dashboards, `v_filter_observation` for additional filter combinations and `v_parameter_observation` for the other values of a dashboard parameter. State counts below cover states with observations; empty navigation/note screens remain in `meta_state`. The filter example shows the old oncology workbook, where region and neoplasm filters were expanded as combinations. The parameter example shows the year selector of the new oncology workbook: `parameter_json` holds the selected year for the published default and for every other value.",
        "demography": "## 4. Demographics: live births\n\nThe query joins the indicator label and the numeric measure within the same mark (`row_num`) of a worksheet, so values of different Tableau panes are never combined.",
        "diabetes": "## 5. Diabetes: prevalence by type\n\nAbsolute published values for type 1 and type 2 diabetes. No rates or percentages are recalculated.",
        "regional": "## 6. Regional resources: attached population\n\nEach filter state contributes one region to this chart. Latitude/longitude fields are deliberately excluded.",
        "cvd": "## 7. Cardiovascular analysis: largest patient counts\n\nTop disease categories in the new CVD workbook. The plain patient-count field is selected, excluding percentage-of-total variants. This worksheet draws its marks in several panes — totals repeated on three axes, a split by sex, the leading region and age group — so the query takes the totals from pane 0 through `pane_index`.",
        "nutrition": "## 8. Child nutrition: stunting by region\n\nPublished counts from the 0–2 nutrition workbook. Cross-sectional records are not assigned an invented calendar year.",
        "topics": "## 9. Numeric examples for every topic\n\nFive numeric observations per source, excluding coordinates, year-only fields and the constant `MAX(1)` that lays out a tile. These samples demonstrate one access pattern for all 15 topics; use `source_id`, `state_id`, `worksheet_name`, `field_key` and `filter_json` for precise subsetting.",
        "translation": "## 10. Trilingual terminology search\n\nThe translation memory distinguishes terminology overrides, official Tableau aliases and model translations. `reviewed` is `true` only for labels checked by a person; none has been checked yet.",
        "lineage": "## 11. Trace a value to its raw snapshot\n\nThe Python check reads the worksheet JSON identified by DuckDB, verifies its SHA-256 and compares the exact zero-based row/column value.",
        "qc": "## 12. Quality checks\n\nAll checks must be `PASS` for this snapshot. Translation checks can be `WARN` during the first pre-translation build.",
        "year": "Year", "births": "Live births", "births_title": "Live births in Armenia, 2010–2025",
        "type1": "Type 1", "type2": "Type 2", "diabetes_title": "Diabetes prevalence by type", "patients": "Patients",
        "region": "Region", "population": "Attached population", "population_title": "Attached population by region, 2025",
        "disease": "Disease", "cvd_title": "CVD: largest published patient counts",
        "stunting": "Stunting cases", "nutrition_title": "Stunting in children aged 0–2 by region",
        "sample": "Numeric sample", "close": "The database connection is now closed. Re-run all cells after rebuilding the database.",
    },
    "ru": {
        "title": "Аналитика здравоохранения Армении NIH: примеры DuckDB",
        "intro": "Тетрадь использует собранный снимок Tableau: страниц по ссылкам NIH — {sources}, рабочих книг — {workbooks}, состояний — {states}, исходных ячеек — {cells}, наблюдений — {observations}. Все запросы выполняются локально к `data/arm_nih_data.duckdb`.",
        "inventory": "## 1. Перечень источников\n\nВсе 15 тем и 11 канонических рабочих книг. `worksheet_rows` — число исходных строк, `observations` — число нормализованных полей value/alias.",
        "analytical": "## 2. Единое аналитическое представление\n\n`v_observation` объединяет источник, состояние панели, лист, поле, год, регион, значение и трёхъязычные подписи. `field_label_*` описывает показатель/измерение, а `label_*` переводит категориальное значение, если оно есть.",
        "states": "## 3. Начальные и расширенные состояния\n\nИспользуйте `v_default_observation` для начальных/навигационных панелей, `v_filter_observation` для дополнительных комбинаций фильтров и `v_parameter_observation` для остальных значений параметра панели. Подсчёт ниже охватывает состояния с наблюдениями; пустые навигационные экраны/заметки остаются в `meta_state`. Пример с фильтрами — старая онкологическая книга с комбинациями региона и нозологии. Пример с параметром — селектор года новой онкологической книги: `parameter_json` содержит выбранный год и для опубликованного значения по умолчанию, и для каждого другого значения.",
        "demography": "## 4. Демография: живорождённые\n\nЗапрос соединяет подпись показателя и числовую меру внутри одной отметки (`row_num`) листа, поэтому значения разных панелей Tableau не смешиваются.",
        "diabetes": "## 5. Диабет: распространённость по типам\n\nОпубликованные абсолютные значения для диабета 1 и 2 типов. Доли и проценты не пересчитываются.",
        "regional": "## 6. Региональные ресурсы: прикреплённое население\n\nКаждое filter-состояние даёт один регион. Поля широты и долготы исключены.",
        "cvd": "## 7. Сердечно-сосудистые болезни: наибольшие числа пациентов\n\nОсновные категории болезней новой CVD-книги. Выбрано простое поле числа пациентов, без вариантов «процент от итога». Этот лист рисует отметки в нескольких панелях — итоги, повторённые на трёх осях, разбивка по полу, лидирующие регион и возрастная группа, — поэтому запрос берёт итоги из панели 0 через `pane_index`.",
        "nutrition": "## 8. Питание детей: задержка роста по регионам\n\nОпубликованные количества из книги о питании детей 0–2 лет. Поперечным записям не присваивается выдуманный календарный год.",
        "topics": "## 9. Числовые примеры для всех тем\n\nПо пять числовых наблюдений на источник, исключая координаты, поля, содержащие только год, и константу `MAX(1)`, которая размечает плитку. Для точной выборки используйте `source_id`, `state_id`, `worksheet_name`, `field_key` и `filter_json`.",
        "translation": "## 10. Поиск по трёхъязычной терминологии\n\nПамять различает терминологические правки, официальные alias Tableau и модельные переводы. `reviewed` равен `true` только для подписей, проверенных человеком; пока не проверена ни одна.",
        "lineage": "## 11. Прослеживание значения до исходного снимка\n\nPython читает JSON листа, указанный в DuckDB, проверяет SHA-256 и сравнивает значение по нулевым координатам строки/столбца.",
        "qc": "## 12. Проверки качества\n\nДля итогового снимка все проверки должны быть `PASS`. Проверки перевода могут быть `WARN` при первой сборке до перевода.",
        "year": "Год", "births": "Живорождённые", "births_title": "Живорождённые в Армении, 2010–2025",
        "type1": "Тип 1", "type2": "Тип 2", "diabetes_title": "Распространённость диабета по типам", "patients": "Пациенты",
        "region": "Регион", "population": "Прикреплённое население", "population_title": "Прикреплённое население по регионам, 2025",
        "disease": "Заболевание", "cvd_title": "CVD: наибольшие опубликованные числа пациентов",
        "stunting": "Случаи задержки роста", "nutrition_title": "Задержка роста детей 0–2 лет по регионам",
        "sample": "Числовой пример", "close": "Соединение с базой закрыто. После пересборки базы выполните все ячейки заново.",
    },
    "hy": {
        "title": "Հայաստանի NIH առողջապահական վերլուծություն. DuckDB օրինակներ",
        "intro": "Այս նոթբուքը օգտագործում է Tableau-ի հավաքագրված պատկերացուցանիշը՝ NIH-ի հղումով {sources} էջ, {workbooks} աշխատանքային գիրք, {states} վիճակ, {cells} սկզբնական բջիջ և {observations} դիտարկում։ Բոլոր հարցումները կատարվում են տեղային `data/arm_nih_data.duckdb` բազայի նկատմամբ։",
        "inventory": "## 1. Աղբյուրների ցանկ\n\nԲոլոր 15 թեմաները և 11 կանոնական աշխատանքային գրքերը։ `worksheet_rows`-ը սկզբնական տողերի քանակն է, `observations`-ը՝ նորմալացված value/alias դաշտերի քանակը։",
        "analytical": "## 2. Միասնական վերլուծական տեսարան\n\n`v_observation`-ը միացնում է աղբյուրը, վահանակի վիճակը, թերթը, դաշտը, տարին, մարզը, արժեքը և եռալեզու պիտակները։ `field_label_*`-ը նկարագրում է ցուցանիշը/չափումը, իսկ `label_*`-ը թարգմանում է կատեգորիական արժեքը, եթե այն առկա է։",
        "states": "## 3. Սկզբնական և ընդլայնված վիճակներ\n\nՕգտագործեք `v_default_observation` սկզբնական/նավիգացիոն վահանակների, `v_filter_observation` ֆիլտրերի լրացուցիչ զուգակցումների և `v_parameter_observation` վահանակի պարամետրի մյուս արժեքների համար։ Ստորևի քանակները ներառում են դիտարկումներ ունեցող վիճակները, իսկ դատարկ նավիգացիոն էկրանները/նոթագրությունները մնում են `meta_state`-ում։ Ֆիլտրերի օրինակը հին օնկոլոգիական գիրքն է՝ մարզի և նոզոլոգիայի զուգակցումներով։ Պարամետրի օրինակը նոր օնկոլոգիական գրքի տարվա ընտրիչն է. `parameter_json`-ը պարունակում է ընտրված տարին թե՛ հրապարակված լռելյայն արժեքի, թե՛ յուրաքանչյուր այլ արժեքի համար։",
        "demography": "## 4. Ժողովրդագրություն. կենդանի ծնվածներ\n\nՀարցումը միացնում է ցուցանիշի պիտակը և թվային չափը թերթի նույն նիշի (`row_num`) ներսում, ուստի Tableau-ի տարբեր պանելների արժեքները չեն խառնվում։",
        "diabetes": "## 5. Դիաբետ. տարածվածություն ըստ տիպի\n\n1 և 2 տիպի դիաբետի հրապարակված բացարձակ արժեքներ։ Տոկոսները չեն վերահաշվարկվում։",
        "regional": "## 6. Մարզային ռեսուրսներ. կցագրված բնակչություն\n\nՅուրաքանչյուր filter վիճակ տալիս է մեկ մարզ։ Լայնության և երկարության դաշտերը բացառված են։",
        "cvd": "## 7. Սրտանոթային հիվանդություններ. պացիենտների ամենամեծ քանակներ\n\nՆոր CVD գրքի հիվանդությունների հիմնական կատեգորիաները։ Ընտրված է պացիենտների թվի պարզ դաշտը՝ առանց «ընդհանուրի տոկոս» տարբերակների։ Այս թերթը նիշերը գծում է մի քանի պանելներում՝ երեք առանցքի վրա կրկնվող հանրագումարներ, բաշխում ըստ սեռի, առաջատար մարզ և տարիքային խումբ, ուստի հարցումը հանրագումարները վերցնում է 0 պանելից՝ `pane_index`-ի միջոցով։",
        "nutrition": "## 8. Երեխաների սնուցում. թերաճություն ըստ մարզերի\n\n0–2 տարեկան երեխաների սնուցման գրքի հրապարակված քանակներ։ Հատվածային գրառումներին հորինված օրացուցային տարի չի վերագրվում։",
        "topics": "## 9. Թվային օրինակներ բոլոր թեմաների համար\n\nՅուրաքանչյուր աղբյուրից հինգ թվային դիտարկում՝ բացառելով կոորդինատները, միայն տարի պարունակող դաշտերը և սալիկը դասավորող `MAX(1)` հաստատունը։ Ճշգրիտ ընտրման համար օգտագործեք `source_id`, `state_id`, `worksheet_name`, `field_key` և `filter_json`։",
        "translation": "## 10. Եռալեզու տերմինաբանության որոնում\n\nՀիշողությունը տարբերում է տերմինաբանական ուղղումները, Tableau-ի պաշտոնական alias-ները և մոդելային թարգմանությունները։ `reviewed`-ը `true` է միայն մարդու ստուգած պիտակների համար. դեռ ոչ մեկը ստուգված չէ։",
        "lineage": "## 11. Արժեքի հետագծում մինչև սկզբնական պատկերացուցանիշ\n\nPython-ը կարդում է DuckDB-ում նշված թերթի JSON-ը, ստուգում SHA-256-ը և համեմատում տողի/սյան զրոյական կոորդինատների արժեքը։",
        "qc": "## 12. Որակի ստուգումներ\n\nՎերջնական պատկերացուցանիշի բոլոր ստուգումները պետք է լինեն `PASS`։ Թարգմանության ստուգումները կարող են լինել `WARN` առաջին նախաթարգմանական կառուցման ժամանակ։",
        "year": "Տարի", "births": "Կենդանի ծնվածներ", "births_title": "Կենդանի ծնվածներ Հայաստանում, 2010–2025",
        "type1": "Տիպ 1", "type2": "Տիպ 2", "diabetes_title": "Դիաբետի տարածվածություն ըստ տիպի", "patients": "Պացիենտներ",
        "region": "Մարզ", "population": "Կցագրված բնակչություն", "population_title": "Կցագրված բնակչություն ըստ մարզերի, 2025",
        "disease": "Հիվանդություն", "cvd_title": "CVD. պացիենտների ամենամեծ հրապարակված քանակներ",
        "stunting": "Թերաճության դեպքեր", "nutrition_title": "0–2 տարեկան երեխաների թերաճություն ըստ մարզերի",
        "sample": "Թվային օրինակ", "close": "Բազայի կապը փակված է։ Բազան վերակառուցելուց հետո կրկին գործարկեք բոլոր բջիջները։",
    },
}


def markdown(notebook, text):
    notebook.cells.append(nbf.v4.new_markdown_cell(dedent(text).strip()))


def code(notebook, text):
    notebook.cells.append(nbf.v4.new_code_cell(dedent(text).strip()))


def snapshot_figures(lang: str) -> dict:
    """Counts quoted in the introduction, read from the database that the notebooks query."""
    connection = duckdb.connect(str(ROOT / "data" / "arm_nih_data.duckdb"), read_only=True)
    try:
        figures = {name: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0] for name, table in (
            ("sources", "meta_source"), ("workbooks", "meta_workbook"), ("states", "meta_state"),
            ("cells", "raw_tableau_cell"), ("observations", "observation"))}
    finally:
        connection.close()
    separator = "," if lang == "en" else "\u00a0"
    return {name: f"{value:,}".replace(",", separator) for name, value in figures.items()}


def generate(lang: str, text: dict) -> None:
    nb = nbf.v4.new_notebook()
    nb.metadata["kernelspec"] = {"display_name": "Python 3", "language": "python", "name": "python3"}
    nb.metadata["language_info"] = {"name": "python", "version": "3.12"}
    markdown(nb, f"# {text['title']}\n\n{text['intro'].format(**snapshot_figures(lang))}")
    code(nb, """
        from pathlib import Path
        import hashlib
        import json

        import duckdb
        import matplotlib.pyplot as plt
        import pandas as pd
        from IPython.display import display

        %matplotlib inline
        pd.set_option("display.max_colwidth", 100)
        ROOT = Path("../..").resolve()
        DB_PATH = ROOT / "data" / "arm_nih_data.duckdb"
        con = duckdb.connect(str(DB_PATH), read_only=True)
        print(DB_PATH.relative_to(ROOT))
    """)
    markdown(nb, text["inventory"])
    code(nb, f"""
        inventory = con.execute('''
            SELECT source_id, title_{lang} AS topic, workbook_id, state_count,
                   worksheet_rows, observations, numeric_observations, first_year, last_year
            FROM v_source_inventory
            ORDER BY source_id
        ''').fetchdf()
        inventory["_order"] = inventory["source_id"].map({{source_id: index for index, source_id in enumerate({SOURCES!r})}})
        display(inventory.sort_values("_order").drop(columns="_order").reset_index(drop=True))
        workbooks = con.execute("SELECT * FROM v_workbook_inventory ORDER BY workbook_id").fetchdf()
        display(workbooks)
    """)
    markdown(nb, text["analytical"])
    code(nb, f"""
        example = con.execute('''
            SELECT source_id, state_id, extraction_method, worksheet_name,
                   field_label_{lang} AS field, period_year, region_{lang} AS region,
                   label_{lang} AS category, value_number, value_text, alias_text
            FROM v_observation
            WHERE field_label_{lang} IS NOT NULL
              AND source_id = 'blog-page_14'
              AND state_id = 'initial'
            ORDER BY worksheet_index, row_num, field_key
            LIMIT 15
        ''').fetchdf()
        display(example)
    """)
    markdown(nb, text["states"])
    code(nb, f"""
        state_counts = con.execute('''
            SELECT extraction_method, count(DISTINCT source_id || ':' || state_id) AS states,
                   count(*) AS observations, count(value_number) AS numeric_observations
            FROM v_observation
            GROUP BY extraction_method
            ORDER BY extraction_method
        ''').fetchdf()
        display(state_counts)
        filter_examples = con.execute('''
            SELECT state_id, worksheet_name, filter_json,
                   count(*) AS observations, count(value_number) AS numeric_observations
            FROM v_filter_observation
            WHERE source_id = 'blog-page_78'
            GROUP BY ALL
            ORDER BY state_id, worksheet_name, filter_json
            LIMIT 12
        ''').fetchdf()
        display(filter_examples)
        filter_labels = con.execute('''
            SELECT state_id, column_{lang} AS filter, value_{lang} AS selected_value
            FROM v_state_filter
            WHERE source_id = 'blog-page_78'
            ORDER BY state_id, filter_seq
            LIMIT 20
        ''').fetchdf()
        display(filter_labels)
        parameter_example = con.execute('''
            SELECT json_extract_string(parameter_json, '$[0].value') AS selected_year, extraction_method, state_id,
                   field_caption, value_number
            FROM v_observation
            WHERE source_id = 'blog-page_21'
              AND worksheet_name = 'female'
              AND extraction_method IN ('navigation', 'parameter_value')
              AND value_number IS NOT NULL
            ORDER BY selected_year, state_id, field_caption
        ''').fetchdf()
        display(parameter_example)
    """)
    markdown(nb, text["demography"])
    code(nb, f"""
        births = con.execute(r'''
            SELECT DISTINCT b.period_year AS year, b.value_number AS value
            FROM v_default_observation b
            JOIN v_default_observation l
              USING (source_id, state_id, worksheet_index, row_num)
            WHERE b.source_id = 'blog-page_12'
              AND b.worksheet_name = 'Bnakan ach (2)'
              AND b.field_caption = 'ՀՀ\\RA'
              AND l.field_caption = 'Տեսակ'
              AND l.label_hy LIKE 'Կենդանի ծնվածների թվաքանակը%'
            ORDER BY year
        ''').fetchdf()
        display(births)
        ax = births.plot(x="year", y="value", kind="line", marker="o", figsize=(10, 4), legend=False)
        ax.set_title({text['births_title']!r})
        ax.set_xlabel({text['year']!r})
        ax.set_ylabel({text['births']!r})
        ax.grid(alpha=0.25)
        plt.tight_layout()
        plt.show()
    """)
    markdown(nb, text["diabetes"])
    code(nb, f"""
        diabetes = con.execute('''
            SELECT DISTINCT d.period_year AS year, d.field_caption AS series, d.value_number AS value
            FROM v_default_observation d
            JOIN v_default_observation k
              USING (source_id, state_id, worksheet_index, row_num)
            JOIN v_default_observation a
              USING (source_id, state_id, worksheet_index, row_num)
            WHERE d.source_id = 'blog-page_7'
              AND d.worksheet_name = 'ՇԴ'
              AND d.field_caption IN ('տիպ 1', 'տիպ 2')
              AND k.field_caption = 'Քանակ'
              AND k.label_hy = 'Ընդամենը/Prevalence of diseases'
              AND a.field_caption = 'Արժեք'
              AND a.label_hy = 'բ․ա․'
            ORDER BY year, series
        ''').fetchdf()
        diabetes["series"] = diabetes["series"].map({{"տիպ 1": {text['type1']!r}, "տիպ 2": {text['type2']!r}}})
        display(diabetes)
        diabetes_plot = diabetes.pivot(index="year", columns="series", values="value")
        ax = diabetes_plot.plot(kind="line", marker="o", figsize=(10, 4))
        ax.set_title({text['diabetes_title']!r})
        ax.set_xlabel({text['year']!r})
        ax.set_ylabel({text['patients']!r})
        ax.grid(alpha=0.25)
        plt.tight_layout()
        plt.show()
    """)
    markdown(nb, text["regional"])
    code(nb, f"""
        population = con.execute('''
            SELECT region_{lang} AS region, value_number AS value
            FROM v_filter_observation
            WHERE source_id = 'blog-page_14'
              AND worksheet_name = 'marz'
              AND field_caption = 'SUM(Կցագրված Բնակչության թիվը)'
            ORDER BY value DESC, region
        ''').fetchdf()
        display(population)
        ax = population.plot(x="region", y="value", kind="bar", figsize=(11, 4), legend=False)
        ax.set_title({text['population_title']!r})
        ax.set_xlabel({text['region']!r})
        ax.set_ylabel({text['population']!r})
        ax.tick_params(axis="x", rotation=45)
        plt.tight_layout()
        plt.show()
    """)
    markdown(nb, text["cvd"])
    code(nb, f"""
        cvd = con.execute('''
            SELECT d.label_{lang} AS disease, m.value_number AS value
            FROM v_default_observation m
            JOIN v_default_observation d
              USING (source_id, state_id, worksheet_index, row_num)
            WHERE m.source_id = 'blog-page_991'
              AND m.state_id = 'navigation_002'
              AND m.pane_index = 0
              AND m.field_key = 'AGG(Պացիենտ տարի)'
              AND d.field_caption = 'Հիվանդություն'
            ORDER BY value DESC, disease
            LIMIT 10
        ''').fetchdf()
        display(cvd)
        cvd_plot = cvd.sort_values("value")
        ax = cvd_plot.plot(x="disease", y="value", kind="barh", figsize=(11, 6), legend=False)
        ax.set_title({text['cvd_title']!r})
        ax.set_xlabel({text['patients']!r})
        ax.set_ylabel({text['disease']!r})
        plt.tight_layout()
        plt.show()
    """)
    markdown(nb, text["nutrition"])
    code(nb, f"""
        nutrition = con.execute('''
            SELECT region_{lang} AS region, value_number AS value
            FROM v_default_observation
            WHERE source_id = 'blog-page_28'
              AND state_id = 'initial'
              AND worksheet_name = 'hh iravicjhak'
              AND field_caption = 'SUM(Թերաճություն (Մարզեր))'
            ORDER BY value DESC, region
        ''').fetchdf()
        display(nutrition)
        ax = nutrition.plot(x="region", y="value", kind="bar", figsize=(11, 4), legend=False)
        ax.set_title({text['nutrition_title']!r})
        ax.set_xlabel({text['region']!r})
        ax.set_ylabel({text['stunting']!r})
        ax.tick_params(axis="x", rotation=45)
        plt.tight_layout()
        plt.show()
    """)
    markdown(nb, text["topics"])
    topic_code = """
        for source_id in {SOURCES!r}:
            sample = con.execute('''
                SELECT source_title_{lang} AS topic, worksheet_name,
                       field_label_{lang} AS field, period_year, region_{lang} AS region,
                       label_{lang} AS category, value_number, alias_text
                FROM v_default_observation
                WHERE source_id = ?
                  AND value_number IS NOT NULL
                  AND field_caption NOT LIKE 'Latitude%%'
                  AND field_caption NOT LIKE 'Longitude%%'
                  AND field_caption NOT LIKE 'YEAR%%'
                  AND field_caption NOT LIKE '%%Տարեթիվ%%'
                  AND field_caption NOT LIKE '%%MAX(1)%%'
                  AND field_caption NOT IN ('թվական', 'թվականներ', 'Թվական', 'Թվ', 'Թ․', 'թ․', 'Տ/թ', 'տար', 'SUM(թ․)')
                ORDER BY period_year DESC NULLS LAST, worksheet_name, field_caption, state_id, worksheet_index, row_num, field_key
                LIMIT 5
            ''', [source_id]).fetchdf()
            print()
            print(source_id + ": " + {text['sample']})
            display(sample)
    """
    code(nb, topic_code.replace("{SOURCES!r}", repr(SOURCES)).replace("{lang}", lang).replace("{text['sample']}", repr(text["sample"])))
    markdown(nb, text["translation"])
    code(nb, """
        terminology = con.execute('''
            SELECT hy, en, ru, method, reviewed
            FROM translation
            WHERE hy ILIKE '%սրտ%' OR en ILIKE '%cardio%' OR ru ILIKE '%сердеч%'
            ORDER BY hy
            LIMIT 25
        ''').fetchdf()
        display(terminology)
    """)
    markdown(nb, text["lineage"])
    code(nb, """
        lineage = con.execute('''
            SELECT c.source_id, c.state_id, c.worksheet_index, c.row_num, c.col_num,
                   c.value_text, c.value_number, s.local_path, s.sha256
            FROM raw_tableau_cell c
            JOIN meta_worksheet_snapshot s
              USING (source_id, state_id, worksheet_index)
            WHERE NOT c.is_null
            ORDER BY c.source_id, c.state_id, c.worksheet_index, c.row_num, c.col_num
            LIMIT 1
        ''').fetchone()
        source_id, state_id, worksheet_index, row_num, col_num, value_text, value_number, local_path, expected_sha = lineage
        snapshot_path = ROOT / local_path
        actual_sha = hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
        snapshot_value = json.loads(snapshot_path.read_text(encoding="utf-8"))["data"][row_num][col_num]
        assert actual_sha == expected_sha
        assert snapshot_value == value_text or snapshot_value == value_number
        display({
            "source_id": source_id,
            "state_id": state_id,
            "worksheet_index": worksheet_index,
            "row_num": row_num,
            "col_num": col_num,
            "snapshot_value": snapshot_value,
            "snapshot_file": local_path,
            "sha256_verified": actual_sha == expected_sha,
        })
    """)
    markdown(nb, text["qc"])
    code(nb, """
        qc = con.execute("SELECT * FROM qc_summary ORDER BY check_name").fetchdf()
        display(qc)
        assert set(qc["status"]) == {"PASS"}
    """)
    markdown(nb, text["close"])
    code(nb, "con.close()")
    # nbformat gives every new cell a random id; positional ids keep a regenerated notebook identical to the previous one.
    for position, cell in enumerate(nb.cells, start=1):
        cell["id"] = f"cell-{position:02d}"
    path = ROOT / "docs" / lang / "examples.ipynb"
    path.parent.mkdir(parents=True, exist_ok=True)
    nbf.write(nb, path)
    print(f"Wrote {path}")


if __name__ == "__main__":
    for language, localized_text in TEXT.items():
        generate(language, localized_text)
