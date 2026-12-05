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

`period_year` is absent where a dashboard does not expose an explicit year. The age-in-months fields in the child nutrition workbooks are not interpreted as calendar years.

## Collection method

1. `catalog` saves the NIH page, Blogger pages feed and each linked Blogger page. It extracts the Tableau embed and records source URLs and checksums.
2. `fetch` starts a Tableau Public session using the current `startSession` protocol and saves configuration plus the chunked bootstrap response.
3. Every visible dashboard tab is opened. Initial and navigation states are stored separately.
4. For every partially selected filter, the collector visits every published value. Multiple partial filters on one worksheet are visited as their Cartesian combinations, so pairs such as region × neoplasm are not reduced to the last selected value.
5. Each source is published atomically only after all its commands succeed. Worksheet JSON files have row/column counts and SHA-256 in `data/catalog/tableau.json`.

The new Oncology and CVD workbooks open on navigation screens with no worksheets. This is a valid empty initial state, not a failed extraction; the analytical tabs are present as `navigation` states.

## Provenance and limits

`meta_source` links each source to its NIH/Blogger and Tableau URLs. `meta_snapshot` records raw config/bootstrap checksums, `meta_state` records the exact dashboard/filter state, and `meta_worksheet_snapshot` identifies the JSON file for every worksheet.

The database contains aggregates exposed in visualization models. It is not a patient-level extract and does not claim to reproduce the complete underlying Tableau data sources. Rights to the source data remain with the NIH/NHIAC publisher.

Mapbox tile-service tokens are presentation credentials, not health data. They are replaced with `[redacted-mapbox-token]` when snapshots are saved; Tableau chunk lengths and SHA-256 manifests are recomputed. No measure or category value is changed.
