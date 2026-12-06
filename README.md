# Registration records, analysis code, rating tool and outputs for an independent physiotherapist-panel audit of public rehabilitation-exercise video labels and pose-pipeline detectability

This repository is held by the **Korean Society for Artificial Intelligence in Rehabilitation (KSAIR)**.
It holds the materials of a study in which a panel of physiotherapists rated public rehabilitation-exercise
videos and the ratings were compared with the dataset labels and with what pose pipelines detect.
No person was newly recorded. The videos stay with their original sources and are not redistributed here.

Authors: Taeseok Choi and Yohan Uhm, Department of Physical Therapy, Kunjang University, Gunsan 54045, Republic of Korea.

## When this was posted

This repository is made public after the rating panel closed. Registration F1a, paragraph 7.4, fixes public
posting "after adjudication closes", which a later registered note reads as "after the panel closes". The
latest closing time was 2026-11-23 09:00 KST. Release v1.0.0, which carries the DOI, is made after the final
check of this package. OpenTimestamps proofs, not the date of a release, fix the times of the registration
records.

## What is here

Everything under `project/` keeps the folder layout of the authors' working tree, so that each time-stamped
fingerprint list checks in place. Only the material named in the Data and Code Availability statement of the
article is posted. Folder and file names are Korean (UTF-8, NFC), and so are most of the records. F1a has an
English text (`…/F1_준비_2026-11-15/A_F1a_본문/F1a_본문_en.md`).

The main registration document F1a is posted in full. The other registration records (notes 1 to 5 added to
F1a, F2, F1b, and the earlier records F0a and F0b) are posted as their SHA-256 fingerprint lists and
OpenTimestamps proofs. Their texts are working records in Korean and are not posted. The fingerprint of each
text is an entry of a posted list, so a copy can be checked against the stamped value.

| Path under `project/` | What | Registered in |
|---|---|---|
| `리비전/3단계_준비/F1_준비_2026-11-15/A_F1a_본문/` | Registration F1a (Korean and English text), its appendices, fingerprint list `부록F_지문목록.sha256` and its `.ots` proof | F1a |
| `…/F1_준비_2026-11-15/M_메인_증거/` | Fingerprint lists and `.ots` proofs of notes 1 to 5 and of the second part of F2, the list that fixed the split rule, and the SHA-256 values of the input videos (`wlu_원본_sha256.txt`, `wlu_h264_sha256.txt`) | F1a, notes 1–5, F2 |
| `리비전/4단계_원고/_메인_증거/` | Fingerprint list and `.ots` proof of F1b, the lists of the machine-experiment outputs with their proofs, and the resolution and frame-rate table of the main set with its proof | F1b, own proofs |
| `…/F1_준비_2026-11-15/E_F0_대장/`, `F_F0_집계/` | Fingerprint lists and proofs of F0a, F0b and correction 1, with the scripts and the rule file that aggregated the dataset labels | F0a, F0b, F1a |
| `…/F1_준비_2026-11-15/B_평가자_글/` | Texts given to the raters: agreement, use guide and rating-criteria text. They are masked copies in which the authoring notes placed around each text are withheld | F1a, note 3 |
| `…/F1_준비_2026-11-15/G_외부봉인_하니스/` | Scripts for the sealed run on the external set, with their code list `G_F1a_codelist.sha256` | F1a |
| `…/F1_준비_2026-11-15/K_보정_도구/보정_판정.py` | Script that evaluated the calibration round | note 2 |
| `리비전/3단계_준비/평가도구_2026-11-14/` | Rating tool: build script, page source (`src/`), server scripts, guide texts and the rubric file | F1a, notes 2–3 |
| `리비전/3단계_준비/얼굴가림_2026-11-11/` | Face-masking tool scripts and their fingerprint list `도구지문_2026-11-11.sha256` | F1a |
| `리비전/4단계_원고/E_문헌_QUADAS/Xplore_검색기록.md`, `서지_검증기록.md`, `문헌_비교표.md` | Literature search record: sources, dates, query strings and counts, and the comparison table (`문헌_비교표.md`) with the path and date of the check of each row (Table S1 of the supplementary material) | `문헌_비교표.md` in F1b, the rest not registered |
| `리비전/4단계_원고/A_F1b_분석코드/` | Analysis code for the opening steps U1–U6 (`code/analysis/`), the simulation code that tested it (`code/sim/`), its settings and the output specification (`출력_규격.md`) | F1b |
| `리비전/4단계_원고/B_기계실험/` | Machine-experiment code (pose pipelines on the main set), its code lists and the two S2 baseline files in `out/` | own lists and proofs (2026-11-17) |
| `리비전/4단계_원고/C_원고/manuscript/supp/tab_corrections.tex` | Table of the first-round corrections 1–5 | not registered |
| `02_하니스/시스템/index.html` | First-round (2026-09) browser system page | F1a (through `G_F1a_codelist.sha256`) |
| `02_하니스/판정v2/최신모델/` | First-round (2026-09) model configurations (package lock, Python version and file fingerprints per model) and checkpoint fingerprints (`weights_sha256.txt`) | not registered |

