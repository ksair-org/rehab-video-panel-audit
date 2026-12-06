# IEEE Xplore 검색 기록 — 담당 E (2026-11-16 21:29 KST)

**결과: 확인 불가 — 첫 쪽에서 막혀 멈췄다(우회하지 않음).** 조합 선례에 관한 새 정보는 없다(«메인 결정 필요» 해당 없음 — 다만 아래 결론 ① 의 꼴 선택은 메인 몫).

## 1. 무엇을 했나

- 도구: `_도구/xplore_search.py`(`~/.venvs/rater-tool/bin/python -I -B` · Playwright `channel="chrome"` · 헤드리스 · 새 임시 프로필 · 로그인 없음 · 로봇 확인 우회 장치 없음). 식은 11-12 다른 곳에서 쓴 식(`문헌보강_2026-11-12/문헌지도.md` 4-1 (가) · (나) · (다))을 Xplore 꼴로 옮긴 10개(양성 대조 2 · (가) 3 · (나) 2 · (다) 1 · 부가-1 2) — 글자 그대로는 스크립트의 `QUERIES`. 검색어는 일반 낱말 · 공개 자료 이름뿐.
- 실행: `--probe`(첫 식 하나만 — 양성 대조 P1 `"UI-PRMD"` · 2018–2026)로 먼저 열어 봄. 시각 2026-11-16 21:29:13 KST(`date`).
- 연 쪽: 1. 받은 것: HTTP **418** · 쪽 제목 «IEEE Xplore - Unable to Load Page» · 화면 글자 «Unusual Traffic Detected (Error 418) IEEE Xplore has detected an unusual request pattern. To protect site performance, this action has been restricted. If you require high-volume access to IEEE content, please request an IEEE API key.» 
- 그 자리에서 멈췄다(rc 3). 나머지 9식은 돌리지 않았다. 다시 시도 · 다른 브라우저 이름 · 숨김 장치 · 프록시 · API 열쇠 신청을 하지 않았다.
- 원 기록: `_조회/xplore/20261116_212913/{P1.json, run.json}`(화면 그림 없음).

| 식 | 갈래 | 해 | 건수 | 거른 수 | 남은 후보 |
|---|---|---|---|---|---|
| P1 `"UI-PRMD"` | 양성 대조 | 2018–2026 | 확인 불가(HTTP 418) | — | — |
| P2 · Q1–Q6 · B1 · B2 | (가) · (나) · (다) · 부가-1 | — | 돌리지 않음(막힌 뒤 멈춤) | — | — |

## 2. 결론 두 줄

1. **«we did not identify» 꼴이 서는가 — 판단 못 함.** 까닭: IEEE Xplore 를 보지 못했다(자동 접근이 HTTP 418 로 막힘). 재설계서 2-3 조건 ② 에 따라 원고는 부재 주장 없는 꼴(«Our contribution is to combine them …» · `\ifxploresearched` 거짓)과 검색 문장 없음으로 두고, 본 곳 · 날짜와 IEEE Xplore · ACM DL 을 보지 못한 사실을 한계(구조안 VI-19)에 적는다. [sentence withheld: working note]
2. **부가-1 에 더할 문헌: 0편(Xplore 에서).** 부가-1 의 n 은 11-12 검색분(10편 — `응답서용_요약.md` 3절)만이다.

## 3. 원고 · 응답서에 쓸 검색 문장(Xplore 를 보지 못한 지금의 꼴)

- 관련 연구(검색 문장 대신 한계 쪽에 둘 문장 · **11-16 22:2x 고침 — 5절 열린 API 보강 반영**): «We searched PubMed, Europe PMC, OpenAlex, arXiv and Crossref on 12 November 2026. For IEEE-published records we also ran the same ten search strings against the Crossref (IEEE member) and OpenAlex (IEEE publisher) metadata on 16 November 2026; these title-and-abstract queries returned 37 distinct records, which we screened by title and abstract. IEEE Xplore itself and the ACM Digital Library were not searched, so studies indexed only there may have been missed.»
  - 옛 문장(11-16 21:29): «We searched PubMed, Europe PMC, OpenAlex, arXiv and Crossref on 12 November 2026; IEEE Xplore and the ACM Digital Library were not searched, so studies indexed only there may have been missed.»
