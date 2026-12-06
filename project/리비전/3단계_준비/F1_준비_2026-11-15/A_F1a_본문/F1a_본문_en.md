# F1a — Protocol freeze, part a: label audit, judgeability, and a sealed external set in public rehabilitation-exercise videos

*Frozen by OpenTimestamps (¶0.1). Korean original: `F1a_본문_ko.md` (same paragraph numbers).*

## 0. Status

**¶0.1** This is the short registration document F1a. It becomes F1a when the SHA-256 of this file, the Korean original, Appendices A–D and the fingerprint list (Appendix F) are stamped with OpenTimestamps and the stamp is confirmed in a block. It is derived from the study redesign v0.4 (SHA-256 prefix `cfb0db27acb0c8be`) as amended by the compression table (14 November 2026; rows 26–42 added 15 November 2026). Every `[[…]]` placeholder is filled before stamping. Details omitted here are in Appendix A-5.

**¶0.2** F1a was fixed before any rater received any video, rubric, or tool (MS11). Schedule-confirmation contacts made before the stamp carry no hypothesis, video, rubric, or tool link (A-5.14). Appendices: A decision rules, formulas and details; B threshold values; C scenario sentences; D wording rules; E ethics extract `윤리증거_1_M문장판.md`; F fingerprint list `부록F_지문목록.sha256`.

## 1. Purpose and scope

**¶1.1** Four questions about one public rehabilitation-exercise video dataset (WLU Rehabilitation Posture): (RQ1) how well its published labels agree with an independent, calibrated physiotherapist panel; (RQ2) which error items, and whether judgeability itself, this panel judges consistently on face-masked copies; (RQ3) for items that pass a reliability gate, what a deployed pipeline (MediaPipe) and a reference pipeline (RTMPose-x with YOLOX-m) detect, which deployment factors change the verdict, and how the deployed browser verdict behaves from video to verdict; (RQ4) how the same detectability contrast behaves on a sealed set from a different, documented dataset (MobiPhysio), as secondary description only (X3, fixed at F0).

**¶1.2** No clinical claim is made: results concern technical detection and deployment conditions, not measurement accuracy or absolute joint angles; detection results follow MS9. The study does not claim that the published labels are wrong, that one estimator is better in general, or that a difference comes from a factor the experiments did not isolate. Scope: MS13. No new people are measured; raters are expert annotators under a written agreement (MS17).

## 2. Data

**¶2.1** WLU (MIT licence): 212 videos — arm raising 106 (published "correct" 51, "incorrect" 55) and seated knee extension 106 (44, 62) — 210 unique units (two byte-identical pairs). Sit-to-stand (127 videos) was excluded at design (MS12). Version, download date and per-file SHA-256: Appendix F.

**¶2.2** Split by the F1a seed: calibration 12 units per round (3 per exercise × label stratum), 24 reserved and removed from main rating; main rating 188 videos (186 units); re-rating 40 units (10 per stratum) from the first half of each rater's main order. If round 1 passes, the 12 round-2 units stay unused. Orders are seeded permutations within stratified blocks.

**¶2.3** Session clusters: coarse (resolution × rounded fps, 25) and fine (local script on background hash, body-box position and size, resolution, fps, file order; no face or body embedding). Each conclusion is checked in both.

**¶2.4** MobiPhysio sealed set (Iqbal et al. 2026; CC0; Dataverse 3.0 with per-file MD5): E01 abduction, front camera, scored videos; all videos of performers whose videos were received or whose item values were displayed are excluded — 116 videos, 22 performers by the public label-file count (sensitivity: only the 6 seen videos excluded, 122 and 24); actual: the same (F0b-1.1). Endpoint: the first eligible EAAQ item (F0a: item 6 only) that passes G-M (F0: none passed, lower bound 0.146; X3; A-5.16). Primary dichotomy "two or more of three raters below 1"; sensitivity "one or more"; strict "two or more at 0" descriptive only.

**¶2.5** No test-set video is downloaded and no pipeline is run on it before F1a. After F1a, the fingerprinted external run script opens every file; if all open they are used as received, otherwise the whole set is converted with the F-a settings. Outputs go to a sealed file stamped immediately and opened at U5.

