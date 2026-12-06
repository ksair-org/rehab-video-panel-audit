"""정규 표(평가자 × 단위 × 문항)와 그 위의 작은 도구들.

Panel 하나 = 한 판정 묶음 종류(본 판정 · 재판정 · 보정 1바퀴 · 보정 2바퀴 · 조정)의 표.
원 라벨은 여기 없다 — U3 부터 OrigLabels 로 따로 연다(stages.py).
"""
from dataclasses import dataclass, field

import numpy as np

from .codes import MISSING, NA_ITEM, NA_VIDEO, item_exercise


@dataclass
class Panel:
    kind: str
    units: np.ndarray                 # (N,) 단위 번호(문자)
    raters: list                      # 평가자 기호
    exercise: np.ndarray              # (N,) arm | knee
    session_coarse: np.ndarray        # (N,)
    session_fine: np.ndarray          # (N,) — 없으면 빈 글자
    codes: dict                       # 문항 → (N×R) int — 주 문턱
    codes2: dict                      # 문항 → (N×R) int — 2차 문턱(«뚜렷함만»)
    ordinal: dict                     # 오류 문항 → (N×R) 등급 0/1/2 · 판정 불가 −1 · 결측 −9
    item_reason: dict                 # 문항 → (N×R) 이유(판정 불가일 때) 또는 None
    gj_reason: np.ndarray             # (N×R) judgeability 값(ok 또는 이유) 또는 None
    view: np.ndarray                  # (N×R)
    face_flag: np.ndarray             # (N×R) bool
    flagged: np.ndarray               # (N×R) bool — status == flagged(판정 결측)
    t_finished: np.ndarray            # (N×R) 서버 끝 시각(UTC ISO) 또는 None
    dwell_ms: np.ndarray              # (N×R) float
    unit_rows: dict = field(default_factory=dict)   # 단위 → 그 단위의 row_id 들
    rep_row: dict = field(default_factory=dict)     # 단위 → 대표 row_id(출력용 · 가장 작은 row_id)
    attrs: dict = field(default_factory=dict)       # 단위 속성(가림 부담 등) 이름 → (N,)

    @property
    def N(self):
        return len(self.units)

    @property
    def R(self):
        return len(self.raters)

    def unit_mask(self, item):
        ex = item_exercise(item)
        if ex is None:
            return np.ones(self.N, bool)
        return self.exercise == ex

    def votes(self, item, threshold="primary", units_mask=None, raters=None):
        src = self.codes if threshold == "primary" else self.codes2
        v = src[item]
        m = self.unit_mask(item) if units_mask is None else (self.unit_mask(item) & units_mask)
        v = v[m]
        if raters is not None:
            idx = [self.raters.index(r) for r in raters]
            v = v[:, idx]
        return v, m

    def subset_raters(self, keep):
        idx = [self.raters.index(r) for r in keep]
        sel = lambda d: {k: v[:, idx] for k, v in d.items()}
        return Panel(self.kind, self.units, list(keep), self.exercise, self.session_coarse, self.session_fine,
                     sel(self.codes), sel(self.codes2), sel(self.ordinal), sel(self.item_reason),
                     self.gj_reason[:, idx], self.view[:, idx], self.face_flag[:, idx], self.flagged[:, idx],
                     self.t_finished[:, idx], self.dwell_ms[:, idx], self.unit_rows, self.rep_row, self.attrs)

    def subset_units(self, mask):
        mask = np.asarray(mask, bool)
        sel = lambda d: {k: v[mask] for k, v in d.items()}
        keep = set(self.units[mask].tolist())
        return Panel(self.kind, self.units[mask], list(self.raters), self.exercise[mask], self.session_coarse[mask],
                     self.session_fine[mask], sel(self.codes), sel(self.codes2), sel(self.ordinal), sel(self.item_reason),
                     self.gj_reason[mask], self.view[mask], self.face_flag[mask], self.flagged[mask],
                     self.t_finished[mask], self.dwell_ms[mask],
                     {u: r for u, r in self.unit_rows.items() if u in keep},
                     {u: r for u, r in self.rep_row.items() if u in keep},
                     {k: np.asarray(v)[mask] for k, v in self.attrs.items()})


def is_na(v):
    return (v == NA_ITEM) | (v == NA_VIDEO)


def is_present(v):
    return v != MISSING


def is_judged(v):
    return (v == 0) | (v == 1)


@dataclass
class OrigLabels:
    """원 라벨 — U3 부터만 만든다(stages.require_stage). 1 = 원 «부정확» · 0 = 원 «정확»."""
    by_unit: dict

    def vector(self, units):
        return np.array([self.by_unit.get(u, MISSING) for u in units])
