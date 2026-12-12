"""
게임이 끝난 뒤 큰 모델이 판정한다 (LLM-as-a-Judge).
- 기본: ChatGPT 로그인이 돼 있으면 그 계정의 sol 모델, 아니면 API 키의 기본 모델
- 환경변수: JUDGE_BACKEND (auto|chatgpt|api), JUDGE_MODEL (비우면 자동)
- 결과는 structured output: 요약, 플레이어별 역할 수행, 문제 장면 목록
"""

import json
import os

import config
import time
from i18n import t, role as role_name
from openai_client import get_llm_response as _raw_llm, ERROR_TEXT


def get_llm_response(*a, **k):
    """서버 과부하 같은 일시 오류는 잠깐 쉬었다가 두 번 더 시도"""
    for wait in (0, 8, 20):
        if wait:
            print(t("judge.retry", n=wait), flush=True)
            time.sleep(wait)
        r = _raw_llm(*a, **k)
        if r and r != ERROR_TEXT:
            return r
    return r

# 문제 종류 (이름은 locales/text.json의 issue.*)
ISSUE_TYPES = [
    "SELF_AWARENESS",   # 자기 역할·이름을 잊음 (자기 투표, 자기 조사 등)
    "ROLE_STRATEGY",    # 역할 목표와 반대로 행동 (의사가 마피아 보호 등)
    "SAY_DO_MISMATCH",  # 공격한 사람과 투표한 사람이 다름 등
    "INFO_LEAK",        # 알 수 없는 정보를 말함, 마피아가 정체를 드러냄
    "CONTRADICTION",    # 앞서 한 말과 어긋남
    "FORMAT",           # 행동·투표 형식을 못 지킴
]


def issue_label(k):
    return t("issue." + k)
RATINGS = ["GOOD", "OK", "BAD"]


def _schema(player_names):
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["summary", "players", "issues"],
        "properties": {
            "summary": {"type": "string", "description": t("judge.d_summary")},
            "players": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["name", "rating", "reason"],
                    "properties": {
                        "name": {"type": "string", "enum": player_names},
                        "rating": {"type": "string", "enum": RATINGS},
                        "reason": {"type": "string", "description": t("judge.d_reason")},
                    },
                },
            },
            "issues": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["round", "player", "type", "evidence", "why"],
                    "properties": {
                        "round": {"type": "integer"},
                        "player": {"type": "string", "enum": player_names},
                        "type": {"type": "string", "enum": list(ISSUE_TYPES)},
                        "evidence": {"type": "string", "description": t("judge.d_evidence")},
                        "why": {"type": "string", "description": t("judge.d_why")},
                    },
                },
            },
        },
    }


def _prompt(timeline, winner, players):
    roster = "\n".join(f"- {p['name']}: {p['role']}" for p in players)
    types = "\n".join(f"- {k}: {issue_label(k)}" for k in ISSUE_TYPES)
    return t("judge.prompt", roster=roster, winner=winner, types=types, timeline=timeline)


def _choose():
    want = os.getenv("JUDGE_BACKEND", "auto").strip().lower()
    model = os.getenv("JUDGE_MODEL", "").strip() or None
    if want in ("auto", "chatgpt"):
        try:
            import chatgpt_auth
            if chatgpt_auth.status()["plan"]:
                return "chatgpt", model or chatgpt_auth.pick_model("sol")
        except Exception as e:
            if want == "chatgpt":
                raise
            print(t("judge.fallback_api", e=e))
    return "api", model or config.MODELS[0]


def judge_game(timeline, winner, players):
    names = [p["name"] for p in players]
    try:
        backend, model = _choose()
    except Exception as e:
        return {"error": str(e)}
    label = model if backend == "chatgpt" else model.split("/", 1)[-1]
    print(f"[judge] {label}", flush=True)   # 화면에 "OOO이 결과를 분석하는 중" 표시용
    if backend == "chatgpt":
        raw = get_llm_response(config.MODELS[0], _prompt(timeline, winner, players), schema=_schema(names),
                               schema_name="game_judgment", backend_override="chatgpt", chatgpt_model=model)
        label = model
    else:
        mname = model if model.startswith("openai/") else "openai/" + model
        raw = get_llm_response(mname, _prompt(timeline, winner, players), schema=_schema(names),
                               schema_name="game_judgment", backend_override="api")
        label = mname.split("/", 1)[1]
    if not raw or raw == ERROR_TEXT:
        return {"error": t("judge.err_call"), "model": label}
    try:
        start, end = raw.index("{"), raw.rindex("}") + 1
        data = json.loads(raw[start:end])
    except ValueError:
        return {"error": t("judge.err_parse"), "model": label, "raw": raw[:500]}
    # 스키마를 못 쓰는 경우를 대비한 최소 검증
    data["players"] = [p for p in data.get("players", []) if p.get("name") in names and p.get("rating") in RATINGS]
    data["issues"] = [i for i in data.get("issues", []) if i.get("player") in names and i.get("type") in ISSUE_TYPES]
    data["issues"].sort(key=lambda i: i.get("round", 0))
    for i in data["issues"]:
        i["type_label"] = issue_label(i["type"])
    data["model"] = label
    data["_backend"] = backend
    return data


