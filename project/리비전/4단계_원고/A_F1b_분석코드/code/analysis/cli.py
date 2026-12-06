"""명령 한 줄.

  조정 대상(본 판정 끝 · U1 전):
    python -m analysis.cli adjud  --in <입력 폴더> --out <출력 폴더>
  개봉(U1 → 정한 단계까지 · 단계마다 앞 단계 지문을 재고 연다):
    python -m analysis.cli run    --in <입력 폴더> --out <출력 폴더> --until U3
  입력 폴더 = 서버/ · 열쇠_*.csv · 영상표.csv · 평가자_명부.csv · 실행_입력.json · (U3 부터) 원라벨표.csv
              · (U4) WLU_파이프라인.csv · (U5) H3_봉인출력.csv — 파일 이름은 --key 등으로 바꿀 수 있다.
  F1b · 쪽지 5(2026-11-17): 조정 명령(adjud)은 실제 개봉에서 돌리지 않는다(조정 목록을 만들지 않는다 · 쪽지 5 §2 32행) ·
              실행_입력 «F2»: {path, sha256} = F2 둘째 부분의 값 파일(MS22 [k1] · [k2] · 건넨 수) · 명부 status 에 not_issued ·
              U1 은 실행마다 따로 둔 출력 폴더에 낸다(같은 폴더의 U1 결과를 덮어쓴다 — 쪽지 5 §2 · F1b_초안.md).
종료 코드: 0 끝 · 2 입력 꼴 · 3 정하지 않는 겹침(채택 둘 · 같은 저장 둘이 다름) · 4 결정 대기 스위치 남음 · 5 제외 사유 미기록 ·
          6 단계 지문 어긋남 · 7 G-P 미통과(P0 · M4 · 보정 기록).
"""
import argparse
import json
import pathlib
import sys

from . import note5, report, sentences
from .config import UndecidedError
from .io_tool import InputError
from .stages import ORDER, STAGE_FN, Context, StageError

import hashlib

# F1b: 문장 표 · 한 장 표는 찍힌 F1a 판만 읽는다. 찍힌 판의 자리(F1 폴더)는 이 코드 자리(4단계_원고/A_F1b_분석코드/code)에서
# 위로 네 칸 — 옛 꼴 `parents[2] / "A_F1a_본문"` 은 복사본에서 없는 자리라 문장 출력이 소리 없이 빠졌다(11-16 기준선).
F1_DIR = pathlib.Path(__file__).resolve().parents[4] / "3단계_준비" / "F1_준비_2026-11-15"
A_DIR = F1_DIR / "A_F1a_본문"
F1A_LIST = A_DIR / "부록F_지문목록.sha256"


def _f1a_sha(rel):
    """F1a 지문 목록에서 그 파일(F1 기준 상대 경로)의 sha256 — 없으면 None."""
    if not F1A_LIST.exists():
        return None
    for line in F1A_LIST.read_text(encoding="utf-8").split("\n"):
        parts = line.split("  ", 1)
        if len(parts) == 2 and parts[1].strip() == rel:
            return parts[0].strip()
    return None


def check_sentence_files(a):
    """기본 자리(찍힌 F1a)의 문장 표 · 한 장 표면 F1a 목록의 지문과 같아야 한다 — 없거나 다르면 rc 2 로 멈춘다(소리 없이 빼지 않는다)."""
    for path, rel in ((a.sentences, "A_F1a_본문/부록_시나리오_문장.md"), (a.table, "A_F1a_본문/부록_결정규칙_한장표.md")):
        p = pathlib.Path(path)
        if not p.exists():
            raise InputError(f"문장 출력 입력이 없다: {rel} — 찍힌 F1a 자리를 확인한다(--no-sentences 는 모의 · 시험 전용)")
        if p.resolve() == (F1_DIR / rel).resolve():
            want = _f1a_sha(rel)
            got = hashlib.sha256(p.read_bytes()).hexdigest()
            if want is None or want != got:
                raise InputError(f"{rel} 의 지문이 F1a 목록과 다르다 — 찍힌 판이 아닌 글로는 문장을 내지 않는다")
    # F1b · 쪽지 5 §4: 문장 표에 쪽지 5 의 글자 바꿈이 그대로 들어가는지 단계를 열기 전에 잰다(어긋나면 rc 2 — 보고 때 멈추지 않게)
    note5.amend_sentences(sentences.load_sentences(a.sentences)[0])