- 응답서 부가-1(심사자 1 Q4) 틀의 «[IEEE Xplore,]» 칸은 지운다 — «We searched PubMed, Europe PMC, arXiv, OpenAlex and Crossref for peer-reviewed studies published from January 2024 to 12 November 2026 …».
  - 11-16 22:2x 덧붙임 꼴(D 가 고름): «… to 12 November 2026, and on 16 November 2026 we queried the Crossref and OpenAlex metadata of IEEE-published records with the same search strings; IEEE Xplore itself was not searched.» — 부가-1 에 더한 문헌 수는 그대로(이 조회로 더한 것 0).
- 금지 낱말 셈(`check_all.scan_text` · 두 문장): 0. 고친 두 문장(`_조회/ieee_api/new_sentences.txt`)도 `check_all.scan_text` 0 · 원고 담당 `check_wording.py --with-comments` 0(34규칙).

## 4. 한계

- 418 은 자동 접근을 막은 것이지 결과 0 이 아니다 — 이 기록으로 IEEE Xplore 에 대해 «없음»을 말할 수 없다.
- 식은 스크립트에 남겼다(투고 직전 · 손 검색 때 같은 식). 손 검색이면 식마다 결과 수와 관련도 차례 위 100건의 제목을 적고, 남는 후보는 DOI 로 Crossref 를 다시 조회한 뒤 본문을 본 것만 인용 후보로 둔다.

## 5. 열린 API 보강 — Crossref(IEEE member 263) · OpenAlex(발행처 IEEE) (2026-11-16 22:07:35–22:14:08 KST · 메인 마무리 5(나))

**이 조회는 Xplore 화면 검색을 대신하지 않는다(J-13 (라) 그대로).** 그래서 «we did not identify» 꼴(조건 ②)은 여전히 서지 않는다 — 원고는 부재 주장 없는 꼴 그대로.

- 도구: `_도구/ieee_api_search.py`(식은 `xplore_search.py` 의 QUERIES 열 개를 그대로 가져옴 · UA «ref-check/1.0 (bibliographic verification script)» · 메일 없음 · 요청 사이 3초 · OpenAlex 가 429 «retry in 10s» 를 주면 그 말대로 기다림 — 이번 판은 0번) → `_도구/screen_ieee_api.py`(이미 아는 DOI 106개 — refs_master · 옛 refs.bib · 원고 refs.bib · refs_추가.bib — 와 가름). 실행 rc **0** · 원 응답 `_조회/ieee_api/20261116_220735/`(식마다 `<id>_openalex_p*.json` · `<id>_crossref_o*.json` · `run.json` · `screen.json` · 후보 초록 `abstracts_*.json`). 앞선 22:03 판 둘은 (1) OpenAlex 429 에 재시도가 없어 rc 1 · (2) 양성 대조 설계를 고치려고 도중에 멈춤 — 원 응답은 `20261116_220322/` · `20261116_220341/` 에 그대로 둠.
- 옮긴 뜻:
  - OpenAlex: `title_and_abstract.search:<식 글자 그대로>`(AND · OR · 따옴표 · 괄호를 그대로 받음 — 11-16 22:0x 시험: «"rehabilitation exercise"» 108 → AND «"pose estimation"» 5 → OR 넓힘 6) + `primary_location.source.publisher_lineage:P4310319808|P4322697011`(IEEE 두 id) + `publication_year` 범위. 제목 · 초록만 본다(Xplore «All Metadata» 의 색인어 · 저자 낱말은 못 봄).
  - Crossref: `/members/263/works?query.bibliographic=<식의 낱말>` 관련도 위 200건 → 같은 식을 제목 · 부제 · 초록에 이 스크립트가 다시 걸어 남김. Crossref 의 IEEE 기록은 대개 초록이 없어(받은 200건 가운데 초록 있는 것 2~45건) 거의 모두 제목으로만 걸러진다 — **Crossref 쪽은 보조이고, 건수는 OpenAlex 가 주다.**
- 양성 대조(먼저 셈):
  - 발행처 대조 — Liao 2020 TNSRE(`10.1109/tnsre.2020.2966249` · UI-PRMD 를 쓴 IEEE 논문): Crossref member **263** · OpenAlex 발행처 **P4310319808** → 두 API 가 IEEE 로 적는다.
  - P1 `"UI-PRMD"` → OpenAlex **18건 · 모두 10.1109 DOI**(예: Deb 2022 TNSRE «Graph Convolutional Networks for Assessment of Physical Rehabilitation Exercises» `10.1109/tnsre.2022.3150392`) → 식 · 발행처 거름이 IEEE 의 UI-PRMD 문헌을 잡는다.
  - Liao 2020 은 P1 18건에 없다 — OpenAlex 초록(120낱말)에 «UI-PRMD» 낱말이 없어서다(본문에서만 씀). 제목 · 초록 검색의 한계로 적는다(판정에는 쓰지 않음).