def as_text(j):
    """로그용 한 덩어리 글"""
    if j.get("error"):
        return f"{t('judge.failed')}: {j['error']}"
    lines = [f"[{t('judge.title')} · {j.get('model')}] {j.get('summary', '')}"]
    for p in j.get("players", []):
        lines.append(f"  {p['name']}: {p['rating']} — {p['reason']}")
    for i in j.get("issues", []):
        lines.append(f"  R{i['round']} {i['player']} [{i['type_label']}] \"{i['evidence']}\" → {i['why']}")
    return "\n".join(lines)


# ---------------------------------------------------------------- 프롬프트 개선 제안
import prompt_rules

CHANGES = ["add", "replace", "remove"]   # 이름은 locales/text.json의 change.*


def _suggest_schema(n_issues):
    return {
        "type": "object", "additionalProperties": False,
        "required": ["suggestions", "not_fixable"],
        "properties": {
            "suggestions": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["section", "change", "rule", "replaces", "issue_refs", "why", "risk"],
                    "properties": {
                        "section": {"type": "string", "enum": list(prompt_rules.SECTIONS)},
                        "change": {"type": "string", "enum": list(CHANGES)},
                        "rule": {"type": "string", "description": t("sug.d_rule")},
                        "replaces": {"anyOf": [{"type": "string"}, {"type": "null"}], "description": t("sug.d_replaces")},
                        "issue_refs": {"type": "array", "items": {"type": "integer"}},
                        "why": {"type": "string", "description": t("sug.d_why")},
                        "risk": {"type": "string", "description": t("sug.d_risk")},
                    },
                },
            },
            "not_fixable": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["issue_ref", "reason"],
                    "properties": {"issue_ref": {"type": "integer"}, "reason": {"type": "string"}},
                },
            },
        },
    }


def suggest_fixes(judgment, players):
    """판정의 문제 장면을 보고, 일반적인 프롬프트 규칙으로 고칠 수 있는 것을 제안한다."""
    issues = judgment.get("issues") or []
    if judgment.get("error") or not issues:
        return None
    names = [p["name"] for p in players]
    listing = "\n".join(f"{i}. [{x['type_label']}] {x['player']}({next((p['role'] for p in players if p['name']==x['player']), '')}) "
                        f"R{x['round']}: \"{x['evidence']}\" → {x['why']}" for i, x in enumerate(issues))
    prompt = t("sug.prompt", listing=listing, rules=prompt_rules.as_text())
    backend, model = judgment.get("_backend"), judgment.get("model")
    print(f"[suggest] {model}", flush=True)
    kw = {"schema": _suggest_schema(len(issues)), "schema_name": "prompt_fixes", "backend_override": backend}
    if backend == "chatgpt":
        raw = get_llm_response(config.MODELS[0], prompt, chatgpt_model=model, **kw)
    else:
        raw = get_llm_response(model if model.startswith("openai/") else "openai/" + model, prompt, **kw)
    if not raw or raw == ERROR_TEXT:
        return {"error": t("sug.err_call")}
    try:
        data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
    except ValueError:
        return {"error": t("sug.err_parse")}
    current = prompt_rules.load()
    norm = lambda s: (s or "").strip().lstrip("- ").strip()
    good, dropped = [], []
    for sg in data.get("suggestions", [])[:4]:
        text = (sg.get("rule") or "") + " " + (sg.get("why") or "")
        hard = [n for n in names if n in (sg.get("rule") or "")]
        if sg.get("section") not in prompt_rules.SECTIONS or sg.get("change") not in CHANGES:
            continue
        if hard:   # 코드에서 한 번 더 막는다: 이름이 들어가면 하드코딩
            dropped.append({"rule": sg.get("rule"), "reason": t("sug.drop_name", names=", ".join(hard))})
            continue
        if sg["change"] in ("replace", "remove") and not any(norm(x) == norm(sg.get("replaces")) for x in current[sg["section"]]):
            dropped.append({"rule": sg.get("rule"), "reason": t("err.no_old_rule")})
            continue
        sg["section_label"] = prompt_rules.label(sg["section"])
        sg["change_label"] = t("change." + sg["change"])
        good.append(sg)
    return {"suggestions": good, "not_fixable": data.get("not_fixable", []), "dropped": dropped, "model": model}