def _paths(a):
    base = pathlib.Path(a.inp)
    key = a.key or next(iter(sorted(base.glob("열쇠_*.csv"))), None)
    a.key = str(key) if key else None
    a.data = a.data or str(base / "서버")
    a.videos = a.videos or str(base / "영상표.csv")
    a.roster = a.roster or str(base / "평가자_명부.csv")
    a.run_input = a.run_input or str(base / "실행_입력.json")
    a.orig = a.orig or str(base / "원라벨표.csv")
    if a.pipeline is None and (base / "WLU_파이프라인.csv").exists():
        a.pipeline = str(base / "WLU_파이프라인.csv")
    if a.h3 is None and (base / "H3_봉인출력.csv").exists():
        a.h3 = str(base / "H3_봉인출력.csv")
    # F1b 가 더한 인자(s3 · s3_video · rowmap) — 찍힌 조정 다리(L_조정_다리/adj_bridge.py 322–325행)는 이 인자가 없는 Namespace 로
    # _paths 를 부른다. 없으면 None 으로 채운 뒤 같은 규칙으로 찾는다(다리 시험 34개가 이것으로 깨졌다 · 11-16 22:3x).
    for name in ("s3", "s3_video", "rowmap", "s2_baseline", "h3_sens"):
        if not hasattr(a, name):
            setattr(a, name, None)
    if a.s3 is None and (base / "S3_브라우저.csv").exists():
        a.s3 = str(base / "S3_브라우저.csv")
    if a.s3_video is None and (base / "S3_브라우저_영상.csv").exists():
        a.s3_video = str(base / "S3_브라우저_영상.csv")
    # F1b(11-18 · 어긋남 N-13): S2 기준 표 — B_기계실험/out/WLU_S2_기준.csv 를 IN 에 함께 둔다. WLU_파이프라인.csv 가 있는데
    # 이 표가 없으면 U4 가 rc 2 로 멈춘다(stages.read_s2_baseline)
    if a.s2_baseline is None and (base / "WLU_S2_기준.csv").exists():
        a.s2_baseline = str(base / "WLU_S2_기준.csv")
    # F1b H1(11-18): 민감도 (가) H3 표 — analysis.h3_adapter 가 <IN> 에 함께 낸다
    if a.h3_sens is None and (base / "H3_봉인출력_민감도.csv").exists():
        a.h3_sens = str(base / "H3_봉인출력_민감도.csv")
    return a


def main(argv=None):
    ap = argparse.ArgumentParser(prog="analysis.cli")
    ap.add_argument("cmd", choices=["adjud", "run"])
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--until", default="U3", choices=ORDER[1:])
    ap.add_argument("--from-stage", default="U1", choices=ORDER[1:])
    ap.add_argument("--key")
    ap.add_argument("--data")
    ap.add_argument("--videos")
    ap.add_argument("--roster")
    ap.add_argument("--run-input")
    ap.add_argument("--orig")
    ap.add_argument("--pipeline")
    ap.add_argument("--h3")
    ap.add_argument("--h3-sens", dest="h3_sens", help="H3_봉인출력_민감도.csv(h3_adapter · in_sens) — 기본 <in>/H3_봉인출력_민감도.csv")
    ap.add_argument("--s3", help="S3_브라우저.csv(B 출력_규격 2절)")
    ap.add_argument("--s3-video", dest="s3_video", help="S3_브라우저_영상.csv(B 출력_규격 2절)")
    ap.add_argument("--s2-baseline", dest="s2_baseline", help="WLU_S2_기준.csv(B · condition, input_copy, baseline, extra_baseline, why) — 기본 <in>/WLU_S2_기준.csv")
    ap.add_argument("--rowmap", help="vid,row_id 대응표 — S3 두 표에 row_id 칸이 없을 때만(B 출력_규격 0절 · 잇기가 어긋나면 U4 가 rc 2)")
    ap.add_argument("--config")
    ap.add_argument("--override", help="결정 대기 스위치 JSON(모의 · 민감도 전용) — 예 '{\"m_rule\": \"panel\"}'")
    ap.add_argument("--allow-undecided", action="store_true", help="모의 자료 전용 — 결정 대기 스위치의 자리값으로 돈다")
    ap.add_argument("--with-items", action="store_true", help="조정 목록에 영상마다 대상 문항 id 를 함께(표 수는 없음)")
    ap.add_argument("--fast", type=int, default=0, help="시험 전용 — 부트스트랩 횟수를 이 값으로(실제 개봉에서는 쓰지 않는다)")
    ap.add_argument("--sentences", default=str(A_DIR / "부록_시나리오_문장.md"))
    ap.add_argument("--table", default=str(A_DIR / "부록_결정규칙_한장표.md"))
    ap.add_argument("--no-figures", action="store_true")
    ap.add_argument("--no-sentences", action="store_true", help="모의 · 시험 전용 — 문장 출력을 내지 않는다(실제 개봉에서는 쓰지 않는다)")
    a = _paths(ap.parse_args(argv))
    try:
        if a.cmd == "run" and not a.no_sentences:
            check_sentence_files(a)
        ctx = Context(a)
        if a.cmd == "adjud":
            s = STAGE_FN["ADJ"](ctx)
            print(f"조정 대상 {s['n_listed']}편(상한 전 {s['n_before_cap']}) · 목록 sha256 {s['list_sha256'][:16]}")
            return 0
        res = {}
        start, stop = ORDER.index(a.from_stage), ORDER.index(a.until)
        for s in ORDER[1:start]:
            res[s] = ctx.load_stage(s)
        for s in ORDER[start:stop + 1]:
            res[s] = STAGE_FN[s](ctx)
            print(f"{s} 끝")
        rep = pathlib.Path(a.out) / "보고"
        report.tables(_reload(ctx, res), rep)
        if not a.no_figures:
            report.figures(_reload(ctx, res), rep / "그림")
        if not a.no_sentences:
            js = report.sentence_output(_reload(ctx, res), rep / "문장", a.sentences, a.table)
            print(f"문장 출력 · 한 장 표와 어긋난 D 줄 {len(js['mismatch'])} · 없는 번호 {len(js['missing'])}")
        return 0
    except UndecidedError as e:
        print(f"멈춤(rc 4): {e}", file=sys.stderr)
        return 4
    except InputError as e:
        print(f"멈춤(rc {e.rc}): {e}", file=sys.stderr)
        return e.rc
    except StageError as e:
        print(f"멈춤(rc {e.rc}): {e}", file=sys.stderr)
        return e.rc


def _reload(ctx, res):
    """보고는 단계 결과 파일(지문을 잰 바로 그 파일)에서 읽는다."""
    return {s: ctx.load_stage(s) for s in res}


if __name__ == "__main__":
    sys.exit(main())
