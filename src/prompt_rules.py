"""
플레이어 규칙을 prompts/rules_<ko|en>.json 에서 읽고 고친다. (Player rules per language.)
규칙은 코드가 아니라 데이터라서, 판정 뒤 '프롬프트 개선 제안'을 그대로 적용할 수 있다.
"""
import json
import os
import time

from i18n import prompt_path, t

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY_PATH = os.path.join(ROOT, "prompts", "rules_history.jsonl")

SECTIONS = ["common", "night", "day", "format", "confirm", "police", "doctor", "mafia", "villager"]


def label(section, lang=None):
    return t("section." + section, lang)
ROLE_SECTION = {"Police": "police", "Doctor": "doctor", "Mafia": "mafia", "Villager": "villager"}


def load(lang=None):
    with open(prompt_path("rules", "json", lang), encoding="utf-8") as f:
        data = json.load(f)
    return {k: list(data.get(k, [])) for k in SECTIONS} | {"_about": data.get("_about", data.get("_설명", ""))}


def _save(data, lang=None):
    path = prompt_path("rules", "json", lang)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def build(me, role_value, is_night, done=None, lang=None):
    """플레이어 프롬프트 끝에 붙일 규칙 글"""
    r = load(lang)
    lines = list(r["common"])
    for line in r.get(ROLE_SECTION.get(role_value, ""), []):
        if "{done}" in line and not done:
            continue
        lines.append(line)
    lines += r["night"] if is_night else r["day"]
    lines += r["format"]
    out = []
    for line in lines:
        out.append(line.replace("{me}", me).replace("{done}", done or ""))
    return "\n\n" + "\n".join(out)


def confirm_rules(lang=None):
    return "\n".join(load(lang)["confirm"])


def as_text(lang=None):
    """판정 모델에게 보여 줄 현재 규칙 (섹션별)"""
    r = load(lang)
    parts = []
    for key in SECTIONS:
        rules = r.get(key, [])
        body = "\n".join(f"  - {x.strip().lstrip('- ').strip()}" for x in rules) or f"  ({t('none', lang)})"
        parts.append(f"[{key}] {label(key, lang)}\n{body}")
    return "\n".join(parts)


def apply(section, change, rule=None, replaces=None, note="", lang=None):
    """change: add | replace | remove. 성공하면 바뀐 섹션을 돌려준다."""
    if section not in SECTIONS:
        raise ValueError(t("err.no_section", lang))
    data = load(lang)
    rules = data[section]
    norm = lambda s: (s or "").strip().lstrip("- ").strip()
    idx = next((i for i, x in enumerate(rules) if norm(x) == norm(replaces)), None) if replaces else None
    if change == "add":
        if any(norm(x) == norm(rule) for x in rules):
            raise ValueError(t("err.rule_exists", lang))
        rules.append(rule if rule.startswith(("-", "[", " ")) else "- " + rule)
    elif change == "replace":
        if idx is None:
            raise ValueError(t("err.no_old_rule", lang))
        rules[idx] = rule if rule.startswith(("-", "[", " ")) else "- " + rule
    elif change == "remove":
        if idx is None:
            raise ValueError(t("err.no_old_rule", lang))
        rules.pop(idx)
    else:
        raise ValueError("change: add | replace | remove")
    data[section] = rules
    _save(data, lang)
    with open(HISTORY_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "lang": lang or "", "section": section, "change": change,
                            "rule": rule, "replaces": replaces, "note": note}, ensure_ascii=False) + "\n")
    return rules