**¶2.6** Pipelines, features and thresholds are not re-selected (first-round definitions; Python canonical, JavaScript twin). The H3 score (Appendix A-2.8) is applied identically to both pipelines and is not the app's binary verdict. Detection failures follow the pair rule (A-2.6).

## 3. Reference standard

**¶3.1** Panel: seven non-author physiotherapists, without the two first-round raters, secured directly by the first author. Complete = at least one calibration round plus all 188 main videos; at least five completers are required (G-P). If six complete, one is removed by the F1a seed for an odd majority and enters leave-one-out and sensitivity analyses. Withdrawn raters' data are not used. No rater is removed for disagreement or frequent unjudgeable use; exclusion only for prespecified agreement violations (A-5.1), logged before U2, with the inclusive version as sensitivity.

**¶3.2** R1 (the first author) does not vote, adjudicate, or revise the rubric after F1a (MS19). Qualifications, independence form, late raters: A-5.2. The purpose sentence for raters is MS16 (no hypothesis).

**¶3.3** Raters do not know the hypotheses, first-round results, published labels or each other, and do not consult the registration documents, the first-round manuscript or the original dataset until adjudication closes. Files carry random numbers; orders differ; duplicates and re-rating units are unmarked; only face-masked copies are given.

**¶3.4** Per video, judgeability with a reason and the camera view are recorded first; per item, none / slight / marked / unjudgeable (unjudgeable only with an observable reason); the overall verdict is asked separately; the knee range band is record-only; each video has a "face visible" flag; each batch ends with a "no AI tool used" confirmation (A-5.3). Gate items: G-J, E0a overall, E0b thigh lift-off, E0c arm-height band, E0d knee-extension range band; other items are descriptive (rubric v2 draft `a74467b3c0ad068b`). Items with expected positives below 15 are descriptive only and not pooled.

**¶3.5** Calibration: one round of 12 units by default. Pass = stacked α over each exercise's gate items ≥ 0.40 and every rater's positive and unjudgeable proportions within panel median ± 0.20. If round 1 fails, a second round of 12 different units follows; if both fail, main rating proceeds and F2 records "calibration not met". Feedback, FAQ answers and the "minimum lift" test: A-5.4. After F1a the rubric changes only by written panel majority; authors do not change it.

**¶3.6** Majority, two steps. Unjudgeable if more than m/2 of m completers say so (exactly m/2: "judgeability uncertain", not unjudgeable in primary H2, both ways in sensitivity). Positive ("slight or more") if more than m_u/2 of the m_u who judged say so; exactly half or m_u < 3 is "uncertain" (excluded from primary; 0.5 in sensitivity). Same rule for the overall verdict and range bands.

**¶3.7** Blinded in-tool adjudication of E0a–E0d and the items of reviewer comment 3.5 with vote difference ≤ 1; a fixed script lists video numbers only; at most 60 videos per rater in seeded order, the rest keep the majority; adjudicated labels are sensitivity-only and shown beside every confirmatory and secondary result (A-5.5).

**¶3.8** Short-interval re-rating (MS21): the 40 units are re-shown unmarked; each rater's window opens two days after that rater's last main batch and closes within two days; targets: all gate items; reported: per-rater κ, panel mean and range, actual interval (median, range). The short interval may inflate agreement through recall (limitation). Not an opening condition; submission waits for the last window.

## 4. Analysis hierarchy

**Table 1.** Analysis hierarchy.

| Level | Members | Error control | Wording |
|---|---|---|---|
| Gates (six; not tests) | G-P panel; G-α (E0a–E0d); G-J judgeability; G-n counts; G-M external labels; G-R external reference | item-wise, unadjusted; pass / low confirmed / indeterminate | W1–W7 |
| Confirmatory | H1 label audit (after E0a); H2 non-masking unjudgeable difference (after G-J) | Holm m = 2 fixed; one-sided 0.0125 then 0.025; gated → not rejected | MS2, MS3; "with this panel" |
| Secondary description (X3) | H3 ΔAUC on the sealed set | outside Holm; one-sided 97.5% interval; no E cell | MS4, EM, EP; descriptive wording only |
| Secondary | S1 item detectability; S2 factors F-a to F-k; S3 browser verdict end-to-end; S4 operating points; S5 re-rating; S6 48-video module (not run: X3); R; C1; condition strata | unadjusted intervals; all reported | "not detected" with minimum detectable difference; equivalence only against a prespecified margin |
| Exploratory | X: Dawid–Skene; 1,080-branch multiverse | none | "exploratory" |

