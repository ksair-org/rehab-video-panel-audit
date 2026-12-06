"""설정 읽기 — 7-4 기준값과 «결정 대기» 스위치.

실제 판정 자료로 돌릴 때(개봉)는 «결정 대기» 가 하나라도 남아 있으면 멈춘다(rc 4).
모의 자료는 --allow-undecided 로만 자리값을 쓴다 — 결과에 따라 값을 고르는 길은 없다.
"""
import copy
import hashlib
import json
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
DEFAULT_PATH = HERE.parent / "분석_설정.json"


class UndecidedError(RuntimeError):
    pass


class Config:
    def __init__(self, data, path=None):
        self.data = data
        self.path = path
        self.k = data["기준값_7-4"]
        self.items = data["문항"]
        self.pending = data["결정_대기"]

    @classmethod
    def load(cls, path=None, overrides=None):
        p = pathlib.Path(path) if path else DEFAULT_PATH
        d = json.loads(p.read_text(encoding="utf-8"))
        if overrides:
            d = copy.deepcopy(d)
            for key, val in overrides.items():
                d["결정_대기"][key]["value"] = val
        return cls(d, p)

    def sha256(self):
        return hashlib.sha256(json.dumps(self.data, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()

    def get(self, key):
        """결정 대기 스위치의 지금 값."""
        return self.pending[key]["value"]

    def undecided(self):
        return sorted(k for k, v in self.pending.items() if not v.get("decided"))

    def require_decided(self, allow_undecided):
        und = self.undecided()
        if und and not allow_undecided:
            raise UndecidedError("결정 대기 스위치가 남아 있어 실제 자료로 돌리지 않는다: " + ", ".join(und))
        return und

    # 자주 쓰는 값
    @property
    def gate(self):
        return float(self.k["gate"])

    def holm_levels(self):
        a = float(self.k["alpha_familywise_one_sided"])
        m = int(self.k["holm_family"])
        return [a / (m - i) for i in range(m)]          # m=2 → [0.0125, 0.025]

    def error_items(self, exercise):
        return list(self.items["arm_error" if exercise == "arm" else "knee_error"])
