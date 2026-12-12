"""개선 루프 한 단계: 끝난 판의 요약을 읽고 지표를 남기고, 제안된 규칙을 적용한다.
사용: python tools/loop_step.py <run_id> <iteration>"""
import json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import prompt_rules

MAX_RULES = 22  # 규칙이 너무 늘면 작은 모델이 못 지키므로 추가는 여기까지

run_id, it = sys.argv[1], int(sys.argv[2])
NO_APPLY = "--no-apply" in sys.argv
d = json.load(open(os.path.join(ROOT, "runs", run_id + ".json"), encoding="utf-8"))
log = open(os.path.join(ROOT, "runs", run_id + ".txt"), encoding="utf-8", errors="replace").read()
j = d.get("judge") or {}
issues = j.get("issues") or []
by_type = {}
for x in issues:
    by_type[x["type"]] = by_type.get(x["type"], 0) + 1
metrics = {
    "iter": it, "run": run_id, "model": d.get("model"), "winner": d.get("winner"), "rounds": d.get("rounds"),
    "issues": len(issues), "by_type": by_type,
    "bad": sum(1 for p in j.get("players", []) if p.get("rating") == "BAD"),
    "invalid_votes": len(re.findall(r"failed to cast a valid vote", log)),
    "invalid_actions": len(re.findall(r"Invalid action from", log)),
    "self_target": len(re.findall(r"자기 자신 (?:투표|대상 행동) 무효|(?:vote for self|action on self) is invalid", log)),
    "vote_repaired": len(re.findall(r"(?:투표 줄이 없어|줄을 못 읽어) 발언 기준으로 다시 받음|picked again from the speech", log)),
    "tokens": d.get("game_usage"), "judge_error": j.get("error"),
}
applied, skipped = [], []
sug = d.get("suggestions") or {}
LANG = d.get("language", "Korean")   # 그 판의 언어 규칙 파일을 고친다
total = sum(len(v) for k, v in prompt_rules.load(LANG).items() if k in prompt_rules.SECTIONS)
for g in ([] if NO_APPLY else sug.get("suggestions", [])):
    if g["change"] == "add" and total >= MAX_RULES:
        skipped.append((g["rule"], "규칙 수 상한")); continue
    try:
        prompt_rules.apply(g["section"], g["change"], g.get("rule"), g.get("replaces"), note=f"loop {it}: {g.get('why','')}", lang=LANG)
        applied.append({"section": g["section"], "change": g["change"], "rule": g.get("rule"), "replaces": g.get("replaces"), "why": g.get("why")})
        total += 1 if g["change"] == "add" else (-1 if g["change"] == "remove" else 0)
    except Exception as e:
        skipped.append((g.get("rule"), str(e)))
ours = {p["name"] for p in d.get("players", []) if p.get("ours")}
roles = {p["name"]: p["role"] for p in d.get("players", [])}
metrics["ours"] = [{"name": p["name"], "role": roles.get(p["name"]), "rating": p["rating"],
                    "issues": sum(1 for x in issues if x["player"] == p["name"]), "reason": p["reason"]}
                   for p in j.get("players", []) if p["name"] in ours]
metrics["mode"] = "eval" if NO_APPLY else "loop"
metrics["applied"] = applied
metrics["skipped"] = skipped
metrics["not_fixable"] = sug.get("not_fixable", [])
metrics["sugg_error"] = sug.get("error")
with open(os.path.join(ROOT, "prompts", "loop_log.jsonl"), "a", encoding="utf-8") as f:
    f.write(json.dumps(metrics, ensure_ascii=False) + "\n")
print("★", metrics["ours"])
print(json.dumps({k: metrics[k] for k in ("iter","winner","rounds","issues","by_type","bad","invalid_votes","invalid_actions","self_target","vote_repaired","judge_error","sugg_error")}, ensure_ascii=False))
for a in applied: print(" +", a["section"], a["change"], "|", a["rule"], "| 기존:", a["replaces"])
for s in skipped: print(" x", s)
for x in issues: print("  issue", x["type"], x["player"], "|", x["evidence"][:60], "|", x["why"][:70])
