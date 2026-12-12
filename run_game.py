#!/usr/bin/env python3
"""게임 한 판을 끝날 때까지 돌린다. --json 경로를 주면 요약을 JSON으로 저장한다."""
import argparse
import json
import os
import sys

# src를 맨 앞에: 루트의 옛 sensors/ 패키지가 아니라 src/sensors.py(구조화 분류기)를 쓰게
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

import config
from game import MafiaGame
from logger import GameLogger
from token_tracker import TokenTracker
from judge import judge_game, as_text, suggest_fixes
import openai_client
import i18n
from i18n import t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", help="요약을 저장할 JSON 경로")
    args = ap.parse_args()

    lang = i18n.name(getattr(config, "LANGUAGE", "Korean"))   # Korean | English
    os.environ["GAME_LANGUAGE"] = lang                          # 판정·센서도 같은 언어로
    game = MafiaGame(language=lang)
    game.logger = GameLogger()
    game.token_tracker = TokenTracker()

    # 게임 끝의 평가를 큰 모델의 구조화 판정으로 바꾼다 (judge.py)
    captured = {}

    def capture_eval(timeline, winner):
        captured["timeline"] = timeline
        roster = [{"name": p.player_name, "role": p.role.value} for p in game.players]
        print(f"[game_end] {winner}", flush=True)   # 판정 전에 화면에 '경기 종료'
        captured["game_usage"] = dict(openai_client.USAGE)
        if os.getenv("JUDGE_OFF", "false").lower() == "true":   # 승패만 보는 대량 실험
            captured["judge_usage"] = {"calls": 0, "input": 0, "output": 0}
            captured["evaluation"] = ""
            return ""
        print("\n" + t("log.judging"), flush=True)
        captured["judge"] = judge_game(timeline, winner, roster)
        try:
            captured["suggestions"] = suggest_fixes(captured["judge"], roster)
        except Exception as e:
            captured["suggestions"] = {"error": str(e)}
        after = openai_client.USAGE
        captured["judge_usage"] = {k: after[k] - captured["game_usage"][k] for k in after}
        captured["evaluation"] = as_text(captured["judge"])
        return captured["evaluation"]

    game.evaluate_game_with_gpt4o = capture_eval

    result = game.run_game()
    winner = result[0]

    players = []
    for pl in game.players:
        players.append({
            "name": pl.player_name,
            "role": pl.role.value,
            "alive": bool(pl.alive),
            "ours": bool(getattr(pl, "our_npc", None)),
        })

    usage = {}
    try:
        usage = game.token_tracker.get_total_usage()
    except Exception:
        pass

    game_usage = captured.get("game_usage") or dict(openai_client.USAGE)
    if openai_client.backend() == "api":
        # 1K 토큰당 USD (src/token_tracker.py와 같은 표). 표에 없는 모델은 비용 생략
        prices = {"gpt-4o-mini": (0.00015, 0.0006), "gpt-4o": (0.005, 0.015), "gpt-6-luna": (0.0001, 0.0005)}
        key = config.MODELS[0].replace("openai/", "") if getattr(config, "MODELS", None) else ""
        if key in prices:
            pin, pout = prices[key]
            game_usage["cost_usd"] = round(game_usage["input"] / 1000 * pin + game_usage["output"] / 1000 * pout, 4)

    summary = {
        "winner": winner,
        "language": lang,
        "rounds": game.round_number,
        "model": config.MODELS[0] if getattr(config, "MODELS", None) else "",
        "players": players,
        "timeline": captured.get("timeline", ""),
        "evaluation": captured.get("evaluation", ""),
        "judge": captured.get("judge"),
        "tag": os.getenv("BATCH_TAG", ""),
        "overrides": os.getenv("MAFIA_OVERRIDES", ""),
        "suggestions": captured.get("suggestions"),
        "backend": openai_client.backend(),
        "game_usage": game_usage,
        "judge_usage": captured.get("judge_usage"),
        "usage": usage,
    }

    print("\n" + "=" * 60)
    print(t("end.line", winner=winner, n=game.round_number))
    for p in players:
        print(f"  {p['name']:8s} {p['role']:9s} {t('alive') if p['alive'] else t('dead')}  {t('ours') if p['ours'] else ''}")

    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
