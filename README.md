# Judging a map description

Use [map-judge.txt](map-judge.txt) as the **system prompt** for a vision-capable model. In a fresh user message, attach the map image and supply the candidate as a separate text part. Send one pair per call. For example, attach [walk.png](examples/walk.png) and provide the following text.

> From the station, follow Hill Street to the library. Turn left onto Lake Road and continue to the museum.

The expected response is `2`. Every place and road is present, but the one decision that determines whether the reader reaches the museum is reversed. Changing **left** to **right** gives `5`.

The rubric assumes a concise, self-contained description for a general reader. It is designed to evaluate agreement with the image. An accurate description of a flawed or historical map can score 5. If your actual task involves an exhaustive transcription or turn-by-turn directions, specify that purpose in the system prompt and recalibrate coverage.

## How to interpret a score

| Score | Interpretation | Example on the walking map |
|---|---|---|
| 5 | Faithful, useful and clear | The directions above with the correct right turn |
| 4 | Minor problem | Correct directions with conspicuous grammatical errors |
| 3 | Partial agreement | Correct endpoints alone, or otherwise accurate directions with an invented walking time |
| 2 | Poor agreement | One decisive wrong turn, or only a description of a background landmark |
| 1 | No meaningful agreement or severe combined problems | A description of an unrelated sailing route |

The judge starts at 5, subtracts the sum of distinct factual errors **E**, one coverage penalty **C** and one fluency penalty **F**, and floors the result at 1. Empty, unrelated or unintelligible descriptions go directly to 1. The checks are asymmetric. Every added claim needs evidence, while only important omissions matter. The score is ordinal. Its numerical weights are proposed design choices for calibration.

## Method based on comping triples in both directions

First identify the relationships that distinguish the input map from others. Then check each claim in the description against the actual image, including any claim missing from the first extraction. Finally, check what the reader would lose by relying on the description alone. Exact graph overlap would let incidental labels dominate and would miss equivalent formulations.

The [district map](examples/districts.png) illustrates three possible readings of a single map fact. The qualifiers are district, unemployment rate, percent and 2024. The visible evidence is Pine’s dark fill and the matching legend interval.

| Map triple | Text claim about Pine | Classification |
|---|---|---|
| `(Pine, unemployment rate, 12% to under 16%)` | At least 12% | Supported by the full interval |
| Same | Exactly 14% | Unsupported precision, even though 14% is possible |
| Same | 18% | Contradicted by the interval |

“Eastern districts had lower rates than western ones” is also supported, by combining several shapes and the legend. A claim about numbers of unemployed residents requires information beyond those rates. A missing-data symbol describes data availability. It supplies no numerical rate.

For a route, keep a maneuver connected to its approach, junction and outgoing street. A triple such as `(turn at Library, direction, right)` needs the qualifiers `from Hill Street` and `onto Lake Road`. An unqualified right turn could belong to a different journey.

## Auditing scores

The scoring call returns only a digit. For a sample of cases, run [audit-prompt.txt](audit-prompt.txt) **in a separate call** with the same two inputs, withholding both the judge score and the expected score. Save the resulting evidence record. It identifies claims, visual anchors, text spans, missing content, grouped errors and fluency issues. An independent audit can disagree with the judge. It cannot establish what the original model internally considered.

[Example audit D02](examples/audit-D02.json) links the assertion of exactly 14% to the interval in the legend. Its one material error yields 3. From this directory, the optional Python 3 checker reconstructs that rating.

```sh
python3 check_audit.py examples/audit-D02.json
```

Pass `--text candidate.txt` to check that quoted spans occur in a candidate file. The checker verifies links, penalty consistency and arithmetic. It cannot verify the visual evidence. It stops for records marked for review. Investigate discrepancies at the claim level, including cases where independent errors happen to produce the same score. For multiple captions of one map, you can have a reviewer establish the essential map facts once, before seeing any captions, and use that fixed list to check coverage across audits.

## Strategy for running and validating the judge

1. Preserve the full image and readable legend, labels and insets. If the central evidence cannot be read, obtain a better image or send the pair for review before scoring. A forced low score would confound image quality with caption quality.

2. Keep the model version, decoding settings, prompt and image processing fixed during comparisons. Accept a response only if it matches `[1-5]` in full after trimming whitespace. Retry or flag invalid output. Never convert a parsing failure into a 1.

3. [cases.jsonl](examples/cases.jsonl) contains 20 synthetic checks. For each row, load its image relative to that file and pass only the image and the description to the judge. Keep the other fields for evaluation. The targets illustrate the rubric. A blind model check on both sets reproduced these targets after two wording clarifications. These examples were used in development.

4. For validation, sample real maps from each target family and include brief, detailed, awkward, and plausible but wrong descriptions. Have two human readers independently apply the rubric, resolve disagreements and keep a separate test set split by **map**. Compare the judge with adjudicated scores using exact agreement and [linearly weighted Cohen’s kappa](https://pmc.ncbi.nlm.nih.gov/articles/PMC11660713/). Also report agreement between the human readers, per-family results and the frequency of high scores on central errors. Repeat on a subset to check stability.

## Basis for the criteria

| Judgment | Cartographic or evaluation basis |
|---|---|
| Identify extent, subject, symbols and scale. Separate visible patterns from outside explanations. | The UCGIS GIS&T Body of Knowledge explains these tasks in [Map Reading](https://gistbok-ltb.ucgis.org/current/concept/CV-06-021) and [Map Analysis](https://gistbok-ltb.ucgis.org/current/concept/CV-06-023). |
| Decode thematic maps according to what the symbols actually represent. | Ferjan Ormeling’s [Thematic Maps, International Cartographic Association, ch. 6](https://icaci.org/files/documents/wom/06_IMY_WoM_en.pdf) illustrates how unemployment percentages and counts can lead to different conclusions. UCGIS describes the strengths and limits of each encoding in [Common Thematic Map Types](https://gistbok-ltb.ucgis.org/current/concept/CV-04-011). |
| Judge route decisions, interchanges and terrain with different evidence. | Agrawala and Stolte discuss [route decision points](https://graphics.stanford.edu/papers/maps/maps.pdf). Kenneth Field illustrates [transit interchange symbols](https://www.esri.com/arcgis-blog/products/arcgis-pro/mapping/mind-the-map-a-new-design-for-the-london-underground-map). The USGS explains [contours and slope](https://pubs.usgs.gov/publication/fs03501). |
| Select content for the reader’s task. | [Penn State’s spatial design guidance](https://www.ems.psu.edu/accessibility/map-meaning-accessibility-spatial-design) distinguishes directions, locations and spatial takeaways. [NCAM’s map guidelines](https://www.wgbh.org/ncam-resources/2026-08-21/specific-guidelines-maps) show that the same map can warrant different levels of detail. |
| Separate semantic accuracy, coverage and fluency. | [SPICE](https://panderson.me/spice/) compares two caption graphs. [FaithScore](https://aclanthology.org/2024.findings-emnlp.290/) checks atomic claims against images. [THumB](https://aclanthology.org/2022.naacl-main.254/) separates correctness and coverage from text quality. This rubric adapts those ideas to maps, with purpose-specific coverage and severity deductions. |
| Check performance on real data. | [MAPWise](https://aclanthology.org/2025.naacl-long.473/) documents limitations of vision-language models on choropleth questions. The cited works do not establish the reliability of this particular 1–5 rubric. |