**¶4.1** Gate agreement: nominal Krippendorff α at "slight or more", missing allowed, 95% intervals by video and by session-cluster bootstrap; side columns do not change verdicts (A-5.6). Unjudgeable cap: rule B-2, value in F1b.

**¶4.2** H1: κ(published label, panel majority overall verdict) on judgeable units; H0 κ ≥ 0.40 against κ < 0.40; decided on the higher of the video and cluster upper bounds (A-2.3); report bundle A-5.7.

**¶4.3** H2: difference, published "incorrect" minus "correct", in the proportion of videos the majority judged unjudgeable with mostly non-masking reasons; H0 ≤ 0 against > 0; lower bound A-2.4; reason-specific and Mantel–Haenszel versions are sensitivity analyses.

**¶4.4** H3 (secondary description, X3): ΔAUC = AUC(reference) − AUC(deployed), pair rule, performer-cluster SE with t(K−1); no E cell is used; minimum detectable difference > 0.15, interval width 0.178–0.209 (reference values under X3, F0b-5); companion outputs A-5.8.

**¶4.5** H2's cluster side, H3, G-R and the G-M lower bound use cluster SE with t(K−1). For gates and H1, coverage simulations are rerun with F0 session sizes; if the boundary rejection rate exceeds 0.0375, the cluster interval switches from percentile to cluster-bootstrap SE with t(K−1), written in F1b. Empty DE* tables: A-3. Repeated cross-validation is not evidence of generalization (MS8).

**¶4.6** Every principal result carries the label-uncertainty columns ① majority ② probability label ③ leave-one-rater-out ④ size-matched random reduction ⑤ "marked only" ⑥ adjudicated ⑦ Dawid–Skene (exploratory) ⑧ unanimous subset ⑨ unjudgeable filled each way; H3 has its own set (A-5.8). States: Table 2, D25–D26. Secondary rules: A-5.9.

## 5. Decision rules

**Table 2.** One line per branch (identical to Appendix A-1; sentences in Appendix C).

