"""정규 표의 칸 값과 문항 목록(입력_규격.md 3절).

평가자 × 단위 × 문항 한 칸의 값:
  1 양성(오류 있음 · 부정확 · G-J 에서는 «판정 불가»)
  0 음성
  NA_ITEM  그 문항에서 «판정 불가»를 고름(이유가 따로 있다)
  NA_VIDEO 영상 단위에서 «판정하기 어렵다»를 골라 그 문항을 묻지 않음(items_asked = false)
  MISSING  판정 없음(얼굴 신고 · 미완료 · 채택 없음 · 철회)
"""
POS, NEG = 1, 0
NA_ITEM = -1
NA_VIDEO = -2
MISSING = -9

# 합의(4-9 두 단계 일반식)의 결과 값
L_POS, L_NEG = 1, 0
L_UNJ = -1          # 1단계: 판정 불가 표 > m/2
L_UNC_J = -3        # 1단계: 판정 불가 표 = m/2 («판정 가능성 불확실»)
L_UNC = -4          # 2단계: 양성 = m_u/2 이거나 m_u < 3 («불확실»)
L_NONE = -9         # 표가 하나도 없음

GJ = "G-J"
E0A = "E0a"
GATE_ITEMS = ["G-J", "E0a", "E0b", "E0c", "E0d"]            # 7-1 498
ALPHA_GATE_ITEMS = ["E0a", "E0b", "E0c", "E0d"]             # 7-1 503 G-α
ITEM_EXERCISE = {"G-J": None, "E0a": None, "E0b": "knee", "E0c": "arm", "E0d": "knee"}

ARM_ITEMS = ["ARM_ASSIST", "ARM_MOMENTUM", "ARM_PAUSE", "ARM_DROP", "ARM_PLANE", "ARM_SHOULDER", "ARM_TRUNK"]
KNEE_ITEMS = ["KNEE_HAND", "KNEE_OTHERLEG", "KNEE_MOMENTUM", "E0b", "KNEE_DROP", "KNEE_ABDUCT", "KNEE_TRUNK"]
BAND_ITEMS = {"E0c": "arm", "E0d": "knee"}

JUDG_OK = "ok"
JUDG_REASONS = ["not_exercise", "no_movement", "incomplete", "out_of_frame", "oblique_view", "occlusion"]
OCCLUSION = "occlusion"
GRADES = {"none": 0, "slight": 1, "marked": 2}
# 띠 문항의 서열(옆 칸 «세 등급 서열 α» 용 · 7-1 509) — 보기 차례(rubric_v2_초안.json items[].options)대로 올림 폭이 커지는 쪽.
# 어느 보기가 «결손(양성)»인지는 서열과 따로 설정 band_positive(모호 M-02)가 정한다.
BAND_ORDER = {"E0c": {"below": 0, "level": 1, "above": 2}, "E0d": {"little": 0, "half": 1, "nearly_full": 2}}

CAL_KINDS = ("cal1", "cal2")
MAIN = "main"
RETEST = "retest"
ADJUD = "adjud"


def item_exercise(item):
    """문항이 어느 운동의 단위에서 판정되나(None = 둘 다)."""
    if item in ITEM_EXERCISE:
        return ITEM_EXERCISE[item]
    if item.startswith("ARM_"):
        return "arm"
    if item.startswith("KNEE_"):
        return "knee"
    if item.startswith("E0b@"):
        return "knee"
    raise KeyError(item)
