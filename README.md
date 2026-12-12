# LLM Mafia NPC

**English** · [한국어](README.ko.md)

A Mafia game played by LLM agents, and an experiment in making one NPC play its role better: the system tracks the conversation as structured data (who attacked whom, who claimed which role, what contradicts what) and hands it to the NPC, instead of leaving everything to one long chat log.

[![Demo: 8 players, both Mafia are note-taking NPCs](docs/demo/preview.gif)](docs/demo/demo.mp4)

*Demo: 8 players (6 town : 2 Mafia), both Mafia are ★ NPCs, gpt-6-luna, English. [Full video](docs/demo/demo.mp4) (3:26, 2× speed).*

The game runs in **Korean or English** (toggle in the web UI, or `GAME_LANGUAGE` in `.env`).

> **Based on [guzus/llm-mafia-game](https://github.com/guzus/llm-mafia-game).** The game engine (roles, night/day loop, voting, prompt templates) comes from that project; this repository is a fork of it. The original README is kept in [`docs/UPSTREAM_README.md`](docs/UPSTREAM_README.md). Everything listed under [What I built](#what-i-built) is new in this fork.

- Planned in Capstone Design 1 (Mar–Jun 2025, solo); implemented and tested in Dec 2026 with the help of an AI coding assistant.

## The problem

Small, cheap models (gpt-4o-mini at first) lost track of their role when given the whole chat log:

- a Mafia player killed someone the town suspected, as if it were a villager;
- a Doctor said "Frankie might be Mafia" about itself;
- players misquoted others and voted for someone other than the player they had just attacked.

## Idea

[Ghost in the Minecraft (Zhu et al., 2023)](https://arxiv.org/abs/2305.17144) let an LLM plan by choosing from a fixed list of actions. This project does the same for speech: every line is classified into a small set of speech patterns, and the system, not the model, keeps the game state.

```
speech ─▶ [LLM] classify ─▶ [code] update board ─▶ [code] politics plan ─▶ [LLM] NPC speaks
          speaker → target      relationship matrix     allies, threats,
          + pattern             role claims             crowd target
                                contradictions
```

Example: `Alex: "Bailey is sus, let's vote"` → `Alex:ATTACK(Bailey), VOTE_PROPOSE(Bailey)`

**Speech patterns (9):** ATTACK · DEFEND · QUESTION · QUESTION_ROLE · REVEAL · VOTE_PROPOSE · ALLIANCE · ANALYSIS · NEUTRAL

**Relationship weights:** ALLIANCE +2.0 · DEFEND +1.0 · ATTACK −1.0 · VOTE_PROPOSE −1.5

**Contradictions (rules):** a player changes their role claim; two players claim the same unique role; a Police result conflicts with someone's claim.

## What I built

| Part | Files | What it does |
|---|---|---|
| Live board | `src/board.py`, `src/sensors.py` | Classifies every day speech once (structured output, JSON Schema strict: pattern names and targets are enums), accumulates the relationship matrix, role claims and contradictions for the whole game |
| Custom NPC (★) | `src/our_llm_npc.py` | Gets the full log plus the board, and a "politics" plan computed from the matrix: allies, threats, the crowd's target, who to persuade. As Mafia it can play "quiet": ride the existing suspicion instead of leading |
| Rules as data | `src/prompt_rules.py`, `prompts/rules_ko.json`, `prompts/rules_en.json` | Player rules live in JSON per language, with a change history |
| Judge | `src/judge.py` | After each game a larger model reads the timeline and reports, as structured output, each player's rating and problem scenes by type (self-awareness, role strategy, say-do mismatch, info leak, contradiction, format) |
| Rule suggestions | `src/judge.py`, `tools/loop_step.py` | From the judged mistakes, suggests general rule edits (no player names, no game-specific lines; filtered in code too) that can be applied with one click |
| Structured fallbacks | `src/player.py`, `src/game.py` | When a vote or night action line can't be parsed, the target is asked again with an enum schema; confirmation votes return `{reason, decision}` |
| Two backends | `src/openai_client.py`, `src/chatgpt_auth.py` | OpenAI API key, or [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source) (OAuth PKCE → Responses API, streaming, retry on rate limits) |
| Web UI | `app.py` | Live game feed with player colors and actions, relationship matrix side panel, end banner, judge results, token use, stop button; batch runner for experiments |
| Korean / English | `src/i18n.py`, `locales/text.json` | Every text the game shows or sends to a model is in one table with `ko` and `en` columns |

## Experiments

All win rates are the Mafia side's win rate. p-values are two-sided Fisher exact tests.

**Fixing mistakes with prompts vs. changing the model** (5 players, judge on, rules updated from the judge's suggestions after each game)

| Model | Games | Mistakes per game | Misquotes | Say-do mismatches |
|---|---|---|---|---|
| gpt-4o-mini | 10 | about 3.0 | 8 | 7 |
| gpt-6-luna | 10 | 2.1 | 3 | 2 |

Editing rules every game barely moved gpt-4o-mini; switching the model did more.

**Does adding the ★ system make the Mafia win more?** (gpt-6-luna)

Both Mafia get the same strategy; only ★ (the custom NPC) also gets the system: speech classification, relationship matrix, contradiction checks, and the names it computes and puts into the strategy.

| # | Setup | Strategy (both) | ★ Mafia (strategy + system) | Plain Mafia (strategy only) | p |
|---|---|---|---|---|---|
| 1 | 5 players (4 town : 1 Mafia), 60 games each | politics | 9/60 (15%) | 21/60 (35%) | 0.019 |
| 2 | 5 players, 20 each | blend in | 6/20 (30%) | 12/20 (60%) | 0.11 |
| 3 | 8 players (6 : 2), one Mafia is ★, 40 each | blend in | 23/40 (58%) | 19/40 (48%) | 0.50 |
| 4 | 8 players (6 : 2), both Mafia are ★, 60 each | blend in | 38/60 (63%) | 29/60 (48%) | 0.14 |

- In 1 the plain Mafia got the politics strategy as text only; ★ got the same content with names computed by the system. Under the same setup, a plain Mafia with rules only and no strategy won 27/60 (45%) (p=0.0006 against ★).
- In 2–4 "blend in" is the role strategy every player gets (`prompts/strategy_en.json`: don't stand out, pile onto suspicion that already exists); ★ also gets a blend-in plan computed by the system.
- In 5-player games, adding the system to the politics strategy lost significantly more. Hypothesis (not verified): the computed attack/defend plans made ★ stand out and draw suspicion. So from 2 on, both sides blend in.
- In 8-player games ★ was ahead, but not significantly.
- Limits: setup, strategy, game count and code version change together between rows, so rows can't be compared with each other; compare only ★ vs plain within a row. The ★ system is several parts bundled together, and which part made a difference was not separated.

**Known issue during these runs:** `run_game.py` put `src/` at the end of `sys.path`, so the live classifier came from the older root `sensors/` package, which does not extract role claims. Role claims and contradictions were therefore always empty in the NPC's board during the experiments above; only the relationship matrix worked. A second bug (any villager claim crashed the collision check) also kept contradictions from being recorded. Both are fixed now: `src/sensors.py` is used, role claims and all three contradiction types are recorded, and `NPC_CLAIMS=off` turns this information off for the NPC so it can be compared. The results above have not been re-run with the fix.

## Run

```bash
pip install -r requirements.txt
cp .env.example .env        # pick one backend below
python app.py               # web UI at http://127.0.0.1:5000 (Windows: gamestart.bat)
python run_game.py          # one game in the terminal
```

| | API key (`api`) | ChatGPT login (`chatgpt`) |
|---|---|---|
| Setup | `OPENAI_API_KEY` in `.env` | **Sign in with ChatGPT** in the UI (or `python src/chatgpt_auth.py login`) |
| Cost | pay per use | counts against your ChatGPT plan |
| Model | `OPENAI_MODEL` | `CHATGPT_MODEL` (empty = first available) |

In the web UI, the ⚙ panel sets the table (players, Mafia, Doctor/Police) and which seats are your NPC (tap a role icon). Useful settings in `.env`: `GAME_LANGUAGE` (Korean | English), `PLAYERS_PER_GAME`, `MAFIA_COUNT`, `USE_OUR_LLM_NPC`, `OUR_LLM_NPC_ROLE` (e.g. Mafia), `NPC_CLAIMS` (on | off: give the NPC role claims and contradictions or not), `JUDGE_OFF` (true for win/loss-only batches).

ChatGPT login tokens are stored outside the repository in `~/.config/llm-mafia-npc/`. Never commit `.env`.

## Limitations

- The judge is itself an LLM; its labels were not checked against human labels.
- Win rates depend heavily on table size and on how many games are run; most comparisons above are not significant.
- Small models still break format sometimes; the structured fallbacks hide some of it.
- The strategy planner from the original design was only partly built (the politics plan is rule-based).