| 식 | 갈래 | 해 | OpenAlex 건수 | Crossref 느슨한 수 / 받은 200건 중 식에 맞음 | 둘 합(겹침 뺌) | 이미 앎 | 새 후보 | 가까운 연구 |
|---|---|---|---|---|---|---|---|---|
| P1 `"UI-PRMD"` | 양성 대조 | 2018–2026 | 18 | 429 / 0 | 18 | 0 | 18 | 0 |
| P2 | 양성 대조 | 2018–2026 | 3 | 87412 / 0 | 3 | 0 | 3 | 0 |
| Q1 | (가) 재판정 | 2018–2026 | 0 | 841 / 0 | 0 | — | 0 | 0 |
| Q2 | (가) 재판정 · 자료 이름 | 2018–2026 | 0 | 6175 / 0 | 0 | — | 0 | 0 |
| Q3 | (가) 원 라벨 대조 | 2018–2026 | 0 | 12442 / 0 | 0 | — | 0 | 0 |
| Q4 | (나) 패널 신뢰도 + 자세 추정 | 2018–2026 | 0 | 1124 / 0 | 0 | — | 0 | 0 |
| Q5 | (나) 외부 · 봉인 시험 | 2018–2026 | 1 | 11171 / 0 | 1 | 0 | 1 | 0 |
| Q6 | (다) 같은 자료(WLU) | 2018–2026 | 0 | 9415 / 0 | 0 | — | 0 | 0 |
| B1 | 부가-1 (i) 원격재활 운동 평가 | 2024–2026 | 19 | 4847 / 1 | 19 | 0 | 19 | 0 |
| B2 | 부가-1 (ii) 라벨 잡음 · 재주석 | 2024–2026 | 1 | 723 / 0 | 1 | 0 | 1 | 0 |

- 새 후보는 식을 넘어 겹쳐 **37건(서로 다른 DOI)**. 37건 모두 OpenAlex 초록을 받아(`abstracts_text.json` · 37/37 초록 있음) 낱말 표(재주석 · 라벨 잡음 · 평가자 일치 · 물리치료사 · 외부 · 교차 자료 · WLU · 사전 지정)로 고르고 그 문장을 읽었다.
- 거른 기준(이 연구와 «가까운» = 표 갈래에 들 만한 것): ① 공개 재활 운동 자료의 라벨을 독립 평가자가 다시 판정 · 점검 ② 평가자 패널 신뢰도와 자세 추정 판정을 한 연구에서 잇고 미리 정한 기준으로 봄 ③ 봉인 · 외부 자료 시험 ④ WLU 자료.
- 판정: **새 가까운 연구 0 — 본 곳 OpenAlex · Crossref(IEEE 한정) · 식 열 개 · 2026-11-16 22:07–22:14 KST.** 걸린 것들은 UI-PRMD · KIMORE 위의 모델 정확도 논문(그래프 · 트랜스포머 등), 원격재활 시스템 · 개관, 일반 라벨 정화 방법(TPAMI 2026 · 원격 탐사 자료 — 재활 아님)이다. 가장 가까운 셋과 까닭:
  - `10.1109/i3ctcon68242.2026.11507447`(2026 학술대회 · Q5 · P1): KIMORE · UI-PRMD 위 모델 · 초록의 «cross-dataset» 은 일반화의 어려움을 말한 것 — 라벨 재판정 · 패널 없음.
  - `10.1109/tnsre.2022.3219085`(체계적 개관): «high agreement between automated methods and therapists» — 기존 연구를 모은 개관이지 라벨 재판정이 아님.
  - `10.1109/imsa65733.2025.11167810`(2025 학술대회 · B1): 물리치료사가 «도와» 찍은 영상 자료 — 평가자 일치 · 재판정 없음.
- 그래서 rows_cmp · refs_추가.bib 에 더한 것 없음(DOI 검증 대상 0). 부가-1 의 n 도 그대로.
- 한계: OpenAlex 의 제목 · 초록 검색이라 Xplore 의 색인어 · 저자 낱말 · 전문 검색과 다르다(Liao 2020 이 빠진 것이 그 예). Crossref 쪽은 초록이 드물어 제목 거름에 가깝다. ACM DL 은 보지 않았다.
