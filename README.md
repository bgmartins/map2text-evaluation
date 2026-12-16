# Judging a map description

Given a **map image** and a **description**, the judge returns **one integer from 1 to 5**. The same [system prompt](map-judge.txt) handles a caption, directions, a list or a long narrative. The model extracts evidence. [Python](check_audit.py) calculates the score. No reference caption or second audit prompt is needed.

[Read the two-page ICC paper](icc-abstract/icc-abstract.pdf) · [LaTeX source](icc-abstract/icc-abstract.tex) · [Example descriptions and targets](examples/cases.jsonl)

![Walking route from the station along Hill Street, turning right at the library onto Lake Road to the museum.](examples/walk.png)

> From the station, follow Hill Street to the library. Turn left onto Lake Road and continue to the museum.

The expected score is **2**. Every place and road is present, but turning left sends the walker away from the destination. Changing **left** to **right** gives **5**. [Inspect the evidence for the wrong turn](examples/audit-W02.json).

## Run the judge

### Replay a recorded call offline

The scorer and tests use the Python standard library. Run these commands from the repository root with Python 3.9 or later.

~~~sh
python3 check_audit.py examples/audit-W02.json
python3 check_audit.py examples/audit-D11.json --details
python3 -m unittest discover -s tests -v
~~~

The first command prints `2`. The second shows the loss numerators, denominators, missing map facts, critical flag and score. For a saved record, add `--text candidate.txt` to validate quotations and the order and completeness of fluency spans. Use `-` as the record path to read tool arguments from standard input.

### Score a new pair

[The example runner](judge.py) uses a vision model that accepts images and named function calls through the [Chat Completions interface](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create/). Install the optional client in your environment, set `OPENAI_API_KEY` and set `MODEL` to a compatible model identifier. This command sends the image and description to the configured model provider. Use only inputs you may share with it.

~~~sh
python3 -m pip install openai
printf '%s\n' 'From the station, turn right at the library and walk to the museum.' > candidate.txt
python3 judge.py --model "$MODEL" examples/walk.png candidate.txt --audit run.json
python3 check_audit.py run.json --text candidate.txt --details
~~~

The runner sends one pair with one system prompt. It requires a single call to [`score_map_description`](score-map-description.tool.json), passes its arguments and the original candidate to Python, and prints the tool result directly. It does not ask the model to repeat the score. The optional `--audit` file contains quoted text and map evidence, so keep it with the original inputs and protect it accordingly. Use a fresh filename for each run.

For a different host, register the function schema and bind it to `check_audit.score_map_description(candidate, **arguments)`. Keep the original text under host control. Never execute model-generated code. Save the arguments if you want to inspect or replay a judgment. In a conversational host the assistant should relay only the returned digit. A missing, truncated or invalid call, an unreadable central feature or a record flagged for review must stop scoring. Correct the input or integration and rerun. Never turn these failures into low scores.

### Hold coverage priorities fixed

For several descriptions of one map, review the task and checklist once, independently of the candidates. Pass the same file with `--checklist reviewed.json` on each run. The file may contain just `purpose` and `map`, or be a reviewed evidence record for the same image. Only the purpose and the essential and secondary map facts go to the judge. Context, earlier descriptions, judgments and scores stay out. The runner rejects changes to the fixed checklist, while allowing new context to check extra assertions.

For example, the [Alder Bank checklist](examples/audit-A03.json) asks which remains are exposed, inferred or unexcavated. The exact position of the opening in the south wall is context for that task. It could be essential for a different question about access to Room B. Select the task before comparing descriptions.

## What the judge compares

The judge reads the title, legend, extent, orientation, scale and visual emphasis to fix the reader’s task and a checklist of important relationships. It constructs a separate **Abstracted Map Representation (AMR)** for the map and for the description. Each graph contains triples with qualifiers, grounded in an image region or a verbatim phrase.