Raters saw the rubric in `리비전/3단계_준비/평가도구_2026-11-14/rubric/rubric_v2_초안.json` (its SHA-256
begins a74467b3c0ad068b and is in the F1a list). Its file name, its version string and the status of each item still
say "draft" (초안, 확정 전). Note 5 kept this draft unchanged as the final rubric, because without calibration feedback
or a panel vote nothing could change it. An English translation of the rubric and the rating guide is Table S6 of the
supplementary material of the article, and the Korean texts govern.

Words that recur in the Korean names: 리비전 revision · 단계 stage · 준비 preparation · 원고 manuscript ·
본문 main text · 부록 appendix · 쪽지 note · 지문목록 fingerprint list · 메인_증거 main evidence ·
평가자 rater · 글 text · 루브릭 rubric · 평가도구 rating tool · 얼굴가림 face masking ·
문헌 literature · 분석코드 analysis code · 기계실험 machine experiment ·
외부봉인_하니스 sealed external-run scripts · 하니스 test scripts.

### Files at the root

| File | What |
|---|---|
| `verify.py` | Checks the manifest, every fingerprint list and every OpenTimestamps proof (standard-library Python 3.8 or later) |
| `MANIFEST.sha256` | SHA-256 of every file in this repository |
| `LISTS.tsv` | The fingerprint lists and how their entries resolve |
| `NOT_POSTED.tsv` | Every list entry that has no file with the stamped SHA-256 here, with the reason |
| `MASKED.tsv` | Files posted as masked copies, with the stamped (original) and posted SHA-256 |
| `CITATION.cff` | Citation metadata |
| `LICENSE` | Terms of use (see below) |
| `post-close/README.md` | What is added after the panel closed, and where |

## How to check

1. Run `python3 verify.py` from the repository root. It ends with `RESULT: OK` when the manifest holds,
   every list entry is accounted for (OK, OK-ELSEWHERE, MASKED or NOT-POSTED) and every proof's digest equals
   the SHA-256 of its list. `verify.py` also prints the analysis-code fingerprint (`code_sha256`) that the analysis
   writes into each of its outputs.
2. A list can also be checked in place with standard tools, for example
   `cd "project/리비전/3단계_준비/F1_준비_2026-11-15" && shasum -a 256 -c A_F1a_본문/부록F_지문목록.sha256`.
   Entries that are not posted then show as missing, and `NOT_POSTED.tsv` gives the reason. Masked copies
   (`MASKED.tsv`) differ by design.
3. `ots info <list>.sha256.ots` shows the time-stamp attestation, and `ots verify <list>.sha256.ots` checks it
   against the Bitcoin chain with the OpenTimestamps client. Both files can also be given to the verifier at
   https://opentimestamps.org.

## How to reproduce

Reproduction has two layers.

