#!/usr/bin/env python3
"""버튼 한 번으로 새 게임을 돌리고, 진행 상황과 끝난 뒤 요약을 보는 로컬 화면.
실행: python app.py  →  브라우저에서 http://127.0.0.1:5000
"""
import atexit
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
import webbrowser

from flask import Flask, jsonify, request

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))
import chatgpt_auth  # noqa: E402
import prompt_rules  # noqa: E402
import i18n  # noqa: E402

ROOT = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(ROOT, "runs")
os.makedirs(RUNS, exist_ok=True)
ANSI = re.compile(r"\x1b\[[0-9;]*m")

app = Flask(__name__)
procs = {}
last_seen = {}   # 화면이 마지막으로 상태를 물어본 시각
stopped = set()
IDLE_LIMIT = 150  # 이 시간(초) 동안 화면이 안 보이면 게임을 끝냄 (탭이 닫힌 경우)


def _kill(run_id):
    p, out = procs.get(run_id, (None, None))
    if p is not None and p.poll() is None:
        p.terminate()
        try:
            p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            p.kill()
        stopped.add(run_id)
    if out is not None and not out.closed:
        out.close()


def _kill_all():
    for rid in list(procs):
        _kill(rid)


def _watchdog():
    while True:
        time.sleep(5)
        now = time.time()
        for rid, (p, _) in list(procs.items()):
            if p.poll() is None and now - last_seen.get(rid, now) > IDLE_LIMIT:
                print(f"[{rid}] page closed, game stopped")
                _kill(rid)


atexit.register(_kill_all)
threading.Thread(target=_watchdog, daemon=True).start()


@app.post("/api/stop/<run_id>")
def stop(run_id):
    _kill(run_id)
    return jsonify(ok=True)


def _backends():
    try:
        from dotenv import dotenv_values
        key = dotenv_values(os.path.join(ROOT, ".env")).get("OPENAI_API_KEY", "") or os.getenv("OPENAI_API_KEY", "")
    except Exception:
        key = os.getenv("OPENAI_API_KEY", "")
    st = chatgpt_auth.status()
    return {
        "api": bool(key) and not key.startswith("your_"),
        "chatgpt": st["plan"],
        "chatgpt_email": st["email"],
        "chatgpt_login": st["login"],
        "chatgpt_error": st["error"],
    }


batches = {}


@app.post("/api/batch")
def batch_start():
    """같은 설정으로 여러 판을 동시에 돌린다. body: {n, concurrency, tag, overrides:{KEY:VALUE}}"""
    b = request.get_json(silent=True) or {}
    n, conc = int(b.get("n", 5)), max(1, int(b.get("concurrency", 3)))
    tag = str(b.get("tag", "batch"))
    ov = json.dumps(b.get("overrides", {}), ensure_ascii=False)
    bid = time.strftime("%Y%m%d_%H%M%S") + "_" + tag
    batches[bid] = {"tag": tag, "runs": [], "n": n, "done": 0}

    def worker():
        pending = list(range(n))
        live = []
        while pending or live:
            while pending and len(live) < conc:
                k = pending.pop(0)
                rid = f"{bid}_{k:02d}"
                out = open(os.path.join(RUNS, rid + ".txt"), "w", encoding="utf-8")
                env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", LLM_BACKEND=b.get("backend", "api") if b.get("backend") in ("api", "chatgpt") else "api",
                           MAFIA_OVERRIDES=ov, BATCH_TAG=tag)
                p = subprocess.Popen([sys.executable, "run_game.py", "--json", os.path.join(RUNS, rid + ".json")],
                                     cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, env=env)
                procs[rid] = (p, out)
                last_seen[rid] = time.time() + 10**9   # 배치는 화면이 없어도 계속 돈다
                live.append(rid)
                batches[bid]["runs"].append(rid)
            time.sleep(2)
            for rid in list(live):
                if procs[rid][0].poll() is not None:
                    procs[rid][1].close()
                    live.remove(rid)
                    batches[bid]["done"] += 1

    threading.Thread(target=worker, daemon=True).start()
    return jsonify(id=bid)


@app.get("/api/batch/<bid>")
def batch_status(bid):
    b = batches.get(bid)
    if not b:
        return jsonify(error="no such batch"), 404
    results = []
    for rid in b["runs"]:
        sp = os.path.join(RUNS, rid + ".json")
        if os.path.exists(sp):
            d = json.load(open(sp, encoding="utf-8"))
            results.append({"run": rid, "winner": d.get("winner"), "rounds": d.get("rounds")})
    return jsonify(tag=b["tag"], n=b["n"], done=b["done"], results=results)


@app.post("/api/rules/apply")
def rules_apply():
    b = request.get_json(silent=True) or {}
    try:
        rules = prompt_rules.apply(b.get("section"), b.get("change"), b.get("rule"), b.get("replaces"),
                                   note=b.get("note", ""), lang=b.get("lang"))
        return jsonify(ok=True, rules=rules)
    except Exception as e:
        return jsonify(ok=False, error=str(e)), 400


@app.post("/api/chatgpt/login")
def chatgpt_login():
    return jsonify(url=chatgpt_auth.start_login(open_browser=False))


@app.post("/api/chatgpt/logout")
def chatgpt_logout():
    chatgpt_auth.logout()
    return jsonify(ok=True)


@app.get("/api/backends")
def backends():
    return jsonify(_backends())


def _settings_overrides(st):
    """화면의 게임 설정 -> 환경 변수 (.env보다 우선)"""
    ov = {}
    try:
        players = max(4, min(12, int(st.get("players", 5))))
        mafia = max(1, min(4, int(st.get("mafia", 1))))
    except (TypeError, ValueError):
        return ov
    doctor, police = int(bool(st.get("doctor", True))), int(bool(st.get("police", True)))
    if players - mafia - doctor - police < 1 or mafia >= players - mafia:   # 시민이 한 명은 있고, 마피아가 과반 미만
        return ov
    ov.update(PLAYERS_PER_GAME=players, MAFIA_COUNT=mafia, DOCTOR_COUNT=doctor, POLICE_COUNT=police)
    ours = st.get("ours") or {}
    limits = {"Mafia": mafia, "Doctor": doctor, "Police": police, "Villager": players - mafia - doctor - police}
    pick = {r: max(0, min(int(ours.get(r, 0) or 0), n)) for r, n in limits.items()}
    pick = {r: k for r, k in pick.items() if k}
    if not pick:
        ov["USE_OUR_LLM_NPC"] = "false"
    else:
        ov.update(USE_OUR_LLM_NPC="true", OUR_LLM_NPC_PICK=json.dumps(pick))
        ov["NPC_CLAIMS"] = "on" if st.get("claims", True) else "off"
    return ov


