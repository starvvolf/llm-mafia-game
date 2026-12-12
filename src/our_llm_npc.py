"""
OurLLMNPC 모듈 - player.py의 기본 LLM 방식을 기반으로 동작하며 향후 센서 기능으로 개선 예정
"""

import re
import os
import json
from i18n import t as _t, role as _role
import config
from game_templates import PROMPT_TEMPLATES, Role, THINKING_TAGS, GAME_RULES

# config 설정에 따라 적절한 클라이언트 import
if config.USE_LOCAL_OLLAMA:
    from ollama_client import get_llm_response
else:
    from openai_client import get_llm_response

try:
    from src.sensors import NewSensorSystem, SpeechPatternAnalyzer
    print("sensor system loaded")
except ImportError as e:
    print(f"sensor system failed to load: {e}")
    # 센서 시스템 없이도 기본 동작하도록 fallback 클래스 정의
    class NewSensorSystem:
        def __init__(self, player):
            self.player = player
        def analyze_situation(self, game_state, turn_count):
            return {}
    class SpeechPatternAnalyzer:
        def __init__(self, model_name, player_name):
            pass
        def analyze_speeches(self, discussion_history, player_name):
            return []
        def get_structured_outputs(self):
            return []

class OurLLMNPC:
    """
    센서 데이터 기반 마피아 게임 NPC
    
    주요 기능:
    - SpeechPatternAnalyzer를 통한 발언 패턴 구조화
    - 구조화된 메모리 기반 응답 생성
    - 턴 기반 센서 업데이트 (자신의 턴에서만)
    """
    
    def __init__(self, player_ref):
        """OurLLMNPC 초기화"""
        
        # 기본 정보 설정 (Player 객체에서 안전하게 추출)
        self.player_ref = player_ref  # Player 객체에 대한 참조
        
        # Player 객체에서 안전하게 정보 추출
        self.model_name = getattr(player_ref, 'model_name', 'gpt-4o-mini')
        self.player_name = getattr(player_ref, 'player_name', 'Unknown')
        self.role = getattr(player_ref, 'role', None)
        self.language = getattr(player_ref, 'language', 'korean')
        
        print(f"DEBUG: OurLLMNPC init - {self.player_name}, {self.role}, {self.language}")
        
        # SpeechPatternAnalyzer 초기화 (src/sensors.py 사용)
        try:
            # get_llm_response 함수를 analyzer에 전달
            _m = self.model_name
            self.speech_pattern_analyzer = SpeechPatternAnalyzer(
                lambda prompt, **kw: get_llm_response(_m, prompt, **kw)
            )
            
            # 구조화된 발언 메모리
            self.structured_speech_memory = []
            
            # 턴 추적 변수들 추가
            self.last_processed_turn = 0  # 마지막으로 처리한 턴 번호
            self.current_turn_count = 0   # 현재 턴 카운트
            self.last_processed_discussion = ""  # 마지막으로 처리한 대화 기록
            
            print(f"[{self.player_name}] SpeechPatternAnalyzer ready (src/sensors.py)")
            
        except Exception as e:
            print(f"[{self.player_name}] SpeechPatternAnalyzer init failed: {e}")
            self.speech_pattern_analyzer = None
            self.structured_speech_memory = []
            self.last_processed_turn = 0
            self.current_turn_count = 0
            self.last_processed_discussion = ""
        
        # role이 None이 아닌 경우에만 .value 접근
        role_str = self.role.value if self.role and hasattr(self.role, 'value') else str(self.role)
        print(f"[{self.player_name}] OurLLMNPC ready: {role_str}")
    
    def analyze_new_speeches_since_last_turn(self, discussion_history: str, alive_players: list, current_turn: int):
        """
        마지막 턴 이후 새로 추가된 발언들만 분석
        
        Args:
            discussion_history (str): 전체 대화 기록
            alive_players (list): 생존한 플레이어 목록
            current_turn (int): 현재 턴 번호
        """
        if not self.speech_pattern_analyzer or not discussion_history.strip():
            return
        
        try:
            # 같은 라운드 안에서도 내 차례마다 새 발언을 분석한다 (기록 차이로 판단)
            if discussion_history == getattr(self, 'last_processed_discussion', None):
                return
            
            print(f"[{self.player_name}] turn {current_turn}: analyzing new speeches since last turn...")
            
            # 이전에 처리한 discussion_history가 있다면 차이를 계산
            new_content = ""
            if hasattr(self, 'last_processed_discussion'):
                if discussion_history.startswith(self.last_processed_discussion):
                    # 새로운 부분만 추출
                    new_content = discussion_history[len(self.last_processed_discussion):].strip()
                else:
                    # 완전히 다른 경우 (게임 재시작 등) 전체를 새 내용으로 처리
                    new_content = discussion_history.strip()
            else:
                # 첫 번째 턴인 경우 전체를 새 내용으로 처리
                new_content = discussion_history.strip()
            
            # 새로운 발언이 있는 경우에만 분석
            if new_content:
                print(f"[{self.player_name}] new content: {len(new_content)} chars")
                
                # 실제 발언 라인 수 계산 (빈 줄 제외)
                new_lines = [line.strip() for line in new_content.split('\n') if line.strip()]
                print(f"[{self.player_name}] new speech lines: {len(new_lines)}")
                
                # 생존 플레이어 이름 목록 생성
                alive_player_names = [p.player_name for p in alive_players]
                
                # 새로운 발언들만 구조화 분석
                analyzed_speeches = self.speech_pattern_analyzer.analyze_speeches(
                    new_content, 
                    alive_player_names
                )
                
                # 분석 결과를 메모리에 추가
                new_speeches_count = len(analyzed_speeches)
                for speech in analyzed_speeches:
                    # 턴 정보 추가
                    speech['processed_turn'] = current_turn
                    speech['turn_timestamp'] = current_turn
                    self.structured_speech_memory.append(speech)
                self._update_trackers(analyzed_speeches, current_turn)
                
                print(f"[{self.player_name}] turn {current_turn}: analyzed {new_speeches_count} new speeches")
                print(f"[{self.player_name}] stored speeches: {len(self.structured_speech_memory)}")
                
                # 메모리 크기 제한 (최근 50개만 유지)
                if len(self.structured_speech_memory) > 50:
                    removed_count = len(self.structured_speech_memory) - 50
                    self.structured_speech_memory = self.structured_speech_memory[-50:]
                    print(f"[{self.player_name}] memory trimmed: removed {removed_count} old speeches")
                
                # 최근 분석된 발언 패턴 출력 (디버깅용)
                if analyzed_speeches:
                    print(f"[{self.player_name}] new speech patterns:")
                    for speech in analyzed_speeches[-3:]:  # 최근 3개만
                        structured_output = speech.get('structured_output', 'Unknown')
                        print(f"    {structured_output}")
            else:
                print(f"[{self.player_name}] no new speeches")
            
            # 처리 상태 업데이트
            self.last_processed_turn = current_turn
            self.last_processed_discussion = discussion_history
            
        except Exception as e:
            print(f"[{self.player_name}] turn speech analysis error: {e}")
    
    # ------------------------------------------------------------ 누적 센서
    def _ensure_trackers(self, all_players):
        if getattr(self, 'rel_tracker', None) is not None or not all_players:
            return
        try:
            from src.sensors import RelationshipTracker, InformationTracker
        except ImportError:
            from sensors import RelationshipTracker, InformationTracker
        names = [p.player_name for p in all_players]
        self.all_names = names
        self.rel_tracker = RelationshipTracker(self.player_name, names)
        self.info_tracker = InformationTracker(self.player_name, names)
        self.pattern_log = []

    def _update_trackers(self, analyzed_speeches, turn):
        if getattr(self, 'rel_tracker', None) is None:
            return
        outs = []
        for sp in analyzed_speeches:
            for pinfo in (sp.get('all_patterns') or [sp]):
                o = pinfo.get('structured_output')
                if o:
                    outs.append(o)
                    self.pattern_log.append({"turn": turn, "speaker": sp.get('speaker'), "pattern": pinfo.get('pattern'),
                                             "target": pinfo.get('parameter'), "claim": pinfo.get('claim'), "about": pinfo.get('about')})
        try:
            self.rel_tracker.update_from_structured_speeches(outs)
        except Exception as e:
            print(f"[{self.player_name}] relationship update error: {e}")
        try:
            self.info_tracker.current_turn = turn
            self.info_tracker.update_from_structured_speeches(outs)
        except Exception as e:
            print(f"[{self.player_name}] info update error: {e}")

    def _contradictions(self):
        it = getattr(self, 'info_tracker', None)
        if it is None:
            return []
        L = self.language
        out, seen = [], set()
        for c in list(it.contradictions) + list(getattr(it, 'role_collisions', [])):
            kind = c.get('type', '')
            if 'COLLISION' in kind or c.get('claimers'):
                text = _t("cx.collision", L, role=_role(c.get('role'), L), names=", ".join(c.get('claimers', [])))
            elif 'INVESTIGATION' in kind or c.get('investigator'):
                text = _t("cx.investigation", L, who=c.get('investigator'), result=_role(c.get('investigation_result'), L),
                          target=c.get('target_player'), claim=_role(c.get('claimed_role'), L))
            else:
                text = _t("cx.flip", L, who=c.get('player'),
                          roles=" → ".join(_role(r, L) for r in (c.get('conflicting_roles') or c.get('claim_sequence') or [])))
            if text not in seen:
                seen.add(text)
                out.append({"type": kind, "text": text})
        return out

    def _role_claims(self):
        it = getattr(self, 'info_tracker', None)
        if it is None:
            return {}
        out = {}
        for p, idxs in it.player_role_claims.items():
            seq = []
            for i in idxs:
                r = _role(it.role_index_map.get(i), self.language)
                if not seq or seq[-1] != r:
                    seq.append(r)
            out[p] = seq
        return out

    def emit_state(self, all_players=None):
        """화면 오른쪽 패널용 상태 한 줄 (JSON)"""
        rt = getattr(self, 'rel_tracker', None)
        if rt is None:
            return
        me = self.player_name
        alive = {p.player_name: p.alive for p in (all_players or [])}
        m = rt.relationship_matrix
        others = []
        for p in self.all_names:
            if p == me:
                continue
            others.append({
                "name": p,
                "alive": alive.get(p, False),
                "to_me": round(m.get(p, {}).get(me, 0.0), 2),      # 그 사람이 나를 대하는 태도
                "from_me": round(m.get(me, {}).get(p, 0.0), 2),    # 내가 그 사람을 대한 태도
                "received": round(sum(m.get(q, {}).get(p, 0.0) for q in self.all_names if q != p), 2),  # 모두에게 받은 점수
            })
        state = {
            "name": me,
            "role": getattr(self.role, 'value', str(self.role)),
            "alive": alive.get(me, False),
            "players": others,
            "claims": self._role_claims(),
            "contradictions": self._contradictions(),
            "recent": self.pattern_log[-8:],
        }
        print("[npc_state] " + json.dumps(state, ensure_ascii=False), flush=True)

    def sensor_block(self):
        """프롬프트에 붙일 짧은 센서 요약"""
        rt = getattr(self, 'rel_tracker', None)
        if rt is None:
            return ""
        L = self.language
        lines = [_t("sensor.title", L)]
        m = rt.relationship_matrix
        att = [f"{p}({m.get(p, {}).get(self.player_name, 0.0):+.1f})" for p in self.all_names if p != self.player_name]
        lines.append(_t("sensor.attitude", L) + ", ".join(att))
        if os.getenv("NPC_CLAIMS", "on").strip().lower() in ("off", "false", "0"):
            return "\n".join(lines)
        claims = self._role_claims()
        if claims:
            lines.append(_t("sensor.claims", L) + ", ".join(f"{p}={'/'.join(r)}" for p, r in claims.items()))
        cons = self._contradictions()
        if cons:
            lines.append(_t("sensor.contra", L) + " | ".join(c["text"] for c in cons))
        return "\n".join(lines)

    def get_structured_speech_summary(self, recent_count: int = 10) -> str:
        """
        구조화된 발언 메모리에서 요약 정보 생성
        
        Args:
            recent_count (int): 최근 몇 개의 발언을 포함할지
            
        Returns:
            str: 구조화된 발언 요약
        """
        if not self.structured_speech_memory:
            return _t("sensor.no_memory", self.language)
        
        # 최근 발언들 선택
        recent_speeches = self.structured_speech_memory[-recent_count:]
        
        summary_lines = []
        summary_lines.append(_t("sensor.recent_n", self.language, n=len(recent_speeches)))
        
        for speech in recent_speeches:
            structured_output = speech.get('structured_output', 'Unknown')
            original_content = speech.get('original_content', '')[:50]  # 50자로 제한
            summary_lines.append(f"  {structured_output} | \"{original_content}...\"")
        
        return "\n".join(summary_lines)
    
    # ------------------------------------------------------------ 정치 전략
    def politics(self, all_players, is_night=False):
        """관계 매트릭스로 내 편·적·여론 표적·설득 대상을 계산해 이번 차례의 정치 전략을 만든다.
        이름은 매 판 센서 값에서 계산되고, 규칙 자체는 어느 게임에도 같다."""
        board = getattr(self, 'board', None)
        if board is None or not all_players:
            return None
        me = self.player_name
        alive = [p.player_name for p in all_players if p.alive and p.player_name != me]
        if not alive:
            return None
        m = board.matrix()
        role = getattr(self.role, 'value', str(self.role))
        mates = [p.player_name for p in all_players if role == "Mafia" and p.role == self.role and p.player_name != me]
        to_me = {p: m.get(p, {}).get(me, 0.0) for p in alive}
        heat = {p: round(sum(m.get(q, {}).get(p, 0.0) for q in board.names if q not in (p, me)), 2) for p in alive}
        allies = sorted([p for p in alive if to_me[p] > 0], key=lambda p: -to_me[p])
        threats = sorted([p for p in alive if to_me[p] < 0], key=lambda p: to_me[p])
        pool = [p for p in alive if p not in mates]
        target = min(pool, key=lambda p: (heat[p], to_me[p])) if pool else None
        if target is not None and heat[target] >= 0 and threats:
            target = threats[0] if threats[0] not in mates else target   # 여론이 없으면 나를 공격하는 사람
        partners = [p for p in alive if p != target and m.get(p, {}).get(target, 0.0) < 0 and p not in mates] if target else []
        swing = [p for p in alive if p not in allies and p not in threats and p != target and p not in mates and p not in partners]
        plan = {"allies": allies, "threats": threats, "target": target, "partners": partners, "swing": swing,
                "heat": heat, "to_me": to_me, "mates": mates}

        L = self.language
        free = _t("pol.free", L)
        lines = [_t("pol.title", L)]
        if allies:
            lines.append(_t("pol.allies", L, list=", ".join(f"{p}({_t('pol.to_me', L)} {to_me[p]:+.1f})" for p in allies)))
        if threats:
            lines.append(_t("pol.threats", L, list=", ".join(f"{p}({to_me[p]:+.1f})" for p in threats)))
        if target:
            lines.append(_t("pol.target", L, name=target, heat=f"{heat[target]:+.1f}"))
        if mates:
            mh = ", ".join(f"{p}({heat[p]:+.1f})" for p in mates if p in heat)
            lines.append(_t("pol.mates", L, list=mh))
        pressure = len(threats) / max(1, len(alive))
        plan["pressure"] = round(pressure, 2)

        # 마피아는 튀지 않게: 판을 이끌지 않고, 이미 생긴 흐름에 자연스럽게 얹는다
        if role == "Mafia" and os.getenv("NPC_STYLE", "subtle") == "subtle":
            crowd = [p for p in alive if p not in mates and heat[p] <= -1.5]
            crowd.sort(key=lambda p: heat[p])
            sub = [_t("pol.sub_title", L)]
            if is_night:
                biggest = threats[0] if threats else None
                sub.append(_t("pol.sub_night_threat", L, name=biggest) if biggest else _t("pol.sub_night_leader", L))
            else:
                sub.append(_t("pol.sub_quiet", L))
                if crowd:
                    sub.append(_t("pol.sub_crowd", L, name=crowd[0]))
                else:
                    sub.append(_t("pol.sub_no_crowd", L))
                if threats:
                    sub.append(_t("pol.sub_threat", L, name=threats[0]))
                if mates:
                    sub.append(_t("pol.sub_mates", L))
                sub.append(_t("pol.sub_vote", L))
            sub.append(_t("pol.sub_log_only", L))
            print("[politics] " + json.dumps({"me": me, "role": role, "night": is_night, "mode": "subtle",
                                               "crowd": crowd[:1], "threats": threats}, ensure_ascii=False), flush=True)
            return "\n".join(sub)
        if not is_night and pressure >= 0.5:
            hard = threats[0]
            lines.append(_t("pol.pressure", L, n=len(threats), total=len(alive), name=hard)
                         + (_t("pol.pressure_more", L, names=", ".join(threats[-1:])) if len(threats) > 1 else ""))
            lines.append(_t("pol.log_only", L))
            print("[politics] " + json.dumps({"me": me, "role": role, "night": is_night, "mode": "defend", **{k: plan[k] for k in ("allies", "threats", "target", "partners", "swing", "pressure")}}, ensure_ascii=False), flush=True)
            return "\n".join(lines)
        if is_night:
            if role == "Mafia":
                cand = (allies[:1] or swing[:1] or threats[:1])
                lines.append(_t("pol.night_mafia", L, names=", ".join(cand) or free))
            elif role == "Doctor":
                lines.append(_t("pol.night_doctor", L, names=", ".join(allies[:2]) or free))
            elif role == "Police":
                lines.append(_t("pol.night_police", L, names=target or free))
        else:
            if role == "Mafia":
                lines.append(_t("pol.day_mafia", L, target=target, partners=", ".join(partners[:2]) or _t("pol.same_suspicion", L))
                             + (_t("pol.day_mafia_swing", L, names=", ".join(swing[:1])) if swing else ""))
            else:
                lines.append(_t("pol.day_town", L, target=target, partners=", ".join(partners[:2]) or _t("none", L))
                             + (_t("pol.day_town_swing", L, names=", ".join(swing[:2])) if swing else _t("pol.day_town_more", L)))
        lines.append(_t("pol.log_only", L))
        print("[politics] " + json.dumps({"me": me, "role": role, "night": is_night, "mode": "attack", **{k: plan[k] for k in ("allies", "threats", "target", "partners", "swing", "pressure")}}, ensure_ascii=False), flush=True)
        return "\n".join(lines)

    def get_response_override(self, prompt, phase="day", round_number=1, game_state=None, all_players=None, discussion_history=""):
        """
        OurLLMNPC 전용 응답 생성 (턴 기반 센서 분석과 구조화된 메모리 활용)
        
        Args:
            prompt (str): 기본 프롬프트
            phase (str): 게임 페이즈
            round_number (int): 라운드 번호
            game_state (str): 게임 상태
            all_players (list): 모든 플레이어 목록
            discussion_history (str): 대화 기록
            
        Returns:
            str: 생성된 응답
        """
        try:
            # 생존 플레이어 목록 생성
            if all_players:
                alive_players = [p for p in all_players if p.alive]
            else:
                alive_players = []
            
            # 현재 턴에서 새로운 발언들 분석 (내 턴이므로 센서 업데이트)
            current_turn = round_number  # 라운드 번호를 턴으로 사용
            board = getattr(self, 'board', None)
            if board is None:
                # 판이 없을 때만 (단독 테스트 등) 직접 분석
                self._ensure_trackers(all_players)
                if discussion_history:
                    self.analyze_new_speeches_since_last_turn(discussion_history, alive_players, current_turn)
            
            # 구조화된 발언 요약을 프롬프트에 추가
            if board is not None:
                recent = "\n".join(f"  {r['speaker']}:{r['pattern']}({r['target'] or ''})" for r in board.log[-15:])
                pol = self.politics(all_players, is_night="Night" in str(game_state) or phase == "night")
                L = self.language
                enhanced_prompt = (f"{_t('npc.recent_title', L)}\n{recent or '  (' + _t('none_yet', L) + ')'}\n\n{board.sensor_block(self.player_name)}\n"
                                   + (f"\n{pol}\n" if pol else "") +
                                   f"{_t('npc.reference_only', L)}\n\n{prompt}")
            elif self.structured_speech_memory:
                speech_summary = self.get_structured_speech_summary(recent_count=15)
                enhanced_prompt = f"{prompt}\n\n{_t('npc.turn_title', self.language)}\n{speech_summary}\n\n{self.sensor_block()}\n\n{_t('npc.use_sensors', self.language)}"
            else:
                enhanced_prompt = prompt
            
            print(f"[{self.player_name}] OurLLMNPC generating...")
            
            # LLM 응답 생성
            response = get_llm_response(self.model_name, enhanced_prompt)
            
            if response == "ERROR: Could not get response":
                # 오류 시 기본 LLM 방식으로 폴백
                response = get_llm_response(self.model_name, prompt)
            
            # thinking 태그 제거
            cleaned_response = self.clean_response(response)
            
            print(f"[{self.player_name}] OurLLMNPC done")
            
            return cleaned_response
            
        except Exception as e:
            print(f"[{self.player_name}] OurLLMNPC generation error: {e}")
            # 오류 시 기본 응답
            try:
                return get_llm_response(self.model_name, prompt)
            except:
                return _t("npc.fallback", self.language)

    def clean_response(self, response):
        """응답에서 thinking 태그 제거"""
        if not response:
            return ""
        
        # <think></think> 또는 <THINK></THINK> 태그와 그 내용을 제거
        cleaned = re.sub(r'<[tT][hH][iI][nN][kK]>.*?</[tT][hH][iI][nN][kK]>', '', response, flags=re.DOTALL)
        
        # 열린 태그만 있는 경우 그 이후 모든 내용 제거
        cleaned = re.sub(r'<[tT][hH][iI][nN][kK]>.*$', '', cleaned, flags=re.DOTALL)
        
        return cleaned.strip()

    def clean_target_name(self, target_name):
        """대상 이름에서 불필요한 문자 제거"""
        if not target_name:
            return target_name
        
        # 대괄호와 그 내용 제거 [model_name] -> ""
        cleaned = re.sub(r'\[.*?\]', '', target_name)
        # 추가 공백 제거
        cleaned = cleaned.strip()
        return cleaned

    def find_target_player(self, target_name, all_players):
        """대상 플레이어를 찾아서 반환"""
        if not target_name or not all_players:
            return None
        
        cleaned_target = self.clean_target_name(target_name)
        
        for player in all_players:
            if player.player_name == cleaned_target:
                return player
        
        return None

    def parse_night_action(self, response, all_players):
        """밤 행동 파싱"""
        if not response:
            return None, None
        
        # 다양한 행동 패턴 매칭
        patterns = [
            # 한국어 패턴
            (r'행동:\s*죽이기\s*([^.\n]+)', 'kill'),
            (r'행동:\s*보호하기\s*([^.\n]+)', 'protect'),
            (r'액션:\s*조사\s*([^.\n]+)', 'investigate'),
            # 영어 패턴
            (r'ACTION:\s*Kill\s*([^.\n]+)', 'kill'),
            (r'ACTION:\s*Protect\s*([^.\n]+)', 'protect'),
            (r'ACTION:\s*Investigate\s*([^.\n]+)', 'investigate'),
        ]
        
        for pattern, action_type in patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            if matches:
                target_name = matches[-1].strip()
                target_player = self.find_target_player(target_name, all_players)
                if target_player:
                    return action_type, target_player
        
        return None, None

    def parse_day_vote(self, response, all_players):
        """낮 투표 파싱"""
        if not response:
            return None
        
        # 투표 패턴 매칭
        patterns = [
            r'투표:\s*([^.\n]+)',
            r'VOTE:\s*([^.\n]+)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, response, re.IGNORECASE)
            if matches:
                target_name = matches[-1].strip()
                target_player = self.find_target_player(target_name, all_players)
                if target_player:
                    return target_player
        
        return None


# 센서 시스템이 사용 불가능한 경우 대체 클래스
class IntegratedSensorSystem:
    """센서 시스템 사용 불가능시 대체용 기본 클래스"""
    
    def __init__(self, player_ref):
        self.player_ref = player_ref
        print(f"[{player_ref.player_name}] basic sensors (sensor module failed to load)")
        
    def get_sensor_data(self, game_state, all_players, discussion_history=""):
        """기본 센서 데이터 반환"""
        return {
            'status': 'basic_fallback',
            'sensors': {
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': False
            },
            'message': '기본 센서 시스템 사용 중'
        } 