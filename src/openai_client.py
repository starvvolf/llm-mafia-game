"""
LLM 호출 모듈. 백엔드 두 가지를 지원한다.

- api     : OpenAI API 키 (.env의 OPENAI_API_KEY). 사용량만큼 과금.
- chatgpt : Sign in with ChatGPT. 로그인한 계정의 ChatGPT 요금제 사용량으로
            Responses API를 호출한다 (src/chatgpt_auth.py).

선택은 환경변수 LLM_BACKEND (기본 api).
schema를 주면 두 백엔드 모두 JSON Schema를 강제한 응답(JSON 문자열)을 돌려준다.
"""

import json
import os
import random

import config
from logger import GameLogger

model_logger = GameLogger(log_to_file=True)

ERROR_TEXT = "ERROR: Could not get response"

# 이 프로세스에서 실제로 쓴 토큰 (API 응답의 usage 기준)
USAGE = {"calls": 0, "input": 0, "output": 0}


def _add_usage(inp, out):
    USAGE["calls"] += 1
    USAGE["input"] += int(inp or 0)
    USAGE["output"] += int(out or 0)
    print(f"[tokens] {int(inp or 0)} {int(out or 0)}", flush=True)


def backend():
    return os.getenv("LLM_BACKEND", "api").strip().lower()


# ---------------------------------------------------------------- API 키
_client = None
_NO_EFFORT = {}


def _api_client():
    global _client
    if _client is None:
        import openai
        _client = openai.OpenAI(api_key=config.OPENAI_API_KEY)
    return _client


def _api_response(api_model_name, prompt, schema, schema_name, timeout, effort=None):
    params = {
        "model": api_model_name,
        "messages": [{"role": "user", "content": prompt}],
        "timeout": timeout,
    }
    reasoning = any(k in api_model_name for k in ("o1", "o3", "o4", "gpt-5", "gpt-6"))
    if reasoning:
        # 추론 모델은 생각 토큰도 출력 한도에 들어가서, 한도를 넉넉히 잡고 생각 정도를 낮춘다
        params["max_completion_tokens"] = max(config.MAX_OUTPUT_TOKENS, 4000)
        effort = (effort or os.getenv("OPENAI_REASONING_EFFORT", "low")).strip()
        for e in ([effort, "low"] if effort in ("none", "minimal") else [effort]):
            if e and not _NO_EFFORT.get((api_model_name, e)):
                params["reasoning_effort"] = e
                break
    else:
        params["max_tokens"] = config.MAX_OUTPUT_TOKENS
    if schema is not None:
        params["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        }
    try:
        response = _api_client().chat.completions.create(**params)
    except Exception as e:
        if "reasoning_effort" in params and "reasoning" in str(e).lower():
            _NO_EFFORT[(api_model_name, params["reasoning_effort"])] = True   # 이 모델이 이 값을 안 받으면 한 단계 위로, 그래도 안 되면 빼고
            print(f"[reasoning] {api_model_name} doesn't take effort={params['reasoning_effort']}", flush=True)
            if params["reasoning_effort"] in ("none", "minimal") and not _NO_EFFORT.get((api_model_name, "low")):
                params["reasoning_effort"] = "low"
                try:
                    response = _api_client().chat.completions.create(**params)
                except Exception as e2:
                    if "reasoning" not in str(e2).lower():
                        raise
                    _NO_EFFORT[(api_model_name, "low")] = True
                    params.pop("reasoning_effort")
                    response = _api_client().chat.completions.create(**params)
            else:
                params.pop("reasoning_effort")
                response = _api_client().chat.completions.create(**params)
        else:
            raise
    u = getattr(response, "usage", None)
    if u is not None:
        _add_usage(getattr(u, "prompt_tokens", 0), getattr(u, "completion_tokens", 0))
    msg = response.choices[0].message
    if getattr(msg, "refusal", None):
        raise RuntimeError(f"refusal: {msg.refusal}")
    return msg.content


# ------------------------------------------------------------------ 공통
def get_llm_response(model_name, prompt, schema=None, schema_name="output", backend_override=None, chatgpt_model=None, effort=None):
    """
    model_name: "openai/gpt-4o-mini" 형식 (chatgpt 백엔드는 CHATGPT_MODEL 또는 계정의 첫 모델)
    schema: JSON Schema(dict). 주면 JSON 문자열을 돌려준다.
    실패하면 "ERROR: Could not get response"를 돌려준다.
    """
    model_cfg = config.MODEL_CONFIGS.get(model_name, {})
    timeout = model_cfg.get("timeout", config.API_TIMEOUT)
    api_model_name = model_name.split("/", 1)[1] if model_name.startswith("openai/") else model_name
    which = backend_override or backend()
    try:
        if which == "chatgpt":
            import chatgpt_auth
            model = chatgpt_model or os.getenv("CHATGPT_MODEL", "").strip() or None
            if effort is None and schema is not None and schema_name not in ("game_judgment", "prompt_fixes", "confirm"):
                effort = os.getenv("ANALYSIS_REASONING_EFFORT", "minimal")
            import time as _t
            for wait in (0, 3, 8, 15, 30, 45):   # 요금제 속도 제한(429)은 잠깐 쉬었다 다시
                if wait:
                    _t.sleep(wait + random.random() * 2)
                try:
                    text = chatgpt_auth.respond(prompt, schema, schema_name, model=model, timeout=max(timeout, 120), effort=effort)
                    break
                except Exception as e:
                    msg = str(e).lower()
                    if not any(k in msg for k in ("429", "rate", "503", "502", "upstream", "overloaded", "timeout")):
                        raise
                    last = e
            else:
                raise last
            u = chatgpt_auth.last_usage or {}
            _add_usage(u.get("input_tokens", 0), u.get("output_tokens", 0))
            return text
        # 분류·형식 보정처럼 깊은 생각이 필요 없는 구조화 호출은 생각을 최소로 (속도)
        if effort is None and schema is not None and schema_name not in ("game_judgment", "prompt_fixes", "confirm"):
            effort = os.getenv("ANALYSIS_REASONING_EFFORT", "minimal")
        return _api_response(api_model_name, prompt, schema, schema_name, timeout, effort)
    except Exception as e:
        detail = f"{type(e).__name__} - {e}"
        try:
            if getattr(e, "response", None) is not None:
                detail += f", status {e.response.status_code}: {e.response.text}"
        except Exception:
            pass
        print(f"Error getting response ({which}, {model_name}): {detail}")
        model_logger.log_model_issue(model_name=api_model_name, issue_type="API_ERROR", details=detail)
        return ERROR_TEXT