@app.post("/api/start")
def start():
    body = request.get_json(silent=True) or {}
    backend = body.get("backend") if body.get("backend") in ("api", "chatgpt") else "api"
    language = i18n.name(body.get("lang") or os.getenv("GAME_LANGUAGE", "Korean"))
    for rid in list(procs):  # 화면에서 여는 판은 한 번에 한 판만 (배치는 그대로 둔다)
        if "_" in rid and rid.count("_") <= 2:
            _kill(rid)
    run_id = time.strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:4]
    out = open(os.path.join(RUNS, run_id + ".txt"), "w", encoding="utf-8")
    ov = _settings_overrides(body.get("settings") or {})
    ov["GAME_LANGUAGE"] = language   # .env보다 우선하도록 MAFIA_OVERRIDES로 넘긴다
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1", LLM_BACKEND=backend,
               MAFIA_OVERRIDES=json.dumps(ov, ensure_ascii=False))
    p = subprocess.Popen(
        [sys.executable, "run_game.py", "--json", os.path.join(RUNS, run_id + ".json")],
        cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, env=env,
    )
    procs[run_id] = (p, out)
    last_seen[run_id] = time.time()
    return jsonify(id=run_id)


@app.get("/api/run/<run_id>")
def status(run_id):
    offset = int(request.args.get("offset", 0))
    last_seen[run_id] = time.time()
    path = os.path.join(RUNS, run_id + ".txt")
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            f.seek(offset)
            text = f.read()
            offset = f.tell()
    p = procs.get(run_id, (None, None))[0]
    done = p is not None and p.poll() is not None
    summary = None
    sp = os.path.join(RUNS, run_id + ".json")
    if done and os.path.exists(sp):
        with open(sp, encoding="utf-8") as f:
            summary = json.load(f)
    return jsonify(text=ANSI.sub("", text), offset=offset, done=done,
                   failed=done and summary is None and run_id not in stopped,
                   stopped=run_id in stopped, summary=summary)


def _ui_text():
    """locales/text.json의 ui.* 를 언어별로 화면에 넘긴다"""
    out = {}
    for c in ("ko", "en"):
        flat = i18n.table("ui.", c)
        d = {}
        for k, v in flat.items():
            if "." in k:   # ui.roles.Mafia -> roles: {Mafia: ...}
                g, sub = k.split(".", 1)
                d.setdefault(g, {})[sub] = v
            else:
                d[k] = v
        out[c] = d
    return out


@app.get("/")
def index():
    return PAGE.replace("/*UI_TEXT*/{}", json.dumps(_ui_text(), ensure_ascii=False))