- **Layer 1, from the posted records.** The panel ratings and the outputs of each opening step are in
  `post-close/`. Those outputs come from a single run of the opening steps with the analysis code in
  `project/리비전/4단계_원고/A_F1b_분석코드/code/` (Python 3.11 and the versions in its `requirements.lock`).
  Because the inputs of that run carry the blind video numbers, they are not posted, and the posted code cannot
  rerun the steps from the posted files alone. Each output carries `code_sha256` and the SHA-256 of its inputs,
  and F2 and F1b fix the fingerprints of those inputs. `post-close/README.md` describes the run and each output.
- **Layer 2, from the original videos.** The main set (WLU Rehabilitation Posture, Kaggle, MIT License) and
  the external set (MobiPhysio, Harvard Dataverse, CC0) are obtained from their sources. The input files are
  identified by SHA-256 in `project/리비전/3단계_준비/F1_준비_2026-11-15/M_메인_증거/wlu_원본_sha256.txt` and
  `wlu_h264_sha256.txt`. The pose pipelines are in `project/리비전/4단계_원고/B_기계실험/code/` (main set) and in the
  sealed-run scripts (external set). Features agree within tolerance, not bit for bit.

Comments in `project/02_하니스/시스템/index.html` (lines 182–184 and 391–392) record a premise of September
2026, namely that faces in the public videos were blurred, so ear-coordinate features were dropped. They are
kept unchanged as a record. The current facts are the detection counts reported in the article.

## What is not posted, and why

- Videos, video frames, masked copies of the videos and frame-level body coordinates. The videos
  are available from their original sources.
- The random numbers that stood for the videos during rating, and their mapping to the video files. Posted
  records name a video by the SHA-256 of its original file and never by its file name. Files that carry the
  random numbers are listed in `NOT_POSTED.tsv` as `video-key`.
- Rater identities, signed agreements, consent records and link tokens. Rater behaviour (rating times, time
  spent) is reported only in aggregate.
- The texts of the registration records other than F1a (notes 1 to 5, F2, F1b, F0a and F0b). Their fingerprint
  lists and time-stamp proofs are posted, and what these records fixed is reported in the article and its
  supplementary material.
- First-round (2026-10) result folders. They are identified by their fingerprints.
- The authors' working records that were stamped together with the registered material: progress notes, logs,
  drafts, run notes, design memos, internal checks, earlier and duplicate versions, built copies of the rating
  tool, and test and rehearsal outputs. They are not needed to check the registrations or to read the posted
  results. Their fingerprints stay in the lists, and `NOT_POSTED.tsv` names each entry.
- Per-video feature values and pipeline scores. The machine-experiment tables carry the blind video numbers.
- Third-party material: Python and browser packages, binaries, model weights, dataset file listings, statute
  texts, full texts and API responses of articles, and the texts of a published questionnaire. Their
  fingerprints stay in the lists.

## Masked copies

Some files are posted as masked copies, in which local machine paths, a private network address, an e-mail
address, a person's name, the name of an organisation, an internal host name, an administrative note, an
internal work-session label, the name of a software tool or of its instruction file, a working note or the
authoring notes placed around a text given to raters were
replaced by a bracketed marker (`MASKED.tsv` gives the counts by kind). Their posted bytes differ from the
stamped bytes only in those places, and `MASKED.tsv` gives both SHA-256 values.

## Removal requests

If you appear in one of the source videos and want the material about that video removed, contact the
society through https://ksair.org. The material is then removed from this repository as well (F1a appendix,
rule A-5.11).

## Licence

Copyright (c) 2026 Taeseok Choi and Yohan Uhm. All rights reserved. The materials are public so that the
article can be checked. `LICENSE` permits downloading, reading and running them for that purpose. Any other
use, including redistribution, inclusion in other work and commercial use, needs the written permission of
the authors.

| Part | Terms |
|---|---|
| Everything in this repository | Verification licence (`LICENSE`) |
| Source videos (not in this repository) | Their own licences: WLU Rehabilitation Posture, MIT; MobiPhysio, CC0 1.0 |

## Citation

Please cite the archived release. The DOI of each release is shown on its Zenodo page, and the DOI for all
versions is added to this README after the first release. `CITATION.cff` gives the citation; the article that
reports the study is added to it once published.
