"""
Sign in with ChatGPT — ChatGPT 요금제 사용량으로 Responses API 호출 (오픈소스·로컬 앱용 공식 흐름)
문서: https://developers.openai.com/siwc/token-sharing-open-source

- 로그인: OAuth + PKCE, 콜백은 http://127.0.0.1:<port>/auth/callback
- 토큰은 ~/.config/llm-mafia-npc/chatgpt.json 에 보관 (git 밖, 0600)
- 호출: POST https://api.openai.com/v1/responses, store=false, stream=true

명령줄:  python src/chatgpt_auth.py login | status | logout
"""

import base64
import hashlib
import http.server
import json
import os
import secrets
import sys
import threading
import time
import urllib.parse
import uuid
import webbrowser

import requests

AUTH_URL = "https://auth.openai.com/api/accounts/authorize"
TOKEN_URL = "https://auth.openai.com/api/accounts/oauth/token"
DISCOVERY_URL = "https://auth.openai.com/.well-known/openid-configuration"
ISSUER = "https://auth.openai.com"
RESOURCE = "https://api.openai.com/v1"
SCOPE = "openid profile email offline_access resource.invoke chatgpt.tokens.use.direct"
PLAN_SCOPE = "chatgpt.tokens.use.direct"
APP_NAME = "LLM Mafia NPC"
CALLBACK_PATH = "/auth/callback"
DEFAULT_PORT = 1455

CRED_DIR = os.path.join(os.path.expanduser("~"), ".config", "llm-mafia-npc")
CRED_PATH = os.path.join(CRED_DIR, "chatgpt.json")
HOST_ID_PATH = os.path.join(CRED_DIR, "host_id")

_lock = threading.Lock()
_login = {"state": "idle", "error": None}   # idle | waiting | done | error
_model_cache = None
_schema_unsupported = False
_no_reasoning = {}
last_usage = None   # 마지막 호출의 usage (input_tokens, output_tokens)


