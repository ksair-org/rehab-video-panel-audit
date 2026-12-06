# Added after the rating panel closed

These files exist only after the panel closed. Files that belong to the authors' working tree are placed under
`project/` at their own paths, so that their fingerprint lists check in place. Files made only for this
repository are placed here.

| What | Where | Made by and checked how |
|---|---|---|
| F2, second part (the record of what happened, stamped after the panel closed and before the first opening step): its fingerprint list and `.ots` proof | `F2_둘째부분_지문목록.sha256` and `F2_둘째부분_지문목록.sha256.ots` (Bitcoin block 977167), in `project/리비전/3단계_준비/F1_준비_2026-11-15/M_메인_증거/` | Stamped before U1 and listed in `LISTS.tsv`. The text of the record and the files of the list are not posted. `NOT_POSTED.tsv` gives their fingerprints. |
| F1b (analysis code and settings fixed before the first opening step), with its list and `.ots` proof | `project/리비전/4단계_원고/_메인_증거/F1b_지문목록.sha256` and `F1b_지문목록.sha256.ots` (Bitcoin block 977177). The paths in the list are relative to `project/리비전/4단계_원고/`. | `verify.py` prints `code_sha256`, which equals the value in F1b and in every output. |
| Item-level panel ratings | `ratings_P01.csv` to `ratings_P09.csv`, `panel_summary_by_video.csv` and `raters.csv`, in `post-close/ratings/` | All nine raters who received a link chose, in section 9 of the agreement, to have their item-level ratings posted under their rater code. `panel_summary_by_video.csv` counts the values per video, phase and item over the analysis panel (`n_main_panel`) and over all raters who completed (`n_all_complete`). `raters.csv` gives, per code, whether the rater completed and is in the analysis panel. Videos are named by the SHA-256 of the original file, and each of the two pairs of files with identical content counts as one video. The files hold no names, rating times, time spent, presentation order or blind video numbers. |
| Per-video feature values and pipeline scores | not posted | The machine-experiment tables carry the study's blind video numbers. |
| Analysis outputs of each opening step U1–U6 | `U1/결과.json` to `U6/결과.json`, `U6/X_다중우주_H3.csv`, `U6/X_다중우주_WLU.csv`, `보고/` (tables, sentence numbers, `A56/A56_표.json`) and the calibration record `K/보정_1바퀴_판정.json` read by U1, in `post-close/outputs/` | Each output carries `code_sha256` and the SHA-256 of its inputs. Files are copied unchanged. `U4/S2_세션군집표.csv` (SHA-256 `a4f6cb88435bab3fa71df07503ccfc60236d991f18fe72f5a771eff9ef0094f0`) is not posted, because it carries the blind video numbers. |
| Outputs of the sealed run on the external set, with their manifest and `.ots` proof | not in this archive | The sealed folder is identified by its registered fingerprint, which the H3 adapter checked before U5. The results opened at U5 are in `post-close/outputs/U5/결과.json`. |
| Written questions from the raters and the answers, without names | no file | F2 (second part) records no written question from a rater. |
| Consent records under rater codes only | not in this archive | The section 9 choice of each code is the column `item_level_posted` of `post-close/ratings/raters.csv`. The consent records themselves are not posted (see "What is not posted" in the top README). |

## How the outputs were made (layer 1)

The opening steps were run once, on 23 November 2026 (21:15–21:21 KST), with the analysis code in
`project/리비전/4단계_원고/A_F1b_분석코드/code/` and the stamped opening settings, in the registered order of the
opening steps (U1 to U6), without overrides. Their inputs carry
the blind video numbers, so they are not posted. F2 and F1b fix their fingerprints. The files in
`post-close/outputs/` are the outputs of that run. The tables and figures of the article were typeset from these
outputs by the manuscript tools, which are not part of this archive. A rebuild from the posted files alone is not
possible with the posted code, because that code reads the blind numbers.
