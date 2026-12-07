# Sources and coverage

The authoritative entry point is the Armenian National Institute of Health's [Health Analytics Center](https://nih.am/am/subdivisions/health_analytical_center?block=cucahartak). It links to 15 pages on the [NHIAC Blogger site](https://nhiac-armenia.blogspot.com). Those pages embed 11 canonical Tableau Public workbooks; a shared link is resolved to its repository slug during collection.

## Topics

| source_id | topic | temporal coverage and main content |
|---|---|---|
| `blog-page_14` | Regional key indicators | 2025 cross-section: facilities, beds, hospitalizations, visits and medical staff nationally and by region |
| `blog-page_21` | Malignant neoplasms, statistical analysis | 2020–2025: first diagnoses, patients, treatment types, disease stages and deaths |
| `blog-page_991` | Cardiovascular disease analysis | 2020–2025: first diagnoses, treatment, deaths and hospitalizations |
| `blog-page_12` | Demographic indicators | 2010–2025: births, deaths, infant mortality, natural increase and maternal mortality |
| `blog-page` | Cardiovascular diseases | 2010–2025: incidence, prevalence and mortality by disease, sex and region |
| `blog-page_75` | Mental disorders | 2010–2025: incidence, prevalence, deaths and regional indicators |
| `blog-page_7` | Diabetes mellitus | 2010–2025: types 1 and 2, incidence, prevalence, deaths and regions |
| `blog-page_20` | Respiratory diseases | 2010–2025: incidence, prevalence, deaths and regional indicators |
| `blog-page_18` | Injuries and poisoning | 2010–2025: injuries, poisoning, external causes and deaths |
| `blog-page_78` | Malignant neoplasms | 2010–2025: selected neoplasms, incidence, prevalence, regions and deaths |
| `blog-page_15` | Nervous system diseases | 2010–2025: incidence, prevalence, deaths and regions |
| `blog-page_3` | Childbirth assistance | Published cross-section: vaginal births and caesarean sections nationally and by region |
| `blog-page_19` | Maps | Published regional cross-sections for several health indicators |
| `blog-page_28` | Nutritional status, ages 0–2 | Regional, sex and month-of-age indicators, including stunting and underweight |
| `0-2` | Blood tests, ages 0–2 | Haemoglobin testing and anemia categories nationally and by region |

`period_year` is absent where neither the marks, a quick filter, the worksheet title, the year parameter, a dashboard text nor the page title states one year. The age-in-months fields in the child nutrition workbooks are not interpreted as calendar years.

## Collection method

1. `catalog` saves the NIH page, Blogger pages feed and each linked Blogger page. It extracts the Tableau embed and records source URLs and checksums.
2. `fetch` starts a Tableau Public guest session using the current `startSession` protocol and saves configuration plus the chunked bootstrap response. The collector sends the VizQL commands itself and does not depend on a scraping library.
3. Every visible dashboard tab is opened. Initial and navigation states are stored separately, each with all worksheets of its dashboard. The title of every worksheet and the texts of the dashboard are stored with each state: a title can change with a filter or parameter.
4. For every partially selected quick filter, the collector visits every published value. Multiple partial filters on one worksheet are visited as their Cartesian combinations, so pairs such as region × neoplasm are not reduced to the last selected value. A filter state stores the worksheet that owns the filter and every other worksheet that the selection re-rendered with different data; a filter shared by several worksheets is collected once. The server's own filter definition must confirm the requested selection, otherwise the combination is skipped and listed in `discovery.json`.
5. For every quick filter that shows all values — an include filter with every value selected or an exclude filter with nothing excluded — each value is collected alone, one filter at a time, with every other control in its default state. An exclude filter shows one value when every other value is excluded.
6. For every dashboard list parameter — the year selector of the new Oncology and CVD workbooks — every other value is collected as a `parameter_value` state with all worksheets that changed.
7. After each filter or parameter loop the default selection is restored and compared with the default state; collection stops if they differ, so one selection never leaks into the next state.
8. Worksheets are decoded pane by pane. A Tableau worksheet consists of panes, each with its own marks and columns; values are aligned only inside a pane, and panes are stacked as rows rather than joined by position.
9. Every server response — bootstrap, navigation, filter, parameter and restore commands — is kept in order in `commands.json` and `commands/*.json.gz`. `make replay` decodes them again without network access and compares every state and worksheet checksum; `make redecode` writes the decoded states again from them after a decoder change.
10. Each source is published atomically only after all its commands succeed. Worksheet JSON files have row, column, pane and cell counts and SHA-256 in `data/catalog/tableau.json`.

The new Oncology and CVD workbooks open on navigation screens with no worksheets. This is a valid empty initial state, not a failed extraction; the analytical tabs are present as `navigation` states.

## Provenance and limits

`meta_source` links each source to its NIH/Blogger and Tableau URLs. `meta_snapshot` records raw config, bootstrap and command-log checksums, `meta_state` records the exact dashboard, filter or parameter state, and `meta_worksheet_snapshot` identifies the JSON file for every worksheet.

Coverage of interactive controls is deliberate but not exhaustive:

- quick filters that publish "all" as their selection are stored in that state and are not visited value by value;
- filter states are collected at the default parameter value and parameter states at the default filter selection; their cross-product is not collected;
- a parameter is collected on every dashboard that shows its control.

The database contains aggregates exposed in visualization models. It is not a patient-level extract and does not claim to reproduce the complete underlying Tableau data sources. Rights to the source data remain with the NIH/NHIAC publisher.

Mapbox tile-service tokens are presentation credentials, not health data. They are replaced with `[redacted-mapbox-token]` when snapshots are saved; Tableau chunk lengths and SHA-256 manifests are recomputed. No measure or category value is changed.