PAGE = r"""<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>LLM Mafia</title>
<style>
:root{--bg:#0f1115;--panel:#171a21;--line:#262a33;--text:#e7e9ee;--sub:#8b919c;--mafia:#e5484d;--town:#3e9bff;--ours:#f5c84b;--ok:#3dd68c}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font-family:'Pretendard','Noto Sans KR',system-ui,sans-serif}
.wrap{max-width:1200px;margin:0 auto;padding:28px 18px 80px}
.body{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:22px;align-items:start}
.body.solo{grid-template-columns:minmax(0,1fr)}
.body.two{grid-template-columns:minmax(0,1fr) 560px}
.npcs{display:grid;grid-template-columns:repeat(var(--n,1),minmax(0,1fr));gap:10px;margin-bottom:6px}
.npcc{background:#1b1f27;border-radius:12px;padding:12px 12px 8px}.npcc.dead{opacity:.45}
.npcc .sh{margin-bottom:6px}.npcc .bar{grid-template-columns:58px 1fr 34px}
@media(max-width:900px){.body{grid-template-columns:1fr}.side{position:static!important;order:-1}}
.side{position:sticky;top:16px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;max-height:calc(100vh - 32px);overflow-y:auto}
#sideJudge:empty{display:none}#sideJudge{margin-top:18px;border-top:1px solid var(--line);padding-top:16px}#sideJudge .jd{margin:0}
.side[hidden]{display:none}
.sh{display:flex;align-items:baseline;gap:8px;margin-bottom:2px}.sh .nm{font-size:18px;font-weight:800}
.sh .st{font-size:11px;color:var(--sub)}.sh .st.dead{color:var(--mafia)}
.sec{margin-top:16px}.sec h4{margin:0 0 8px;font-size:11px;letter-spacing:.08em;color:var(--sub);font-weight:700}
.bar{display:grid;grid-template-columns:64px 1fr 36px;align-items:center;gap:8px;font-size:12px;margin:5px 0}
.bar .tr{height:6px;background:#232833;border-radius:3px;position:relative}
.bar .tr:before{content:"";position:absolute;left:50%;top:-2px;bottom:-2px;width:1px;background:#3a4150}
.bar .fl{position:absolute;top:0;bottom:0;border-radius:3px}
.bar .v{text-align:right;color:var(--sub);font-variant-numeric:tabular-nums}
.bar.dead{opacity:.35}
.cl{display:flex;flex-wrap:wrap;gap:6px}.cl span{font-size:12px;background:#1f242d;border-radius:8px;padding:3px 8px}
.cl span.x{background:rgba(229,72,77,.15)}
.cx{font-size:12.5px;color:#ffb3b5;background:rgba(229,72,77,.1);border-radius:8px;padding:7px 9px;margin:5px 0;line-height:1.45}
.rc{font-size:12px;color:var(--sub);margin:4px 0}.rc b{font-weight:600}
.empty{font-size:12px;color:var(--sub)}
.act{align-self:flex-start;font-size:12.5px;display:flex;align-items:center;gap:7px;padding:3px 2px;color:var(--sub)}
.verb{font-size:11px;font-weight:700;padding:2px 8px;border-radius:6px;background:#232833;color:var(--text)}
.verb.kill{background:rgba(229,72,77,.18);color:#ff8a8d}.verb.protect{background:rgba(61,214,140,.15);color:var(--ok)}
.verb.investigate{background:rgba(62,155,255,.16);color:#7db8ff}.verb.vote{background:#2a2f3a}
.nm{font-weight:700}
.mx{border-collapse:separate;border-spacing:3px;width:100%;table-layout:fixed}
.mx th{font-size:11px;font-weight:700;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;padding:0 2px}
.mx th.r{text-align:left;width:58px}
.mx td{height:30px;border-radius:6px;text-align:center;font-size:11.5px;font-variant-numeric:tabular-nums;color:#dfe3ea;background:#1d222b;transition:background .4s}
.mx td.self{background:transparent}
.mx tr.dead th.r,.mx th.dead{opacity:.35}.mx td.dead{opacity:.35}
.mx th.me{text-decoration:underline;text-decoration-color:var(--ours);text-underline-offset:3px}
.mx td.flash{animation:flash .9s ease-out}
@keyframes flash{from{box-shadow:0 0 0 2px #fff6}to{box-shadow:0 0 0 0 #fff0}}
.mxh{font-size:10.5px;color:var(--sub);margin-top:4px}
.sg{margin-top:18px;border-top:1px solid var(--line);padding-top:16px}
.sgc{background:#1b1f27;border-radius:12px;padding:12px 14px;margin:8px 0}
.sgh{display:flex;gap:6px;align-items:center;margin-bottom:6px}
.sgs{font-size:11px;font-weight:700;padding:2px 8px;border-radius:6px;background:#2a2f3a}
.sgs.add{background:rgba(61,214,140,.15);color:var(--ok)}.sgs.replace{background:rgba(62,155,255,.16);color:#7db8ff}.sgs.remove{background:rgba(229,72,77,.15);color:#ff8a8d}
.sgr{font-size:14px;line-height:1.5}.sgo{font-size:12px;color:var(--sub);text-decoration:line-through;margin-bottom:4px}
.sgw{font-size:12px;color:var(--sub);margin-top:4px}
.sga{margin-left:auto;background:var(--text);color:#000;border:0;border-radius:999px;font-size:12px;font-weight:700;padding:5px 12px;cursor:pointer}
.sga:disabled{background:#2a2f3a;color:var(--ok);cursor:default}
.end{margin:28px 0 6px;text-align:center}
.end .t{font-size:26px;font-weight:800;letter-spacing:-.4px}
.end .w{display:block;font-size:14px;margin-top:4px;font-weight:700}.end .w.Mafia{color:var(--mafia)}.end .w.Villagers{color:var(--town)}
.anl{align-self:center;display:flex;align-items:center;gap:10px;font-size:14px;color:var(--sub);background:#1b1f27;border:1px solid var(--line);border-radius:999px;padding:10px 18px;margin:6px 0 4px}
.anl b{color:var(--text);font-weight:700}
.dots{display:inline-flex;gap:4px}.dots i{width:6px;height:6px;border-radius:50%;background:var(--text);opacity:.25;animation:dot 1.2s infinite}
.dots i:nth-child(2){animation-delay:.2s}.dots i:nth-child(3){animation-delay:.4s}
@keyframes dot{0%,80%,100%{opacity:.2;transform:translateY(0)}40%{opacity:1;transform:translateY(-3px)}}
.anl b{background:linear-gradient(90deg,var(--text) 0%,var(--sub) 50%,var(--text) 100%);background-size:200% 100%;-webkit-background-clip:text;background-clip:text;color:transparent;animation:shine 2s linear infinite}
@keyframes shine{to{background-position:-200% 0}}
.top{display:flex;align-items:center;justify-content:space-between;margin-bottom:22px}
.top h1{font-size:18px;font-weight:700;margin:0;letter-spacing:-.2px}.top h1 span{color:var(--sub);font-weight:400;margin-left:8px;font-size:13px}
button.go{background:var(--text);color:#000;border:0;border-radius:999px;padding:11px 22px;font-size:15px;font-weight:700;cursor:pointer}
button.go:disabled{opacity:.35;cursor:default}
.ctl{display:flex;align-items:center;gap:10px}
.seg{display:flex;background:#1c1c1e;border-radius:999px;padding:3px}
.seg button{background:none;border:0;color:var(--sub);font-size:12px;font-weight:600;padding:7px 12px;border-radius:999px;cursor:pointer}
.seg button.on{background:#3a3a3c;color:var(--text)}
.seg button:disabled{opacity:.3;cursor:default}
.gear{background:#1c1c1e;border:0;color:var(--sub);width:38px;height:38px;border-radius:999px;font-size:17px;cursor:pointer}
.gear.on{background:#3a3a3c;color:var(--text)}
.set{position:relative}.set[hidden]{display:none}
.setp{position:absolute;right:0;top:-10px;z-index:5;width:520px;background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px 18px;box-shadow:0 12px 40px #0008}
.row{display:flex;align-items:center;justify-content:space-between;padding:10px 0;border-top:1px solid var(--line)}.row:first-child{border-top:0}
.row .k{font-size:13px;color:var(--sub)}
.ratio{font-size:26px;font-weight:800;letter-spacing:-.5px;text-align:center;margin:2px 0 6px}.ratio .m{color:var(--mafia)}.ratio .c{color:var(--town)}
.ratio small{display:block;font-size:11px;font-weight:500;color:var(--sub);letter-spacing:0;margin-top:2px}
.step{display:flex;align-items:center;gap:8px}.step button{width:28px;height:28px;border-radius:50%;border:0;background:#2a2f3a;color:var(--text);font-size:15px;cursor:pointer}
.step b{min-width:20px;text-align:center;font-variant-numeric:tabular-nums}
.chip{border:0;border-radius:999px;padding:6px 12px;font-size:12px;font-weight:600;background:#22262e;color:var(--sub);cursor:pointer}
.chip.on{background:var(--text);color:#000}
.seats{display:flex;flex-wrap:wrap;justify-content:center;gap:8px;margin:14px 0 6px}
.seat{position:relative;width:58px;padding:9px 0 7px;border-radius:14px;border:1px solid transparent;cursor:pointer;background:#1f232b;color:var(--sub);display:flex;flex-direction:column;align-items:center;gap:5px;transition:background .15s,transform .15s,border-color .15s}
.seat:hover{transform:translateY(-2px)}
.seat svg{width:26px;height:26px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linecap:round;stroke-linejoin:round}
.seat span{font-size:10.5px;font-weight:600;letter-spacing:-.2px}
.seat.Mafia{color:#ff7d81}.seat.Doctor{color:#5fd59c}.seat.Police{color:#76aef5}.seat.Villager{color:#a9b0bd}
.seat.Mafia.mine{background:rgba(229,72,77,.14)}.seat.Doctor.mine{background:rgba(61,214,140,.12)}.seat.Police.mine{background:rgba(62,155,255,.13)}.seat.Villager.mine{background:#2a2f3a}
.seat.mine{border-color:var(--ours)}
.seat.mine:after{content:"★";position:absolute;top:-8px;right:-5px;font-size:12px;color:var(--ours);background:var(--panel);border-radius:50%;width:17px;height:17px;line-height:17px;text-align:center}
.set:not(.hero) .seat{width:50px}.set:not(.hero) .seats{gap:7px}
.set.hero .setp{position:static;width:min(600px,100%);margin:6vh auto 0;padding:26px 30px 20px}
.set.hero .ratio{font-size:40px}
.seath{text-align:center;font-size:12px;line-height:1.6;color:var(--sub);margin:2px auto 8px;max-width:460px;word-break:keep-all}
.lo{display:block;margin:-14px 0 18px auto;background:none;border:0;color:var(--sub);font-size:11px;cursor:pointer}
.lo[hidden]{display:none}
.state{color:var(--sub);font-size:13px;margin:-8px 0 18px;min-height:18px}
.state b{color:var(--text)}
.feed{display:flex;flex-direction:column;gap:10px;height:calc(100vh - 150px);overflow-y:auto;padding:4px 8px 16px 2px;scroll-behavior:smooth}
.feed::-webkit-scrollbar{width:6px}.feed::-webkit-scrollbar-thumb{background:#2a2f3a;border-radius:3px}
.phase{margin:18px 0 4px;font-size:12px;letter-spacing:.12em;color:var(--sub);display:flex;align-items:center;gap:10px}
.phase:after{content:"";flex:1;height:1px;background:var(--line)}
.msg{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:10px 14px}
.who{font-size:13px;font-weight:700;display:flex;gap:6px;align-items:center;margin-bottom:4px}
.role{font-size:11px;font-weight:600;padding:1px 7px;border-radius:999px;background:#2a2f3a;color:var(--sub)}
.role.Mafia{background:rgba(229,72,77,.15);color:var(--mafia)}
.star{color:var(--ours);font-size:12px}
.msg p{margin:0;font-size:14px;line-height:1.55;color:#cfd3db;white-space:pre-wrap}
.ev{align-self:center;font-size:12px;color:var(--sub);background:#1c2029;border-radius:999px;padding:4px 12px}
.ev.kill{color:var(--mafia)}
.pats{display:flex;flex-wrap:wrap;gap:6px}
.pat{font-size:12px;border:1px solid var(--line);border-radius:8px;padding:3px 8px;color:var(--sub)}
.pat b{color:var(--text);font-weight:600}
.sum{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:22px;margin-top:26px}
.win{font-size:30px;font-weight:800;letter-spacing:-.5px}.win.Mafia{color:var(--mafia)}.win.Villagers{color:var(--town)}
.meta{color:var(--sub);font-size:13px;margin-top:4px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:10px;margin:18px 0}
.card{border:1px solid var(--line);border-radius:12px;padding:10px 12px}
.card.dead{opacity:.4}.card .n{font-weight:700;display:flex;justify-content:space-between}
.card .s{font-size:12px;color:var(--sub);margin-top:4px}
details{border-top:1px solid var(--line);padding-top:12px;margin-top:12px}
.jd{margin:14px 0 18px}
.tks{display:flex;gap:10px;margin-top:16px}.tk{flex:1;background:#1b1f27;border-radius:12px;padding:12px 14px}
.tl{font-size:11px;color:var(--sub);font-weight:600}.tv{font-size:20px;font-weight:700;margin:2px 0}.ts{font-size:11px;color:var(--sub)}
.jh{font-size:12px;font-weight:700;color:var(--sub);letter-spacing:.4px;margin-bottom:8px}.jh span{font-weight:400;margin-left:8px}
.js{font-size:15px;line-height:1.55;margin-bottom:12px}
.jrs{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:14px}
.jr{font-size:12px;padding:5px 10px;border-radius:999px;background:#22262e;color:var(--sub)}
.jr.GOOD{background:rgba(61,214,140,.14);color:var(--ok)}.jr.BAD{background:rgba(229,72,77,.15);color:var(--mafia)}
.ji{padding:10px 0;border-top:1px dashed var(--line)}
.jt{font-size:13px}.jt b{color:var(--sub);font-weight:600;margin-right:4px}
.jk{font-size:11px;padding:2px 8px;border-radius:6px;background:rgba(245,200,75,.14);color:var(--ours);margin-left:6px}
.je{font-size:13px;color:var(--sub);margin:5px 0 3px}.jw{font-size:13px}
summary{cursor:pointer;color:var(--sub);font-size:13px}
pre{white-space:pre-wrap;font-size:12.5px;line-height:1.5;color:#c3c8d1;margin:10px 0 0}
.raw{margin-top:30px}
</style></head><body><div class="wrap">
<div class="top"><h1 id="t-title"></h1><div class="ctl"><div class="seg" id="lang"><button data-l="ko">한국어</button><button data-l="en">EN</button></div><div class="seg" id="seg"><button data-b="api"></button><button data-b="chatgpt"></button></div><button class="gear" id="gear">⚙</button><button class="go" id="go"></button></div></div>
<div class="set hero" id="set"><div class="setp">
 <div class="ratio" id="ratio"></div>
 <div class="seats" id="seats"></div><div class="seath" id="seath"></div>
 <div class="row"><span class="k" id="k-players"></span><span class="step"><button data-s="players" data-d="-1">−</button><b id="v-players"></b><button data-s="players" data-d="1">+</button></span></div>
 <div class="row"><span class="k" id="k-mafia"></span><span class="step"><button data-s="mafia" data-d="-1">−</button><b id="v-mafia"></b><button data-s="mafia" data-d="1">+</button></span></div>
 <div class="row"><span class="k" id="k-roles"></span><span><button class="chip" data-t="doctor"></button> <button class="chip" data-t="police"></button></span></div>
 <div class="row" id="r-claims"><span class="k" id="k-claims"></span><button class="chip" data-t="claims"></button></div>
</div></div><button class="lo" id="logout" hidden></button>
<div class="state" id="state"></div>
<div class="body solo" id="body"><div class="main">
<div class="feed" id="feed"></div>
<div id="sum"></div>
<details class="raw"><summary id="t-raw"></summary><pre id="raw"></pre></details>
</div><aside class="side" id="side" hidden><div id="sideBoard"></div><div id="sideJudge"></div></aside></div>
</div>
<script>
// 화면 문구는 locales/text.json 의 ui.* (한국어·영어)
const TT=/*UI_TEXT*/{};
let lang='ko';try{lang=localStorage.getItem('lang')||((navigator.language||'').startsWith('ko')?'ko':'en')}catch(e){}
let T=TT[lang]||TT.ko;
const $=id=>document.getElementById(id);
function paintStatic(){document.documentElement.lang=lang;document.title=T.title;
 if(!run)$('go').textContent=T.start;paintSet();$('t-raw').textContent=T.raw;
 document.querySelectorAll('#lang button').forEach(b=>b.classList.toggle('on',b.dataset.l===lang));}
document.querySelectorAll('#lang button').forEach(b=>b.onclick=()=>{lang=b.dataset.l;T=TT[lang];try{localStorage.setItem('lang',lang)}catch(e){}
 paintStatic();segBtns.forEach(x=>x.textContent=x.dataset.b==='api'?T.bApi:T.bGpt);$('logout').textContent=T.bLogout;refresh();});
let run=null,offset=0,buf='',ours=new Set(),round=0,phase='';
const esc=s=>s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));
const roleName=r=>T.roles[r]||r;
const PAL=['#ff9b54','#4cc9f0','#b388ff','#6ee7a8','#ff7eb6','#c3e66e','#8ab4ff','#e0b98a'];
const colors={};let names=[];
function col(n){if(!(n in colors)){colors[n]=PAL[Object.keys(colors).length%PAL.length];names=Object.keys(colors).sort((a,b)=>b.length-a.length);}return colors[n];}
const nm=n=>`<span class="nm" style="color:${col(n)}">${esc(n)}</span>`;
function colorize(html){if(!names.length)return html;const re=new RegExp('\\b('+names.map(x=>x.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')).join('|')+')\\b','g');return html.replace(re,m=>`<span style="color:${colors[m]};font-weight:600">${m}</span>`);}
function josa(w){const c=(w||'').trim().slice(-1).toLowerCase();
  if(/[0-9]/.test(c))return '2459'.includes(c)?'가':'이';
  if(/[a-z]/.test(c))return 'aeiouyw'.includes(c)?'가':'이';
  const k=c.charCodeAt(0)-0xAC00;return k>=0&&k<11172&&k%28?'이':'가';}
function withModel(m,text){return lang==='ko'?`<b>${esc(m)}</b>${josa(m)} ${text}`:`<b>${esc(m)}</b> ${text}`;}
function add(html){const d=document.createElement('div');d.innerHTML=html;const f=$('feed');f.appendChild(d.firstElementChild);f.scrollTop=f.scrollHeight;}
let liveTok=0;
function setState(){ $('state').innerHTML=run?`<b>${T.running}</b> · ${round?T.round+' '+round+' · ':''}${phase}${liveTok?` · ${T.tokens} ${liveTok.toLocaleString()}`:''}`:''; }
let pending=null, inMsg=false; // 말하는 중인 플레이어, 이어지는 줄
function line(l){
  let m;
  if(m=l.match(/^\[tokens\] (\d+) (\d+)/)){liveTok+=(+m[1])+(+m[2]);setState();return;}
  if(l.startsWith('판정 중')||l.startsWith('Judging')){phase=T.judging;setState();return;}
  if((m=l.match(/^\[game_end\] (\w+)/))||(!$('endb')&&(m=l.match(/GAME \d+ ENDED - (\w+) WIN/)))){const w=m[1];if($('endb'))return;add(`<div class="end" id="endb"><span class="t">${T.gameEnd}</span><span class="w ${w}">${w==='Mafia'?T.mafiaWin:T.townWin}</span></div>`);return;}
  if(m=l.match(/^\[suggest\] (.+)/)){const a=$('anl');if(a){const mdl=m[1].trim();a.querySelector('span:last-child').innerHTML=withModel(mdl,T.suggesting);}return;}
  if(m=l.match(/^\[judge\] (.+)/)){const mdl=m[1].trim();add(`<div class="anl" id="anl"><span class="dots"><i></i><i></i><i></i></span><span>${withModel(mdl,T.analyzing)}</span></div>`);phase=T.judging;setState();return;}
  if(m=l.match(/^Name: (\S+)/)){col(m[1]);return;}
  if(l.startsWith('[board] ')){try{board(JSON.parse(l.slice(8)))}catch(e){}return;}
  if(l.startsWith('[npc_state] '))return;
  if(m=l.match(/\[(\w+)\] OurLLMNPC (활성화됨|enabled)/)){ours.add(m[1]);col(m[1]);sideWait(m[1]);}
  if(m=l.match(/^ACTION: (\S+) \[[^\]]*\] \((\w+)\) - (Kill|Protect|Investigate|Vote) (\S+?)\.?$/)){
    add(`<div class="act">${nm(m[1])}<span class="verb ${m[3].toLowerCase()}">${T.verbs[m[3]]}</span>${nm(m[4])}</div>`);return;}
  if(m=l.match(/(NIGHT|DAY) PHASE - ROUND (\d+)/)){round=+m[2];phase=m[1]=='NIGHT'?T.night:T.day;add(`<div class="phase">${T.round} ${round} · ${phase}</div>`);setState();return;}
  if(l.includes('투표 라운드')||l.includes('Voting round')){phase=T.vote;setState();}
  if(m=l.match(/^┌─ (\S+) \[[^\]]*\] \((\w+)\)/)){pending={n:m[1],r:m[2]};return;}
  if(pending && (m=l.match(/^└─ (.*)/))){const p=pending;pending=null;
    inMsg=true;add(`<div class="msg"><div class="who">${nm(p.n)} <span class="role ${p.r}">${roleName(p.r)}</span>${ours.has(p.n)?'<span class="star">★</span>':''}</div><p>${colorize(esc(m[1]))}</p></div>`);return;}
  if(inMsg){ if(!l.trim() || /^(ACTION|EVENT|WARNING|ERROR|[+|┌]|발언|분석|Speech|Analysis)/.test(l.trim())) inMsg=false;
    else { const ps=$('feed').lastElementChild?.querySelector('p'); if(ps){ ps.insertAdjacentHTML('beforeend','\n'+colorize(esc(l.trim()))); $('feed').scrollTop=$('feed').scrollHeight;} return; } }
  if(m=l.match(/^EVENT: (.*)/)){const t=m[1].replace(/ \[[^\]]*\]/g,''); if(/토론 라운드|투표 라운드|Discussion round|Voting round/.test(t))return; add(`<div class="ev ${/살해|처형|was killed|was eliminated|has been eliminated/i.test(t)?'kill':''}">${colorize(esc(t))}</div>`);return;}
  if(m=l.match(/^(?:발언|분석|Speech|Analysis) \[(\S+)\] \S+:(.*)/)){
    let last=$('feed').lastElementChild; if(!last||!last.classList.contains('pats')){add('<div class="pats"></div>');last=$('feed').lastElementChild;}
    last.insertAdjacentHTML('beforeend',`<span class="pat">${nm(m[1])} <b>${colorize(esc(m[2]))}</b></span>`);}
}
function sideShow(){ $('side').hidden=false; $('body').classList.remove('solo'); }
function sideWait(n){ sideShow(); $('sideBoard').innerHTML=`<div class="sh"><span class="nm" style="color:${col(n)}">★ ${esc(n)}</span><span class="st">${T.npcTitle}</span></div><div class="empty" style="margin-top:10px">${T.npcWait}</div>`; }
function npc(s){
  sideShow(); col(s.name);
  const bars=s.players.map(p=>{const v=Math.max(-3,Math.min(3,p.to_me)),w=Math.abs(v)/3*50;
    const fl=v>=0?`left:50%;width:${w}%;background:var(--ok)`:`right:50%;width:${w}%;background:var(--mafia)`;
    return `<div class="bar ${p.alive?'':'dead'}">${nm(p.name)}<div class="tr"><div class="fl" style="${fl}"></div></div><div class="v">${p.to_me>0?'+':''}${p.to_me}</div></div>`}).join('');
  const cl=Object.entries(s.claims||{}).map(([n,r])=>`<span class="${new Set(r).size>1?'x':''}">${nm(n)} ${esc(r.join(' → '))}</span>`).join('')||`<span class="empty">${T.none}</span>`;
  const cx=(s.contradictions||[]).map(c=>`<div class="cx">${colorize(esc(c.text))}</div>`).join('')||`<div class="empty">${T.none}</div>`;
  const rc=(s.recent||[]).slice(-6).reverse().map(r=>`<div class="rc">${nm(r.speaker)} <b>${esc(r.pattern)}</b>${r.target&&!['ROLE','INFO','DEDUCTION'].includes(r.target)?' → '+nm(r.target):''}${r.claim?' · '+esc((r.about?r.about+' ':'')+r.claim):''}</div>`).join('')||`<div class="empty">${T.none}</div>`;
  $('sideBoard').innerHTML=`<div class="sh"><span class="nm" style="color:${col(s.name)}">★ ${esc(s.name)}</span><span class="st">${roleName(s.role)}</span><span class="st ${s.alive?'':'dead'}">· ${s.alive?T.alive2:T.dead2}</span></div>
  <div class="sec"><h4>${T.sAttitude}</h4>${bars}</div>
  <div class="sec"><h4>${T.sContra}</h4>${cx}</div>
  <div class="sec"><h4>${T.sClaims}</h4><div class="cl">${cl}</div></div>
  <div class="sec"><h4>${T.sRecent}</h4>${rc}</div>`;
}
let prevMx={};
function cellBg(v){const a=Math.min(1,Math.abs(v)/3)*.75+ (v?0.12:0);return v>0?`rgba(61,214,140,${a})`:v<0?`rgba(229,72,77,${a})`:'#1d222b';}
function board(b){
  sideShow(); b.names.forEach(col);
  const me=new Set((b.npc||[]).map(n=>n.name));
  const dead=n=>b.alive&&b.alive[n]===false;
  const npcs=b.npc||[];
  $('body').classList.toggle('two',npcs.length>=2);
  const card=n=>{const others=b.names.filter(x=>x!==n.name);
    const bars=others.map(p=>{const v=+(((b.matrix[p]||{})[n.name])||0),c=Math.max(-3,Math.min(3,v)),w=Math.abs(c)/3*50;
      const fl=c>=0?`left:50%;width:${w}%;background:var(--ok)`:`right:50%;width:${w}%;background:var(--mafia)`;
      return `<div class="bar ${dead(p)?'dead':''}">${nm(p)}<div class="tr"><div class="fl" style="${fl}"></div></div><div class="v">${v>0?'+':''}${v?v:''}</div></div>`}).join('');
    return `<div class="npcc ${n.alive?'':'dead'}"><div class="sh"><span class="nm" style="color:${col(n.name)}">★ ${esc(n.name)}</span><span class="st">${roleName(n.role)}</span><span class="st ${n.alive?'':'dead'}">· ${n.alive?T.alive2:T.dead2}</span></div>
      <div class="sec" style="margin-top:4px"><h4>${T.sAttitude}</h4>${bars}</div></div>`;};
  const head=npcs.length?`<div class="npcs" style="--n:${Math.min(npcs.length,2)}">${npcs.map(card).join('')}</div>`:`<div class="sh"><span class="nm">${T.boardTitle}</span></div>`;
  let mx=`<table class="mx"><tr><th class="r"></th>${b.names.map(n=>`<th class="${dead(n)?'dead':''} ${me.has(n)?'me':''}" style="color:${col(n)}" title="${esc(n)}">${esc(n)}</th>`).join('')}</tr>`;
  b.names.forEach(a=>{
    mx+=`<tr class="${dead(a)?'dead':''}"><th class="r ${me.has(a)?'me':''}" style="color:${col(a)}">${esc(a)}</th>`;
    b.names.forEach(c=>{
      if(a===c){mx+='<td class="self"></td>';return;}
      const v=(b.matrix[a]||{})[c]||0, key=a+'>'+c, ch=prevMx[key]!==undefined&&prevMx[key]!==v; prevMx[key]=v;
      mx+=`<td class="${dead(a)||dead(c)?'dead':''} ${me.has(a)||me.has(c)?'me':''} ${ch?'flash':''}" style="background:${cellBg(v)}" title="${esc(a)} → ${esc(c)}: ${v}">${v?(v>0?'+':'')+v:''}</td>`;
    });
    mx+='</tr>';
  });
  mx+='</table>';
  const cl=Object.entries(b.claims||{}).map(([n,r])=>`<span class="${new Set(r).size>1?'x':''}">${nm(n)} ${esc(r.join(' → '))}</span>`).join('')||`<span class="empty">${T.none}</span>`;
  const cx=(b.contradictions||[]).map(c=>`<div class="cx">${colorize(esc(c.text))}</div>`).join('')||`<div class="empty">${T.none}</div>`;
  const rc=(b.recent||[]).slice(-6).reverse().map(r=>`<div class="rc">${nm(r.speaker)} <b>${esc(r.pattern)}</b>${r.target&&!['ROLE','INFO','DEDUCTION','ALL'].includes(r.target)?' → '+nm(r.target):''}${r.claim?' · '+esc((r.about?r.about+' ':'')+r.claim):''}</div>`).join('')||`<div class="empty">${T.none}</div>`;
  $('sideBoard').innerHTML=`${head}
  <div class="sec"><h4>${T.sMatrix}</h4>${mx}<div class="mxh">${T.mxHint}</div></div>
  <div class="sec"><h4>${T.sContra}</h4>${cx}</div>
  <div class="sec"><h4>${T.sClaims}</h4><div class="cl">${cl}</div></div>
  <div class="sec"><h4>${T.sRecent}</h4>${rc}</div>`;
}
function consume(text){ $('raw').textContent+=text; buf+=text; const ls=buf.split('\n'); buf=ls.pop(); ls.forEach(line); }
function judgeHtml(j){
  if(!j) return '';
  if(j.error) return `<div class="jd"><div class="jh">${T.judgeFail}<span>${esc(j.model||'')}</span></div><div class="js">${esc(j.error)}</div></div>`;
  const rate={};(j.players||[]).forEach(p=>rate[p.name]=p);
  const chips=(j.players||[]).map(p=>`<span class="jr ${p.rating}" title="${esc(p.reason)}">${nm(p.name)} · ${T.rate[p.rating]}</span>`).join('');
  const iss=(j.issues||[]).map((i,k)=>`<div class="ji"><div class="jt"><b>#${k+1} · R${i.round}</b> ${nm(i.player)} <span class="jk">${esc(i.type_label)}</span></div><div class="je">“${esc(i.evidence)}”</div><div class="jw">${esc(i.why)}</div></div>`).join('')||`<div class="jw">${T.noIssue}</div>`;
  return `<div class="jd"><div class="jh">${T.judge}<span>${esc(j.model||'')}</span></div><div class="js">${esc(j.summary||'')}</div><div class="jrs">${chips}</div>${iss}</div>`;
}
let SUG=[],SUGLANG='ko';
let ST={players:5,mafia:1,doctor:true,police:true,ours:{Mafia:1},claims:true};
try{Object.assign(ST,JSON.parse(localStorage.getItem('settings')||'{}'));delete ST.npc;if(!ST.ours)ST.ours={Mafia:1};}catch(e){}
const town=()=>ST.players-ST.mafia, vill=()=>ST.players-ST.mafia-(ST.doctor?1:0)-(ST.police?1:0);
function okST(x){const v=x.players-x.mafia-(x.doctor?1:0)-(x.police?1:0);return x.players>=4&&x.players<=12&&x.mafia>=1&&x.mafia<x.players-x.mafia&&v>=1;}
const ICON={Mafia:'<path d="M2.5 16.5c2.2 1.6 6 2.3 9.5 2.3s7.3-.7 9.5-2.3"/><path d="M5.5 16.2 7 7.8C7.3 6 9 5.2 10.5 6.1L12 7l1.5-.9c1.5-.9 3.2-.1 3.5 1.7l1.5 8.4"/><path d="M6.4 12.6c3.6 1.2 7.6 1.2 11.2 0"/>',
 Doctor:'<rect x="3.5" y="3.5" width="17" height="17" rx="4.5"/><path d="M12 8v8M8 12h8"/>',
 Police:'<path d="M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z"/><path d="M12 8.6l1.1 2.2 2.4.3-1.8 1.7.5 2.4-2.2-1.2-2.2 1.2.5-2.4-1.8-1.7 2.4-.3z"/>',
 Villager:'<circle cx="12" cy="8" r="3.5"/><path d="M5 20c.8-3.6 3.6-6 7-6s6.2 2.4 7 6"/>'};
const roleN=()=>({Mafia:ST.mafia,Doctor:ST.doctor?1:0,Police:ST.police?1:0,Villager:vill()});
function clampOurs(){const n=roleN();for(const r in ST.ours){ST.ours[r]=Math.max(0,Math.min(ST.ours[r]||0,n[r]||0));if(!ST.ours[r])delete ST.ours[r];}}
const oursN=()=>Object.values(ST.ours).reduce((a,b)=>a+b,0);
function stSummary(){const o=Object.entries(ST.ours).map(([r,k])=>`${T.roles[r]}${k>1?' '+k:''}`).join(', ');
 return `${town()}:${ST.mafia}${ST.doctor?' · '+T.roles.Doctor:''}${ST.police?' · '+T.roles.Police:''}${o?' · ★ '+T.oursShort+' · '+o:''}`;}
function paintSet(){
 $('ratio').innerHTML=`<span class="c">${town()}</span> : <span class="m">${ST.mafia}</span>`;
 $('v-players').textContent=ST.players;$('v-mafia').textContent=ST.mafia;
 $('k-players').textContent=T.sPlayers;$('k-mafia').textContent=T.roles.Mafia;$('k-roles').textContent=T.sRoles;$('k-claims').textContent=T.sClaimsInfo;
 document.querySelectorAll('.chip[data-t]').forEach(b=>{const k=b.dataset.t;b.textContent=k==='claims'?(ST.claims?'ON':'OFF'):T.roles[k==='doctor'?'Doctor':'Police'];b.classList.toggle('on',!!ST[k]);});
 clampOurs();const n=roleN();let html='';
 for(const r of ['Mafia','Doctor','Police','Villager'])for(let i=0;i<n[r];i++)
   html+=`<button class="seat ${r} ${i<(ST.ours[r]||0)?'mine':''}" data-r="${r}" data-i="${i}"><svg viewBox="0 0 24 24">${ICON[r]}</svg><span>${T.roles[r]}</span></button>`;
 $('seats').innerHTML=html;$('seath').textContent=T.seatHint;
 $('seats').querySelectorAll('.seat').forEach(b=>b.onclick=()=>{const r=b.dataset.r,i=+b.dataset.i,k=ST.ours[r]||0;ST.ours[r]=i<k?k-1:k+1;paintSet();});
 $('r-claims').style.display=oursN()?'':'none';
 $('t-title').innerHTML=T.title+'<span>'+stSummary()+'</span>';
 try{localStorage.setItem('settings',JSON.stringify(ST))}catch(e){}
}
function tryST(ch){const x=Object.assign({},ST,ch);if(okST(x)){Object.assign(ST,x);paintSet();}}
function sugHtml(x){
  if(!x) return '';
  if(x.error) return `<div class="sg"><div class="jh">${T.sugTitle}</div><div class="jw">${esc(x.error)}</div></div>`;
  SUG=x.suggestions||[];
  const cards=SUG.map((g,i)=>`<div class="sgc"><div class="sgh"><span class="sgs">${esc(g.section_label)}</span><span class="sgs ${g.change}">${esc(g.change_label)}</span><button class="sga" onclick="applySug(${i},this)">${T.apply}</button></div>
    ${g.replaces?`<div class="sgo">${esc(g.replaces)}</div>`:''}${g.change!=='remove'?`<div class="sgr">${esc(g.rule)}</div>`:''}
    <div class="sgw">${esc(g.why)}${g.issue_refs&&g.issue_refs.length?' · #'+g.issue_refs.map(n=>n+1).join(', #'):''}</div><div class="sgw">⚠ ${esc(g.risk)}</div></div>`).join('')||`<div class="jw">${T.sugNone}</div>`;
  const nf=(x.not_fixable||[]).length?`<details><summary>${T.notFix} ${(x.not_fixable||[]).length}</summary>${x.not_fixable.map(n=>`<div class="sgw">#${n.issue_ref+1} ${esc(n.reason)}</div>`).join('')}</details>`:'';
  const dr=(x.dropped||[]).length?`<details><summary>${T.dropped} ${x.dropped.length}</summary>${x.dropped.map(d=>`<div class="sgw">${esc(d.rule||'')} — ${esc(d.reason)}</div>`).join('')}</details>`:'';
  return `<div class="sg"><div class="jh">${T.sugTitle}<span>${esc(x.model||'')}</span></div>${cards}${nf}${dr}</div>`;
}
async function applySug(i,btn){
  const g=SUG[i];btn.disabled=true;
  const r=await fetch('/api/rules/apply',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({section:g.section,change:g.change,rule:g.rule,replaces:g.replaces,note:g.why,lang:SUGLANG})}).then(r=>r.json());
  btn.textContent=r.ok?T.applied:(r.error||'!');if(!r.ok)btn.disabled=false;
}
function summary(s){
  $('anl')?.remove();SUGLANG=s.language||'Korean';
  const w=s.winner==='Mafia'?T.mafiaWin:s.winner==='Villagers'?T.townWin:T.endMax;
  const cards=s.players.map(p=>`<div class="card ${p.alive?'':'dead'}"><div class="n">${nm(p.name)}${p.ours?'<span class="star">★</span>':''}</div><div class="s">${roleName(p.role)} · ${p.alive?T.alive:T.dead}</div></div>`).join('');
  const tile=(label,u,extra)=>u?`<div class="tk"><div class="tl">${label}</div><div class="tv">${(u.input+u.output).toLocaleString()}</div><div class="ts">${T.inOut} ${u.input.toLocaleString()} / ${u.output.toLocaleString()} · ${u.calls}${T.calls}${extra?' · '+extra:''}</div></div>`:'';
  const gu=s.game_usage, ju=s.judge_usage;
  const cost=s.backend==='chatgpt'?T.planUse:(gu&&gu.cost_usd!=null?'$'+gu.cost_usd:'');
  const toks=(gu||ju)?`<div class="tks">${tile(T.tokGame,gu,cost)}${tile(T.tokJudge+' · '+esc((s.judge&&s.judge.model)||''),ju,s.judge&&s.judge.model&&/sol/.test(s.judge.model)?T.planUse:'')}</div>`:'';
  const tok='';
  $('sum').innerHTML=`<div class="sum"><div class="win ${s.winner}">${w}</div><div class="meta">${s.rounds}${T.rounds} · ${esc(s.model||'')}${tok} · ★ ${T.ours}</div>

   <div class="grid">${cards}</div>
   ${toks}
   ${s.timeline?`<details><summary>${T.timeline}</summary><pre>${esc(s.timeline)}</pre></details>`:''}</div>`;
  const jh=judgeHtml(s.judge)+sugHtml(s.suggestions);
  if(jh){sideShow();$('sideJudge').innerHTML=jh;$('side').scrollTo({top:$('sideJudge').offsetTop-16,behavior:'smooth'});}
}
async function poll(){
  const r=await fetch(`/api/run/${run}?offset=${offset}`).then(r=>r.json());
  offset=r.offset; if(r.text) consume(r.text);
  if(r.done){ if(buf) {line(buf);buf='';} if(r.summary) summary(r.summary); else {$('anl')?.remove();$('sum').innerHTML=`<div class="sum">${r.stopped?T.stoppedMsg:T.failed}</div>`;}
    run=null;setState();$('go').disabled=false;$('go').textContent=T.start;return;}
  setTimeout(poll,1200);
}
let backend='api';
try{backend=localStorage.getItem('backend')||'api'}catch(e){}
const segBtns=[...document.querySelectorAll('#seg button')];
function paintSeg(){segBtns.forEach(b=>b.classList.toggle('on',b.dataset.b===backend))}
segBtns.forEach(b=>{b.textContent=b.dataset.b==='api'?T.bApi:T.bGpt;
 b.onclick=()=>{backend=b.dataset.b;try{localStorage.setItem('backend',backend)}catch(e){}paintSeg()}});
let av={};
const gptBtn=segBtns.find(b=>b.dataset.b==='chatgpt');
async function refresh(){
 av=await fetch('/api/backends').then(r=>r.json());
 const apiBtn=segBtns.find(b=>b.dataset.b==='api');
 apiBtn.disabled=!av.api;apiBtn.title=av.api?'':T.bApiOff;
 gptBtn.textContent=av.chatgpt?T.bGpt:(av.chatgpt_login==='waiting'?T.bGptWait:T.bGptLogin);
 gptBtn.title=av.chatgpt?(av.chatgpt_email||''):(av.chatgpt_error||'');
 $('logout').hidden=!av.chatgpt;
 if(!av[backend]){backend=av.api?'api':(av.chatgpt?'chatgpt':backend)}
 paintSeg();
 if(av.chatgpt_login==='waiting')setTimeout(refresh,1500);
}
gptBtn.onclick=async()=>{
 if(av.chatgpt){backend='chatgpt';try{localStorage.setItem('backend',backend)}catch(e){}paintSeg();return}
 const {url}=await fetch('/api/chatgpt/login',{method:'POST'}).then(r=>r.json());
 window.open(url,'_blank');setTimeout(refresh,800);
};
$('logout').onclick=async()=>{await fetch('/api/chatgpt/logout',{method:'POST'});refresh()};
$('logout').textContent=T.bLogout;
document.querySelectorAll('.step button').forEach(b=>b.onclick=()=>tryST({[b.dataset.s]:ST[b.dataset.s]+(+b.dataset.d)}));
document.querySelectorAll('.chip[data-t]').forEach(b=>b.onclick=()=>tryST({[b.dataset.t]:!ST[b.dataset.t]}));
$('gear').onclick=()=>{const st=$('set');if(st.classList.contains('hero')){st.classList.remove('hero');st.hidden=true;}else st.hidden=!st.hidden;$('gear').classList.toggle('on',!st.hidden);};
paintStatic();
refresh();
paintSeg();
window.addEventListener('pagehide',()=>{if(run)navigator.sendBeacon('/api/stop/'+run)});
$('go').onclick=async()=>{
  if(run){$('go').disabled=true;await fetch('/api/stop/'+run,{method:'POST'});return;}
  $('go').disabled=true;$('feed').innerHTML='';$('sum').innerHTML='';$('raw').textContent='';
  offset=0;buf='';ours=new Set();round=0;phase=T.waiting;liveTok=0;for(const k in colors)delete colors[k];names=[];prevMx={};$('side').hidden=true;$('body').classList.remove('two');$('sideBoard').innerHTML='';$('sideJudge').innerHTML='';$('body').classList.add('solo');
  run=(await fetch('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({backend,lang,settings:ST})}).then(r=>r.json())).id;$('set').classList.remove('hero');$('set').hidden=true;$('gear').classList.remove('on');setState();$('go').textContent=T.stop;$('go').disabled=false;poll();
};
</script></body></html>"""


if __name__ == "__main__":
    threading.Timer(1.0, lambda: webbrowser.open("http://127.0.0.1:5000")).start()
    app.run(host="127.0.0.1", port=5000, debug=False)