This parallels [Abstract Meaning Representation in NLP](https://aclanthology.org/W13-2322/) and [scene graphs in computer vision](https://openaccess.thecvf.com/content_cvpr_2015/papers/Johnson_Image_Retrieval_Using_2015_CVPR_paper.pdf). Map AMRs also record what symbols, scales and cartographic conventions allow a reader to infer. The [paper](icc-abstract/icc-abstract.pdf) traces the proposal to discussions at [Dagstuhl Seminar 26512](https://www.dagstuhl.de/en/seminars/seminar-calendar/seminar-details/26512).

| Relation family | Example of the distinction to preserve |
|---|---|
| Topology and part–whole | A trench contains a wall. A wall may form part of a building. |
| Network and sequence | Two lines can cross without a connection. A marked interchange permits transfer. |
| Direction and position | “Right at the library” depends on the approach. Page up and geographic north can differ. |
| Metric | A distance along a route differs from straight-line distance. Schematic spacing alone justifies neither. |
| Thematic and quantitative | A rate differs from a count. Circle area can encode visits. |
| Time and cross-panel links | Identify the same place in both panels, then read each panel’s key before inferring change. |

**Text to map.** Check every distinct assertion, including details missing from the first graph. On the [district map](examples/districts.png), the triple `(Pine, unemployment rate, 12% to under 16%)` has the year 2024 and the legend as evidence. “At least 12%” is supported. “Exactly 14%” adds unsupported precision. “18%” contradicts the interval. An illegible relevant label is indeterminate. An unsupported addition counts even if plausible in the real world.

**Map to text.** Mark which checklist relationships the description addresses. Accept translations, inverse relations and summaries entailed by the image. “East is lower than west” can convey the same pattern as “west is higher than east”. A false assertion still addresses the relation it gets wrong. Count that error once. Ignore omitted context such as incidental labels.

## Scoring short and long descriptions

Each loss is a fraction of the maximum possible loss **for that dimension**. Store the integer pair `[lost, possible]` and round only at the end.

| Loss | Numerator | Denominator |
|---|---|---|
| Factual error E | Weight of contradicted or unsupported claims | Weight of all distinct assessable claims, including correct ones |
| Omission C | Weight of checklist items left unaddressed | Total checklist weight for this map and task |
| Fluency F | Sum of wording penalties | Twice the number of sentences or standalone list items |

* Assign claim weights by the role of each claim before judging its truth. Decisive claims weigh 3, material local details 2 and incidental details 1. Count paraphrases and dependent consequences once. Exclude indeterminate claims from both sides of E.
* Fix coverage priorities independently of the description. Essential relationships weigh 2, secondary ones 1 and context 0. Take the union of addressed items across the whole text. For a controlled comparison, verify that runs on the same map use the same checklist. Separate model calls can disagree about salience.
* Give each fluency unit 0 for natural wording, 1 for conspicuous awkwardness or needless repetition, or 2 for obscured meaning. Evaluate in the original language. A clear arrow sequence can be a single fluent unit.

~~~text
score = floor(1 + 4 × (1 − E) × (1 − C) × (1 − F/2))
~~~

A decisive factual error caps the result at **2**. Empty, unrelated or unintelligible descriptions and those with no meaningful agreement receive **1** directly. A **5** requires zero loss. Fluency can remove at most half the remaining credit. These weights, the cap and the rounding rule are proposed choices for calibration.

For a short example, [D02](examples/audit-D02.json) loses 2 of 7 factual weight units for the unsupported 14% figure and scores **3**. In [D11](examples/audit-D11.json), six errors among 34 claims give E = 9/56, C = 0/5 and F = 0/42. The result is **4**. [D12](examples/audit-D12.json) corrects those six errors and scores **5**. Five errors are never a cutoff. Identical weighted loss rates give identical scores under the same cap.

The scorer has no fixed claim limit. The model must accommodate the image, text and complete tool call. For longer inputs that require segmentation, preserve a common map checklist, reconcile claims and references across segments, combine the fluency units in order, and score the merged record once. The sample runner handles one complete input and rejects truncated calls. It does not automatically segment inputs.

## Examples and validation

[The 60 cases](examples/cases.jsonl) cover ten original, fictional maps. Each row has an ID, an image path relative to the file, the candidate description, the three loss pairs, flags, the expected rating and a note. Direct ratings use null loss pairs. For a blind run send **only the image and description**. The targets illustrate the rubric and are not independent human judgments.

Each map has a **standalone description** in [examples/descriptions](examples/descriptions). The text files reproduce the corresponding JSONL descriptions without scores or notes. The longer accounts specify the layout, labels, symbol encodings, positions, units and scale where visible. Use them to redraw the main features and relationships, then compare the result with the original. Coordinates and dimensions estimated from the image are approximate.

The [Linden Metro diagram](examples/subway.png) isolates network topology on a plain background. [S02](examples/descriptions/S02.txt) gives the full station order along each line and distinguishes an interchange from an unconnected crossing. Station spacing and orientation have no geographic interpretation. For a different task, [A02](examples/descriptions/A02.txt) gives trench boundaries, wall openings and finds in a local metre grid. [P02](examples/descriptions/P02.txt) records both sets of class limits and the district assignments for each year.

Compare the concise directions in W11 with the full description in W16. Both earn 5 under the same four-item route checklist. The added claims in W16 still require support. To replay the detailed case and check every quotation, run

~~~sh
python3 check_audit.py examples/audit-W16.json --text examples/descriptions/W16.txt --details
~~~

| Map and case IDs | What to check | Standalone text | Recorded tool calls |
|---|---|---|---|
| [Alder County choropleth](examples/districts.png) · D01–D12 | Rates versus counts, missing data, class limits and the long pair | [D12](examples/descriptions/D12.txt) | [D02](examples/audit-D02.json), [D11](examples/audit-D11.json), [D12](examples/audit-D12.json) |
| [Walking map](examples/walk.png) · W01–W16 | Travel direction, landmark, optional road names, repetition and fluency. W11–W15 reproduce Table 1. | [W16](examples/descriptions/W16.txt) | [W02](examples/audit-W02.json), [W11](examples/audit-W11.json), [W12](examples/audit-W12.json), [W13](examples/audit-W13.json), [W14](examples/audit-W14.json), [W15](examples/audit-W15.json), [W16](examples/audit-W16.json) |
| [Mere Island land cover](examples/landcover.png) · L01–L04 | Forest in the west and cropland in the east are categories without rank. | [L02](examples/descriptions/L02.txt) | [L02](examples/audit-L02.json), [L03](examples/audit-L03.json) |
| [Library visits](examples/symbols.png) · V01–V04 | West End’s circle has twice Central’s diameter and four times its count. | [V02](examples/descriptions/V02.txt) | [V02](examples/audit-V02.json), [V03](examples/audit-V03.json) |
| [Ferry flows](examples/flows.png) · F01–F04 | Width gives passenger volume. The largest flow runs from Northbay to Haven. | [F02](examples/descriptions/F02.txt) | [F02](examples/audit-F02.json), [F03](examples/audit-F03.json) |
| [Fell Range topography](examples/terrain.png) · T01–T04 | Summit heights, the 50 m contour interval and steep descent to Fox Pass | [T02](examples/descriptions/T02.txt) | [T02](examples/audit-T02.json), [T03](examples/audit-T03.json) |
| [Linden Metro schematic](examples/subway.png) · S01–S04 | Line A and Line B share only Union. The crossing between Gardens and Quay has no transfer. | [S02](examples/descriptions/S02.txt) | [S02](examples/audit-S02.json), [S03](examples/audit-S03.json) |
| [Glenford panels](examples/panels.png) · P01–P04 | Oak’s shade is unchanged, but the percentage interval rises between 2010 and 2020. | [P02](examples/descriptions/P02.txt) | [P02](examples/audit-P02.json), [P03](examples/audit-P03.json) |
| [Bellwick Harbour, 1796](examples/historical.png) · H01–H04 | The historical-style reconstruction uses fathoms for depths and yards for horizontal distances. | [H02](examples/descriptions/H02.txt) | [H02](examples/audit-H02.json), [H03](examples/audit-H03.json) |
| [Alder Bank excavation](examples/archaeology.png) · A01–A04 | Distinguish excavated stonework from an inferred corner and unexcavated ground. | [A02](examples/descriptions/A02.txt) | [A02](examples/audit-A02.json), [A03](examples/audit-A03.json) |

The saved records expose evidence used in scoring without relying on private reasoning traces. Python checks links, spans, weights, arithmetic and exact duplicate claims. A reviewer still needs to check symbol interpretation, semantic duplication, completeness of extraction and the choice of task. Inspect evidence even when two scores agree.

For empirical validation, collect real maps and descriptions spanning different lengths and error rates. Obtain independent human ratings, adjudicate disagreements and hold out entire maps. Compare with direct ratings and unweighted graph overlap under fixed model and image settings. Report exact agreement, [linearly weighted Cohen’s kappa](https://pmc.ncbi.nlm.nih.gov/articles/PMC11660713/), stability, review rates and performance by family and length. Test whether access to the evidence helps reviewers locate deliberately inserted errors.

## Basis for the criteria

| Judgment | Cartographic or evaluation basis |
|---|---|
| Identify extent, subject, symbols and scale. Separate visible patterns from outside explanations. | The UCGIS GIS&T Body of Knowledge explains these tasks in [Map Reading](https://gistbok-ltb.ucgis.org/current/concept/CV-06-021) and [Map Analysis](https://gistbok-ltb.ucgis.org/current/concept/CV-06-023). |
| Decode thematic maps according to what the symbols actually represent. | Ferjan Ormeling’s [Thematic Maps, International Cartographic Association, ch. 6](https://icaci.org/files/documents/wom/06_IMY_WoM_en.pdf) illustrates how unemployment percentages and counts can lead to different conclusions. UCGIS describes the strengths and limits of each encoding in [Common Thematic Map Types](https://gistbok-ltb.ucgis.org/current/concept/CV-04-011). |
| Judge route decisions, interchanges and terrain with different evidence. | Agrawala and Stolte discuss [route decision points](https://graphics.stanford.edu/papers/maps/maps.pdf). Kenneth Field illustrates [transit interchange symbols](https://www.esri.com/arcgis-blog/products/arcgis-pro/mapping/mind-the-map-a-new-design-for-the-london-underground-map). The USGS explains [contours and slope](https://pubs.usgs.gov/publication/fs03501). |
| Select content for the reader’s task. | [Penn State’s spatial design guidance](https://www.ems.psu.edu/accessibility/map-meaning-accessibility-spatial-design) distinguishes directions, locations and spatial takeaways. [NCAM’s map guidelines](https://www.wgbh.org/ncam-resources/2026-08-21/specific-guidelines-maps) show that the same map can warrant different levels of detail. |
| Separate semantic accuracy, coverage and fluency. | [SPICE](https://panderson.me/spice/) compares two caption graphs. [FaithScore](https://aclanthology.org/2024.findings-emnlp.290/) checks atomic claims against images. [THumB](https://aclanthology.org/2022.naacl-main.254/) separates correctness and coverage from text quality. This rubric adapts those ideas to maps, with purpose-specific coverage and normalized losses. |
| Check performance on real data. | [MAPWise](https://aclanthology.org/2025.naacl-long.473/) documents limitations of vision-language models on choropleth questions. The cited works do not establish the reliability of this particular 1–5 rubric. |
