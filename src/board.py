"""
실시간 관계·정보 판: 낮에 발언이 나올 때마다 한 번 분류해서
관계 매트릭스(발언자 → 대상)와 역할 주장·모순을 게임 내내 누적한다.
직접 만든 NPC는 같은 판을 공유해서 읽는다 (분류 호출을 두 번 하지 않음).
"""
import json
import os

from i18n import t, role as role_name
from sensors import RelationshipTracker, InformationTracker


def claims_on():
    """NPC_CLAIMS=off 이면 NPC 프롬프트에 역할 주장·모순을 넣지 않는다 (비교 실험용, 기본 on)"""
    return os.getenv("NPC_CLAIMS", "on").strip().lower() not in ("off", "false", "0")


def _dedupe(seq):
    """같은 주장을 연달아 반복한 건 한 번으로 (경찰 → 경찰 → 의사 = 경찰 → 의사)"""
    out = []
    for x in seq:
        if not out or out[-1] != x:
            out.append(x)
    return out


class Board:
    def __init__(self, names):
        self.names = list(names)
        self.rel = RelationshipTracker(self.names[0], self.names)
        self.info = InformationTracker(self.names[0], self.names)
        self.log = []

    def add(self, analyzed, turn):
        outs = []
        for sp in analyzed:
            for p in (sp.get("all_patterns") or [sp]):
                if p.get("structured_output"):
                    outs.append(p["structured_output"])
                    self.log.append({"turn": turn, "speaker": sp.get("speaker"), "pattern": p.get("pattern"),
                                     "target": p.get("parameter"), "claim": role_name(p.get("claim")) if p.get("claim") else None,
                                     "about": p.get("about")})
        if outs:
            self.rel.update_from_structured_speeches(outs)
            self.info.current_turn = turn
            self.info.update_from_structured_speeches(outs)
        return outs

    def matrix(self):
        m = self.rel.relationship_matrix
        return {a: {b: round(m.get(a, {}).get(b, 0.0), 2) for b in self.names if b != a} for a in self.names}

    def claims(self):
        it = self.info
        return {p: _dedupe([role_name(it.role_index_map.get(i)) for i in idxs])
                for p, idxs in it.player_role_claims.items()}

    def contradictions(self):
        it = self.info
        out, seen = [], set()
        for c in list(it.contradictions) + list(getattr(it, "role_collisions", [])):
            kind = c.get("type", "")
            if "COLLISION" in kind or c.get("claimers"):
                text = t("cx.collision", role=role_name(c.get('role')), names=", ".join(c.get('claimers', [])))
            elif "INVESTIGATION" in kind or c.get("investigator"):
                text = t("cx.investigation", who=c.get('investigator'), result=role_name(c.get('investigation_result')),
                         target=c.get('target_player'), claim=role_name(c.get('claimed_role')))
            else:
                text = t("cx.flip", who=c.get('player'), roles=" → ".join(role_name(r) for r in (c.get('conflicting_roles') or c.get('claim_sequence') or [])))
            if text not in seen:
                seen.add(text)
                out.append({"type": kind, "text": text})
        return out

    def sensor_block(self, me):
        """NPC 프롬프트용 요약"""
        m = self.matrix()
        lines = [t("sensor.title_board")]
        for a in self.names:
            row = ", ".join(f"{b}{v:+.1f}" for b, v in m[a].items() if v)
            if row:
                lines.append(f"{a}{t('me_mark') if a == me else ''} → {row}")
        if not claims_on():
            return "\n".join(lines)
        claims = self.claims()
        if claims:
            lines.append(t("sensor.claims") + ", ".join(f"{p}={'/'.join(r)}" for p, r in claims.items()))
        cons = self.contradictions()
        if cons:
            lines.append(t("sensor.contra") + " | ".join(c["text"] for c in cons))
        return "\n".join(lines)

    def emit(self, players):
        ours = [p for p in players if getattr(p, "our_npc", None)]
        state = {
            "names": self.names,
            "alive": {p.player_name: bool(p.alive) for p in players},
            "npc": [{"name": p.player_name, "role": p.role.value, "alive": bool(p.alive)} for p in ours],
            "matrix": self.matrix(),
            "claims": self.claims(),
            "contradictions": self.contradictions(),
            "recent": self.log[-8:],
        }
        print("[board] " + json.dumps(state, ensure_ascii=False), flush=True)