# ------------------------------------------------------------------ 저장
def _write_private(path, text):
    os.makedirs(CRED_DIR, exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load():
    try:
        with open(CRED_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _save(cred):
    _write_private(CRED_PATH, json.dumps(cred, ensure_ascii=False, indent=1))


def _host_id():
    try:
        with open(HOST_ID_PATH, encoding="utf-8") as f:
            hid = f.read().strip()
            if hid:
                return hid
    except OSError:
        pass
    hid = f"urn:uuid:{uuid.uuid4()}"
    _write_private(HOST_ID_PATH, hid)
    return hid


def status():
    cred = load()
    plan = bool(cred and cred.get("access_token") and PLAN_SCOPE in cred.get("scope", "").split())
    return {
        "signed_in": bool(cred and cred.get("access_token")),
        "plan": plan,
        "email": (cred or {}).get("email"),
        "login": _login["state"],
        "error": _login["error"],
    }


# ------------------------------------------------------------------ ID 토큰 검증
def _verify_id_token(id_token, client_id, nonce):
    import jwt  # PyJWT
    disc = requests.get(DISCOVERY_URL, timeout=15).json()
    key = jwt.PyJWKClient(disc["jwks_uri"]).get_signing_key_from_jwt(id_token).key
    claims = jwt.decode(id_token, key, algorithms=["RS256", "ES256"],
                        audience=client_id, issuer=disc.get("issuer", ISSUER))
    if claims.get("nonce") != nonce:
        raise ValueError("nonce 불일치")
    return claims


# ------------------------------------------------------------------ 로그인
def _b64url(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def start_login(open_browser=True):
    """로컬 콜백 서버를 띄우고 인증 URL을 돌려준다."""
    if _login["state"] == "waiting":
        return _login.get("url")

    state, nonce = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
    verifier = _b64url(secrets.token_bytes(48))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    saved = load()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            if u.path != CALLBACK_PATH:
                self.send_response(404); self.end_headers(); return
            q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
            ok, msg = _finish(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            title = "로그인 완료" if ok else "로그인 실패"
            self.wfile.write(f"<meta charset=utf-8><body style='font:16px sans-serif;background:#000;color:#eee;padding:40px'>"
                             f"<h2>{title}</h2><p>{msg}</p><p>이 창은 닫아도 돼요.</p>".encode())
            threading.Thread(target=self.server.shutdown, daemon=True).start()

    try:
        server = http.server.HTTPServer(("127.0.0.1", DEFAULT_PORT), Handler)
    except OSError:
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)  # 포트가 바뀌어도 경로는 같게
    redirect_uri = f"http://127.0.0.1:{server.server_address[1]}{CALLBACK_PATH}"

    params = {
        "response_type": "code",
        "redirect_uri": redirect_uri,
        "scope": SCOPE,
        "resource": RESOURCE,
        "state": state,
        "nonce": nonce,
        "code_challenge_method": "S256",
        "code_challenge": challenge,
        "ext_agent_host_id": _host_id(),
    }
    if saved and saved.get("client_id"):
        params["client_id"] = saved["client_id"]
        if saved.get("email"):
            params["login_hint"] = saved["email"]
        if saved.get("id_token"):
            params["id_token_hint"] = saved["id_token"]
    else:
        params["client_id"] = "dynamic_agent_client"
        params["agent_name_hint"] = APP_NAME
    url = AUTH_URL + "?" + urllib.parse.urlencode(params)

    def _finish(q):
        try:
            if q.get("state") != state:
                raise ValueError("state 불일치")
            if q.get("error"):
                raise ValueError(q.get("error_description") or q["error"])
            client_id = q.get("client_id") or params["client_id"]
            if client_id == "dynamic_agent_client":
                raise ValueError("발급된 client_id가 콜백에 없습니다")
            r = requests.post(TOKEN_URL, data={
                "grant_type": "authorization_code", "client_id": client_id, "code": q["code"],
                "code_verifier": verifier, "redirect_uri": redirect_uri, "resource": RESOURCE,
            }, timeout=30)
            if r.status_code != 200:
                raise ValueError(f"토큰 교환 실패 {r.status_code}: {r.text[:200]}")
            tok = r.json()
            claims = _verify_id_token(tok["id_token"], client_id, nonce)
            cred = {
                "client_id": client_id,
                "ext_agent_host_id": params["ext_agent_host_id"],
                "access_token": tok["access_token"],
                "refresh_token": tok.get("refresh_token"),
                "id_token": tok["id_token"],
                "expires_at": time.time() + int(tok.get("expires_in", 3600)),
                "scope": tok.get("scope", ""),
                "sub": claims.get("sub"),
                "email": claims.get("email"),
            }
            _save(cred)
            if PLAN_SCOPE not in cred["scope"].split():
                _login.update(state="error", error="ChatGPT 요금제 사용 권한이 허용되지 않았어요")
                return False, _login["error"]
            _login.update(state="done", error=None)
            return True, f"{cred.get('email') or ''} 계정으로 연결됐어요."
        except Exception as e:
            _login.update(state="error", error=str(e))
            return False, str(e)

    _login.update(state="waiting", error=None, url=url)

    def serve():
        server.timeout = 1
        deadline = time.time() + 300
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        while t.is_alive() and time.time() < deadline:
            time.sleep(0.5)
        if t.is_alive():
            server.shutdown()
            if _login["state"] == "waiting":
                _login.update(state="error", error="시간 초과")
        server.server_close()

    threading.Thread(target=serve, daemon=True).start()
    if open_browser:
        webbrowser.open(url)
    return url


def logout():
    cred = load()
    if cred and cred.get("refresh_token"):
        try:
            disc = requests.get(DISCOVERY_URL, timeout=15).json()
            requests.post(disc["revocation_endpoint"], data={
                "token": cred["refresh_token"], "token_type_hint": "refresh_token",
                "client_id": cred["client_id"]}, timeout=15)
        except Exception:
            pass  # 확인 못 하면 로컬만 지우고, ChatGPT 설정에서 앱 연결 해제 안내
    # client_id와 host_id는 남겨 두면 다음 로그인 때 같은 앱으로 인식됨
    if cred:
        keep = {k: cred[k] for k in ("client_id", "ext_agent_host_id", "email") if k in cred}
        _save(keep) if keep else None
    _login.update(state="idle", error=None)


# ------------------------------------------------------------------ 토큰
def access_token():
    with _lock:
        cred = load()
        if not cred or not cred.get("access_token"):
            raise RuntimeError("ChatGPT에 로그인되어 있지 않아요 (python src/chatgpt_auth.py login)")
        if PLAN_SCOPE not in cred.get("scope", "").split():
            raise RuntimeError("ChatGPT 요금제 사용 권한이 없어요. 다시 로그인해 주세요")
        if cred.get("expires_at", 0) - 120 > time.time():
            return cred["access_token"]
        if not cred.get("refresh_token"):
            raise RuntimeError("토큰이 만료됐어요. 다시 로그인해 주세요")
        r = requests.post(TOKEN_URL, data={
            "grant_type": "refresh_token", "client_id": cred["client_id"],
            "refresh_token": cred["refresh_token"], "resource": RESOURCE,
        }, timeout=30)
        if r.status_code != 200:
            raise RuntimeError(f"토큰 갱신 실패 {r.status_code}. 다시 로그인해 주세요")
        tok = r.json()
        cred.update(  # 갱신 토큰은 회전하므로 한꺼번에 교체
            access_token=tok["access_token"],
            refresh_token=tok.get("refresh_token", cred["refresh_token"]),
            expires_at=time.time() + int(tok.get("expires_in", 3600)),
            scope=tok.get("scope", cred.get("scope", "")),
        )
        if tok.get("id_token"):
            cred["id_token"] = tok["id_token"]
        _save(cred)
        return cred["access_token"]


def list_models():
    r = requests.get(f"{RESOURCE}/models", headers={"Authorization": f"Bearer {access_token()}"}, timeout=30)
    r.raise_for_status()
    data = r.json()
    items = data.get("models") or data.get("data") or []
    return [m for m in items if m.get("visibility", "list") == "list"]


def default_model():
    global _model_cache
    m = os.getenv("CHATGPT_MODEL", "").strip()
    if m:
        return m
    prefer = os.getenv("CHATGPT_MODEL_PREFER", "").strip()
    if prefer and _model_cache is None:
        _model_cache = pick_model(prefer)   # 예: luna → 이름에 luna가 든 계정 모델
    if _model_cache is None:
        models = list_models()
        if not models:
            raise RuntimeError("이 계정에서 쓸 수 있는 모델이 없어요")
        _model_cache = models[0].get("slug") or models[0].get("id")
    return _model_cache


def pick_model(prefer="sol"):
    """이름에 prefer가 들어간 첫 모델, 없으면 계정의 첫 모델"""
    models = list_models()
    slugs = [m.get("slug") or m.get("id") for m in models]
    for sl in slugs:
        if sl and prefer in sl:
            return sl
    if not slugs:
        raise RuntimeError("이 계정에서 쓸 수 있는 모델이 없어요")
    return slugs[0]


# ------------------------------------------------------------------ 호출
def respond(prompt, schema=None, schema_name="output", model=None, timeout=120, effort=None):
    """Responses API 스트리밍 호출. 완료(response.completed)된 텍스트만 돌려준다."""
    global _schema_unsupported, last_usage
    import openai
    client = openai.OpenAI(api_key=access_token(), base_url=RESOURCE, max_retries=0, timeout=timeout)
    kw = {"model": model or default_model(),
          "input": [{"role": "user", "content": prompt}],
          "store": False, "stream": True}
    effort = effort or os.getenv("OPENAI_REASONING_EFFORT", "").strip()
    # 모델이 그 생각 정도를 안 받으면 한 단계 위로 (minimal → low), 그래도 안 되면 생략
    for e in ([effort, "low"] if effort in ("none", "minimal") else [effort]):
        if e and not _no_reasoning.get((kw["model"], e)):
            kw["reasoning"] = {"effort": e}
            break
    if schema is not None and not _schema_unsupported:
        kw["text"] = {"format": {"type": "json_schema", "name": schema_name, "schema": schema, "strict": True}}
    elif schema is not None:
        kw["input"][0]["content"] = prompt + "\n\n다른 말 없이 JSON 객체 하나만 출력하세요."
    try:
        stream = client.responses.create(**kw)
    except openai.BadRequestError as e:
        if "reasoning" in kw and "reasoning" in str(e).lower():
            _no_reasoning[(kw["model"], kw["reasoning"]["effort"])] = True   # 이 모델이 이 생각 정도를 안 받으면 다음 단계로
            print(f"[reasoning] {kw['model']} doesn't take effort={kw['reasoning']['effort']}", flush=True)
            return respond(prompt, schema, schema_name, model, timeout, effort)
        if "text" in kw and ("format" in str(e) or "schema" in str(e)):
            _schema_unsupported = True   # 이 흐름에서 structured output을 안 받으면 프롬프트+검증으로
            return respond(prompt, schema, schema_name, model, timeout)
        raise
    parts = []
    for ev in stream:
        t = getattr(ev, "type", "")
        if t == "response.output_text.delta":
            parts.append(ev.delta)
        elif t == "response.completed":
            u = getattr(ev.response, "usage", None)
            last_usage = {"input_tokens": getattr(u, "input_tokens", 0), "output_tokens": getattr(u, "output_tokens", 0)} if u else None
            return getattr(ev.response, "output_text", None) or "".join(parts)
        elif t in ("response.failed", "response.incomplete", "error"):
            err = getattr(getattr(ev, "response", None), "error", None) or getattr(ev, "error", None) or t
            code = getattr(err, "code", None) or str(err)
            if "usage_limit_exceeded" in str(code):
                raise RuntimeError("ChatGPT 요금제 사용 한도 초과 (ChatGPT 설정 → 사용량 확인)")
            raise RuntimeError(f"응답 실패: {code}")
    raise RuntimeError("스트림이 완료 전에 끊겼어요")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "status"
    if cmd == "login":
        print("Finish signing in to ChatGPT in your browser…")
        print(start_login())
        while _login["state"] == "waiting":
            time.sleep(0.5)
        print(status())
    elif cmd == "logout":
        logout(); print("Signed out")
    elif cmd == "models":
        for m in list_models():
            print(m.get("slug") or m.get("id"), "-", m.get("display_name", ""))
    else:
        print(status())
