# LLM 마피아 NPC

[English](README.md) · **한국어**

LLM 에이전트들이 하는 마피아 게임과, NPC 하나가 자기 역할을 더 잘 하게 만드는 실험입니다. 긴 채팅 기록을 통째로 맡기지 않고, 누가 누구를 공격했는지·누가 어떤 역할을 주장했는지·무엇이 모순인지를 시스템이 구조화해서 관리하고 NPC에게 넘겨줍니다.

[![데모: 8인, 마피아 둘 다 메모하는 NPC](docs/demo/preview.gif)](docs/demo/demo.mp4)

*데모: 8인 (시민 편 6 : 마피아 2), 마피아 둘 다 ★ NPC, gpt-6-luna, 영어. [전체 영상](docs/demo/demo.mp4) (3분 26초, 2배속).*

게임은 **한국어와 영어**로 돌릴 수 있습니다 (화면의 언어 토글, 또는 `.env`의 `GAME_LANGUAGE`).

> **[guzus/llm-mafia-game](https://github.com/guzus/llm-mafia-game)을 바탕으로 했습니다.** 게임 엔진(역할, 밤·낮 진행, 투표, 프롬프트 템플릿)은 원본 프로젝트의 것이고, 이 저장소는 그 포크입니다. 원본 설명은 [`docs/UPSTREAM_README.md`](docs/UPSTREAM_README.md)에 남겨 두었습니다. 아래 [직접 만든 것](#직접-만든-것)이 이 포크에서 새로 만든 부분입니다.

- 캡스톤디자인1(2025.03–06, 1인)에서 기획, 2026년 12월 AI 코딩 도구를 활용해 구현·실험

## 문제

비용 때문에 작은 모델(처음엔 gpt-4o-mini)을 쓰면, 채팅 기록을 통째로 넣었을 때 NPC가 역할대로 플레이하지 못했습니다.

- 마피아가 마피아로 의심받는 사람을 밤에 제거 → 시민처럼 판단
- 의사가 "Frankie가 마피아일 수도"라며 자기 자신을 남처럼 의심
- 남의 말을 잘못 인용하고, 방금 공격한 사람과 다른 사람에게 투표

## 아이디어

[Ghost in the Minecraft (Zhu et al., 2023)](https://arxiv.org/abs/2305.17144)는 LLM이 정해 둔 행동 목록에서 골라 계획하게 했습니다. 이 구조를 발언에 옮겨, 모든 발언을 몇 가지 발언 패턴으로 분류하고 게임 상황은 모델이 아니라 시스템이 관리합니다.

```
발언 ─▶ [LLM] 분류 ─▶ [코드] 판 갱신 ─▶ [코드] 정치 전략 계산 ─▶ [LLM] NPC 발언
        발언자 → 대상     관계 행렬         내 편, 나를 공격하는 사람,
        + 패턴           역할 주장          여론 표적
                         모순
```

예: `Alex: "Bailey 수상해, 투표하자"` → `Alex:ATTACK(Bailey), VOTE_PROPOSE(Bailey)`

**발언 패턴 (9가지):** ATTACK 공격 · DEFEND 옹호 · QUESTION 질문 · QUESTION_ROLE 직업 질문 · REVEAL 정보 공개 · VOTE_PROPOSE 투표 유도 · ALLIANCE 동맹 · ANALYSIS 분석 · NEUTRAL 중립

**우호도 가중치:** ALLIANCE +2.0 · DEFEND +1.0 · ATTACK −1.0 · VOTE_PROPOSE −1.5

**모순 감지 (규칙):** 역할 주장 번복, 같은 고유 역할을 두 명이 주장, 경찰 조사 결과와 주장이 어긋남

## 직접 만든 것

| 부분 | 파일 | 하는 일 |
|---|---|---|
| 실시간 판 | `src/board.py`, `src/sensors.py` | 낮 발언마다 한 번 분류(structured output, JSON Schema strict: 패턴 이름과 대상은 enum)하고, 관계 행렬·역할 주장·모순을 게임 내내 누적 |
| 직접 만든 NPC (★) | `src/our_llm_npc.py` | 전체 기록과 판, 그리고 관계 행렬로 계산한 정치 전략(내 편, 나를 공격하는 사람, 여론 표적, 설득할 사람)을 받음. 마피아일 때는 판을 이끌지 않고 생긴 흐름에 얹는 "묻어가기"도 가능 |
| 데이터로 둔 규칙 | `src/prompt_rules.py`, `prompts/rules_ko.json`, `prompts/rules_en.json` | 플레이어 규칙을 언어별 JSON으로 관리, 변경 이력 기록 |
| 판정기 | `src/judge.py` | 게임이 끝나면 큰 모델이 타임라인을 읽고 플레이어별 평가와 문제 장면을 유형별(자기 인식, 역할 전략, 말·행동 불일치, 정보 누설, 발언 모순, 형식)로 structured output으로 냄 |
| 규칙 개선 제안 | `src/judge.py`, `tools/loop_step.py` | 판정된 실수로 일반 규칙 수정안을 냄(플레이어 이름·특정 대사 금지, 코드에서도 한 번 더 거름). 버튼 하나로 적용 |
| structured 대체 경로 | `src/player.py`, `src/game.py` | 투표·밤 행동 줄을 못 읽으면 enum 스키마로 대상을 다시 받음. 확인 투표는 `{reason, decision}`으로 받음 |
| 두 가지 연결 방식 | `src/openai_client.py`, `src/chatgpt_auth.py` | OpenAI API 키, 또는 [Sign in with ChatGPT](https://developers.openai.com/siwc/token-sharing-open-source) (OAuth PKCE → Responses API, 스트리밍, 속도 제한 시 재시도) |
| 웹 화면 | `app.py` | 플레이어별 색과 행동이 보이는 진행 화면, 옆 패널의 관계 행렬, 경기 종료 배너, 판정 결과, 토큰 사용량, 중단 버튼, 실험용 일괄 실행 |
| 한국어 / 영어 | `src/i18n.py`, `locales/text.json` | 게임이 보여 주거나 모델에게 보내는 모든 문구를 `ko`·`en` 두 열의 표 하나로 관리 |

## 실험

승률은 모두 마피아 쪽 승률입니다. p값은 양측 Fisher 정확 검정입니다.

**프롬프트로 고치기 vs 모델 바꾸기** (5인, 판정 켬, 판마다 판정기의 제안으로 규칙 수정)

| 모델 | 판 수 | 판당 실수 | 잘못 인용 | 말·투표 불일치 |
|---|---|---|---|---|
| gpt-4o-mini | 10 | 약 3.0 | 8 | 7 |
| gpt-6-luna | 10 | 2.1 | 3 | 2 |

판마다 규칙을 고쳐도 gpt-4o-mini는 거의 그대로였고, 모델을 바꾼 효과가 더 컸습니다.

**직접 만든 NPC가 마피아일 때 더 이기는가?** (gpt-6-luna)

| 조건 | 직접 만든 NPC 마피아 | 일반 마피아 | p |
|---|---|---|---|
| 5인 (시민4 : 마피아1), API, 조건별 60판 | 9/60 (15%) | 27/60 (45%) | 0.0006 |
| 같은 조건, 일반 마피아에 정치 전략 프롬프트만 (판 없음) | — | 21/60 (35%) | — |
| 5인, 모든 참가자에게 같은 역할 전략 + ★에만 묻어가기 전략, 20판씩 | 6/20 (30%) | 12/20 (60%) | 0.11 |
| 8인 (6 : 2), 마피아 한 명만 ★, 40판씩 | 23/40 (58%) | 19/40 (48%) | 0.50 |
| 8인 (6 : 2), 마피아 둘 다 ★, 60판씩 | 38/60 (63%) | 29/60 (48%) | 0.14 |

- 10판쯤에서는 직접 만든 NPC가 나아 보였지만, 60판에서는 5인판에서 확실히 낮았습니다.
- 8인판에서는 방향이 바뀌었지만 차이는 유의하지 않습니다.
- 정리: NPC가 "더 잘하는지"는 판 수와 인원 구성에 따라 결론이 달라졌습니다. 일관성과 승패를 따로 재고 충분히 반복해야 합니다.

**실험 중 있었던 문제:** `run_game.py`가 `src/`를 `sys.path` 맨 뒤에 넣어서, 실시간 분류기가 역할 주장을 뽑지 않는 예전 루트 `sensors/` 패키지에서 불려 왔습니다. 그래서 위 실험 내내 NPC가 받은 판의 역할 주장·모순은 항상 비어 있었고, 관계 행렬만 작동했습니다. 시민 주장이 하나라도 나오면 역할 충돌 검사가 오류로 멈추는 버그도 있어서 모순이 기록되지 않았습니다. 지금은 둘 다 고쳐서 `src/sensors.py`를 쓰고, 역할 주장과 세 가지 모순이 모두 기록되며, `NPC_CLAIMS=off`로 이 정보를 NPC에게 주지 않게 꺼서 비교할 수 있습니다. 위 결과는 고친 뒤로 다시 돌리지 않았습니다.

## 실행

```bash
pip install -r requirements.txt
cp .env.example .env        # 아래 둘 중 하나 준비
python app.py               # 브라우저 화면 http://127.0.0.1:5000 (Windows: gamestart.bat)
python run_game.py          # 터미널에서 한 판
```

| | API 키 (`api`) | ChatGPT 로그인 (`chatgpt`) |
|---|---|---|
| 준비 | `.env`에 `OPENAI_API_KEY` | 화면의 **ChatGPT 로그인** (또는 `python src/chatgpt_auth.py login`) |
| 비용 | 사용량 과금 | ChatGPT 요금제 사용량에서 차감 |
| 모델 | `OPENAI_MODEL` | `CHATGPT_MODEL` (비우면 계정의 첫 모델) |

웹 화면의 ⚙ 패널에서 인원, 마피아 수, 의사·경찰 여부와 내 NPC로 쓸 자리(역할 아이콘을 눌러 선택)를 정할 수 있습니다. `.env`의 주요 설정: `GAME_LANGUAGE` (Korean | English), `PLAYERS_PER_GAME`, `MAFIA_COUNT`, `USE_OUR_LLM_NPC`, `OUR_LLM_NPC_ROLE` (예: Mafia), `NPC_CLAIMS` (on | off: NPC에게 역할 주장·모순을 줄지), `JUDGE_OFF` (승패만 보는 대량 실험이면 true)

ChatGPT 로그인 토큰은 저장소 밖 `~/.config/llm-mafia-npc/`에 보관됩니다. `.env`는 절대 커밋하지 마세요.

## 한계

- 판정기도 LLM이라, 판정 결과를 사람 라벨과 대조해 검증하지는 못했습니다.
- 승률은 인원 구성과 판 수에 크게 흔들렸고, 위 비교 대부분은 유의하지 않습니다.
- 작은 모델은 여전히 형식을 어길 때가 있고, structured 대체 경로가 일부를 가려 줍니다.
- 원래 설계의 전략 Planner는 일부만 만들었습니다(정치 전략은 규칙 기반).