<!-- TABLE2:BEGIN -->
| # | Gate / hypothesis | Opened at | Condition | Branch → action | Sentences |
|---|---|---|---|---|---|
| D01 | G-P panel | U1 | ≥ 5 raters complete; calibration record; M4 checks at F1a and U1 with a positive control, outputs fingerprinted | pass → U2 | MS14 / MS15 · MS17 |
| D02 | G-P panel | U1 | < 5 complete | P0: not opened, data stay sealed, wait and re-recruit | P0 |
| D03 | G-P panel | U1 | an M4 check output is not 0 | stop, report, count in the ethics paragraph | ETH4 |
| D04 | G-α, each of E0a–E0d | U2 | lower of the video and cluster 95% lower bounds ≥ 0.40, and unjudgeable proportion ≤ cap | pass; point ≥ 0.800 → W2, < 0.800 → W1, < 0.667 → W5 | W1 / W2 / W5 · W7 |
| D05 | G-α flag | U2 | a rater's unjudgeable proportion outside panel median ± 0.20, or conservative lower bound < 0.40 | pass stands; wording one step lower | W6 |
| D06 | G-α | U2 | higher of the two 95% upper bounds < 0.40 | low confirmed; item leaves label-based estimates (E0a: overall S1, S3; E0b: thigh S1, S3; E0c: arm S1, R arm; E0d: R knee) | W3 (+ W3x) |
| D07 | G-α | U2 | neither (includes unjudgeable above cap) | indeterminate; same exclusions as D06 | W4 |
| D08 | E0b two-stage | U2 | fails at "slight or more", passes at "marked only", meets G-n | thigh S1 for marked lift-off (secondary) | B2 |
| D09 | G-J | U2 | branches as D04–D07 | pass → H2 tested; otherwise H2 counted not rejected (m = 2 kept) | W1 / W2 · J1 · J2 · H2b |
| D10 | G-n | U2 | passed item with < 15 positives or < 15 negatives | no abstract or conclusion use; counts and intervals in appendix | N1 |
| D11 | G-M | F0–F1a | items 5–7 in fixed order: cluster lower bound of 3-rater α ≥ 0.40, ≥ 30 positives, ≥ 30 negatives | first passing item is the endpoint (none: X3) | EM · EP |
| D12 | G-M | F0–F1a | items 5–7 all fail | X3 (F0b): H3 descriptive; D21–D24 unused; external test leaves the title | X3 · T4 |
| D13 | G-R | U5 | reference-pipeline AUC one-sided 97.5% lower bound ≤ 0.5 | XR: no E sentence | XR · T4 |
| D14 | Holm | U3 | m = 2 fixed; 0.0125 then 0.025; a gated hypothesis has p = 1 | reject / not reject | MS2 · MS3 |
| D15 | H1 | U3 | E0a passed; max(video, cluster) upper bound < 0.40; Holm rejects | H1e, plus H1a (marginal-difference CI excludes 0) or H1b (marginals similar, threshold-free AUC upper bound low); H1d replaces H1a if rater spread is wide; H1c always | H1e · H1a / H1b / H1d · H1c · H1w |
| D16 | H1 | U3 | E0a passed; not rejected | point < 0.40 → H1f; point ≥ 0.40 → H1g | H1f / H1g |
| D17 | H1 | U3 | E0a indeterminate (P3b) | p = 1; prespecified estimate under a tentative reference, columns ② ③ | H1h |
| D18 | H1 | U3 | E0a low confirmed (P3a) | counted not rejected; no label-based estimate | W3 · N0 |
| D19 | H2 | U3 | G-J passed; one-sided lower bound > 0 and Holm rejects | rejected; otherwise not rejected | H2a / H2b |
| D20 | C1 | U3 | every panel cell; upper bound of mean D < 0 | sentence, plus C1b if E0a did not pass; otherwise numbers only | C1a · C1b / N0 |
| D21 | H3 | U5 | lower bound of Δ > 0 and complete-case lower bound > 0 | E1 | E1a · EM · EP |
| D22 | H3 | U5 | lower bound > 0, complete-case lower bound ≤ 0 | E1, alternative wording | E1b · EM · EP |
| D23 | H3 | U5 | upper bound < δ 0.10, lower bound not > 0 | E2 with minimum detectable difference | E2 · EM · EP |
| D24 | H3 | U5 | neither E1 nor E2 | E3 with interval and minimum detectable difference | E3 · EM · EP |
| D25 | State of H1, H2, S1, S3 | U3–U4 | a direction flip in ② ③ ⑤ ⑥ (③ judged by the majority of versions, k/m shown) → reference-dependent; else ⑧ same conclusion → held; ⑧ lost but inside the 2.5–97.5 band of ④ → inconclusive, outside → reference-dependent; ⑧ not computable → inconclusive; H2 uses ② ③ ⑧ ④ only | three states | CS1 / CS2 / CS3 |
| D26 | State of H3 | U5 | H3 columns keep direction and the complete case agrees → held; any flip → reference-dependent; otherwise inconclusive | three states | CS1 / CS2 / CS3 |
| D27 | S1 precision | U4 | AUC 95% width ≤ 0.25 → estimate with minimum detectable difference; > 0.25 → not determinable | estimate / not determinable | N0 / S1x |
| D28 | S2 equivalence | U4–U5 | one-sided 95% Clopper–Pearson upper bound on n/DE < 0.05 → equivalent; otherwise not shown | equivalent / not shown | S2e / S2n |
| D29 | R | U3 | E0c (arm) or E0d (knee) passed → label-based R; failed → withdrawn | reported / withdrawn | N0 / RA1 / RA2 |
| D30 | SC5 | end of rating | "face visible" flags on ≥ 10% of rater–video pairs | limitations open with masking limits, flag count, handling; confirmed exposures always counted | SC5 · ETH1 |
| D31 | Title | U2–U5 | P1, P2a, P2b and E cells → T0; P3a → T1 (two-way upper bound also < 0.40) or T2; P3b → T3; X3 or XR → T4 | template fixed here | T0 / T1 / T2 / T3 / T4 |
| D32 | Worst combination | U5 | P3b × H2 not rejected × X3 | claim line | WC |
| D33 | Every panel cell | U2 | response to comments 1.2, 1.3, 1.6 | same paragraph | RP |
<!-- TABLE2:END -->

## 6. Threshold values

**¶6.1** Every deciding value, its basis and the kind of basis are in Appendix B; values resting on convention or design judgment are described as such. The 0.40 boundary is conventional (MS1, MS6). "Judgeable" and "reference standard" need a point estimate ≥ 0.800; below 0.667 that fact is stated (W5). The unjudgeable cap and the two H1 branch values have their rule here and their value in F1b (B-2). Calibration pass probability under the current rule at true α 0.55: 0.203–0.787 (one round), 0.365–0.955 (within two); scenario probabilities: not used (X3 fixed at F0). All probabilities are model values.

## 7. Fixed points and order

**¶7.1** F0a (already-seen ledger; endpoint order, dichotomy and direction rules; stamped) → F0b (MobiPhysio label tallies, WLU session sizes, pre-F1 WLU checks; stamped) → G-M from labels only → **F1a** (block confirmation before any rater receives any video, rubric, or tool) → calibration → **F2** (rubric v2 final, calibration record, returned-form fingerprints, panel counts, realised split and orders, calibration rating times, final tool fingerprint and change history) → main rating → re-rating → adjudication → **F1b** no later than U1 → U1 to U6.

**¶7.2** F1b holds the analysis code that passed the known-truth simulation and the items listed in A-5.10. Rating files received between F2 and a late F1b are fingerprinted only and opened after F1b.

**¶7.3** Rating values are stored sealed on the rating server; before U1 analysts see counts only. Opening is a procedural sequence, not access control (MS10): U1 completion, calibration record, M4 check → U2 panel labels (G-α, G-J, G-n) → U3 H1, H2, C1, R → U4 S1–S4 → U5 sealed MobiPhysio outputs (H3, G-R, S2, F-k) → U6 exploratory; each step starts after the previous output's fingerprint. S5 opens as it comes.

**¶7.4** Public posting (society repository) after adjudication closes; times are fixed by the stamps. External sealed outputs are stamped as soon as they exist.

**¶7.5** Bootstrap 10,000 (gates, confirmatory) and 2,000 (secondary); within 0.0009 of a decision boundary, marked and rerun with 50,000. Seeds: A-2.10 — no person can choose them.

## 8. Correction rules

**¶8.1** Implementation defect: correction record → new fixed list → OpenTimestamps → public update if posted → rerun with the fixed file and hash → both values reported; for JavaScript–Python deviations Python is canonical. Plan change: after any opening step, added only as post hoc, never replacing a prespecified analysis. Wording-only changes: change log. The first-round corrections 1–5 table is published.

## 9. Ethics summary

**¶9.1** No committee review was sought; the reasons paragraph (ETH5, Appendix C) and measures M0–M10 (Appendix E) are fixed: M0 past-exposure record (period and task only); M1 face screening of all used videos; M2 opaque masks from head keypoints of every person found, widened by two face detectors, visually screened (ETH1); M3 no audio or carried-over metadata, random file numbers; M4 originals and frames stay on the authors' devices from the protocol freeze onward, checked post hoc at F1a, U1 and before submission (ETH4); M5 delivery under a written agreement; M6 pipelines on unmasked study copies, raters on masked copies only; M7 frame-level keypoints not released; M8 removal channel; M9 this freeze; M10 no face, gait or motion recognition and no attempt to identify anyone.

**¶9.2** A "face visible" flag stops rating of that video; the video is masked again, visually screened again and replaced for every rater who received it, with its copy version recorded; earlier ratings are kept in the primary analysis and their removal is a sensitivity analysis. The flag detects residual exposure after viewing and does not prevent it. An uploader's consent report at any stage removes that video or dataset, with counts only reported (A-5.11).

**¶9.3** AI drafted the rubric v2 text, analysis code and documents; it did not answer rater questions or rate. Frames placed in AI conversations before the protocol freeze: A-5.15. Ethics evidence fingerprints are in Appendix F.
