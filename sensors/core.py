import json
import re
from typing import Dict, List, Any, Tuple

# Role import 수정
try:
    from player import Role
except ImportError:
    try:
        from .player import Role
    except ImportError:
        # 기본 Role 정의
        from enum import Enum
        class Role(Enum):
            VILLAGER = "Villager"
            MAFIA = "Mafia" 
            POLICE = "Police"
            DOCTOR = "Doctor"

class NewSensorSystem:
    """새로운 간단한 센서 시스템 - 직전 발언 이후 상황 변화 분석"""
    
    def __init__(self, player_ref, get_llm_response_func):
        self.player_ref = player_ref
        self.get_llm_response = get_llm_response_func
        
        # 관계 추적기 초기화 (나중에 플레이어 목록이 정해지면 설정)
        self.relationship_tracker = None
        self.speech_pattern_analyzer = None
        
        # 이전 상태 저장
        self.previous_state = {
            'am_i_under_strong_suspicion': False,
            'do_i_have_critical_unrevealed_info': False,
            'is_majority_vote_target_clear': False,
            'is_my_team_in_critical_danger': False,
            'suspicion_scores': {},  # {플레이어명: 점수}
            
            # 관계 정보 추가
            'my_strongest_ally': None,
            'my_biggest_enemy': None,
            'my_avg_reputation': 0.0,
            'am_i_isolated': False,
            'allies_count': 0,
            'enemies_count': 0
        }
        
        # 역할별 특수 상태
        if self.player_ref.role == Role.POLICE:
            self.previous_state['did_i_find_a_mafia_last_night'] = False
        elif self.player_ref.role == Role.DOCTOR:
            self.previous_state['did_i_save_someone_last_night'] = False
        elif self.player_ref.role == Role.MAFIA:
            self.previous_state['is_mafia_team_exposed'] = False
    
    def initialize_relationship_system(self, all_players_names: List[str]):
        """관계 시스템 초기화 - 게임 시작 시 호출"""
        self.relationship_tracker = create_relationship_tracker(
            self.player_ref.player_name, 
            all_players_names
        )
        self.speech_pattern_analyzer = create_speech_pattern_analyzer(
            self.get_llm_response
        )
        print(f"🤝 {self.player_ref.player_name} relationship tracker ready")
    
    def analyze_situation_change(self, game_state: Dict[str, Any], 
                               all_players: List, 
                               discussion_history: str = "",
                               recent_events: str = "") -> Dict[str, Any]:
        """상황 변화 분석 - 직전 발언 이후 ~ 현재까지 (관계 분석 포함)"""
        
        # 현재 게임 정보 구성
        alive_players = [p.player_name for p in all_players if p.alive]
        
        # 관계 시스템이 초기화되지 않았다면 초기화
        if self.relationship_tracker is None:
            self.initialize_relationship_system(alive_players)
        
        my_recent_speech = self._extract_my_last_speech(discussion_history)
        others_recent_speeches = self._extract_others_speeches_after_mine(discussion_history)
        
        # 발언 패턴 분석 및 관계 업데이트
        relationship_changes = []
        if discussion_history and self.speech_pattern_analyzer and self.relationship_tracker:
            try:
                # 최근 발언들 패턴 분석
                recent_speeches_text = others_recent_speeches
                if recent_speeches_text.strip():
                    analyzed_speeches = self.speech_pattern_analyzer.analyze_speeches(
                        recent_speeches_text, alive_players
                    )
                    structured_outputs = self.speech_pattern_analyzer.get_structured_outputs(analyzed_speeches)
                    
                    # 관계 매트릭스 업데이트
                    if structured_outputs:
                        relationship_result = self.relationship_tracker.update_from_structured_speeches(structured_outputs)
                        relationship_changes = relationship_result.get('updates_made', [])
                        print(f"🔄 relationship update: {len(relationship_changes)} changes")
            except Exception as e:
                print(f"⚠️ relationship analysis error: {e}")
        
        # 분석 프롬프트 생성
        analysis_prompt = self._build_situation_analysis_prompt(
            game_state, alive_players, my_recent_speech, 
            others_recent_speeches, recent_events
        )
        
        # LLM 분석 실행
        try:
            response = self.get_llm_response(analysis_prompt)
            new_state = self._parse_analysis_response(response)
            
            # 관계 정보 추가
            if self.relationship_tracker:
                relationship_data = self.relationship_tracker.get_sensor_data_for_player()
                new_state.update({
                    'my_strongest_ally': relationship_data.get('strongest_ally'),
                    'my_biggest_enemy': relationship_data.get('biggest_enemy'),
                    'my_avg_reputation': relationship_data.get('my_avg_reputation', 0.0),
                    'am_i_isolated': relationship_data.get('am_i_isolated', False),
                    'allies_count': relationship_data.get('allies_count', 0),
                    'enemies_count': relationship_data.get('enemies_count', 0)
                })
            
            # 변화 감지
            changes = self._detect_changes(self.previous_state, new_state)
            
            # 상태 업데이트
            self.previous_state.update(new_state)
            
            return {
                'current_state': new_state,
                'changes_detected': changes,
                'relationship_changes': relationship_changes,
                'analysis_summary': self._generate_summary(new_state, changes)
            }
            
        except Exception as e:
            print(f"❌ sensor analysis error: {e}")
            return self._get_default_state()
    
    def _build_situation_analysis_prompt(self, game_state: Dict[str, Any], 
                                       alive_players: List[str],
                                       my_recent_speech: str,
                                       others_recent_speeches: str,
                                       recent_events: str) -> str:
        """상황 분석용 프롬프트 생성"""
        
        # 이전 상태 정보
        prev_suspicion_info = ""
        if self.previous_state['suspicion_scores']:
            prev_suspicion_info = "\n".join([
                f"  - {player}: {score}점" 
                for player, score in self.previous_state['suspicion_scores'].items()
            ])
        
        # 역할별 특수 정보
        role_specific_question = ""
        if self.player_ref.role == Role.POLICE:
            role_specific_question = """
  (경찰 전용) - 지난 조사로 마피아를 찾아냈는가?: [예/아니오]"""
        elif self.player_ref.role == Role.DOCTOR:
            role_specific_question = """
  (의사 전용) - 지난 밤 누군가를 구했는가?: [예/아니오]"""
        elif self.player_ref.role == Role.MAFIA:
            role_specific_question = """
  (마피아 전용) - 마피아 팀이 노출 위험에 처했는가?: [예/아니오]"""
        
        prompt = f"""[시스템 메시지]
당신은 마피아 게임 상황 분석 AI입니다. 다음 정보를 바탕으로 현재 상황을 분석하고, 지정된 질문들에 정확히 답변해주십시오.

=== 현재 게임 정보 ===
나의 이름: {self.player_ref.player_name}
나의 역할: {self.player_ref.role.value}
현재: {game_state.get('current_day', 1)}일차 {game_state.get('current_phase', 'unknown')} (나의 행동/발언 차례)
생존자: {', '.join(alive_players)} (나 자신 포함)
최근 주요 게임 이벤트: {recent_events if recent_events else "특별한 이벤트 없음"}

=== 나의 이전 내부 상태 (지난 턴 종료 시점) ===
핵심 센서값:
  - 내가 강한 의심을 받고 있었는가?: {self.previous_state.get('am_i_under_strong_suspicion', False)}
  - 내가 공개하지 않은 결정적 정보를 가졌었는가?: {self.previous_state.get('do_i_have_critical_unrevealed_info', False)}
  - 명확한 다수결 투표 대상이 형성되었었는가?: {self.previous_state.get('is_majority_vote_target_clear', False)}
  - 우리 팀이 결정적인 위기 상황이었는가?: {self.previous_state.get('is_my_team_in_critical_danger', False)}{role_specific_question}

주요 플레이어 의심도 (이전):
{prev_suspicion_info if prev_suspicion_info else "  이전 의심도 정보 없음"}

=== 분석 대상 ===
나의 직전 발언: "{my_recent_speech if my_recent_speech else '발언 없음'}"

나의 발언 이후 다른 플레이어들의 발언:
{others_recent_speeches if others_recent_speeches else "다른 플레이어 발언 없음"}

[분석 질문]
위 정보를 종합하여 다음 질문들에 답변해주십시오:

1. 현재 내가 강한 의심을 받고 있는가? (예/아니오)
2. 현재 내가 공개하지 않은 결정적 정보를 가지고 있는가? (예/아니오)
3. 현재 명확한 다수결 투표 대상이 형성되어 있는가? (예/아니오)
4. 현재 우리 팀이 결정적인 위기 상황인가? (예/아니오)
{f"5. (역할별) 해당하는 특수 상황인가? (예/아니오)" if role_specific_question else ""}

6. 현재 각 플레이어에 대한 나의 의심도는? (생존자 중 나를 제외한 각자에 대해 -3~+3 점수)
생존자 목록: {[p for p in alive_players if p != self.player_ref.player_name]}

[요청 답변 형식 (JSON)]
{{
  "am_i_under_strong_suspicion": true/false,
  "do_i_have_critical_unrevealed_info": true/false,
  "is_majority_vote_target_clear": true/false,
  "is_my_team_in_critical_danger": true/false,{f'''
  "role_specific_state": true/false,''' if role_specific_question else ''}
  "suspicion_scores": {{
    "플레이어명": 점수숫자,
    ...
  }}
}}
"""
        
        return prompt
    
    def _extract_my_last_speech(self, discussion_history: str) -> str:
        """토론 기록에서 내 마지막 발언 추출"""
        if not discussion_history:
            return ""
        
        lines = discussion_history.strip().split('\n')
        my_name = self.player_ref.player_name
        
        for line in reversed(lines):
            if line.startswith(f"{my_name}:"):
                return line[len(f"{my_name}:"):].strip()
        
        return ""
    
    def _extract_others_speeches_after_mine(self, discussion_history: str) -> str:
        """내 마지막 발언 이후 다른 플레이어들 발언 추출"""
        if not discussion_history:
            return ""
        
        lines = discussion_history.strip().split('\n')
        my_name = self.player_ref.player_name
        
        # 내 마지막 발언 위치 찾기
        my_last_index = -1
        for i in reversed(range(len(lines))):
            if lines[i].startswith(f"{my_name}:"):
                my_last_index = i
                break
        
        if my_last_index == -1:
            return discussion_history  # 내 발언이 없으면 전체 기록
        
        # 그 이후 발언들 수집
        after_speeches = lines[my_last_index + 1:]
        return '\n'.join(after_speeches)
    
    def _parse_analysis_response(self, llm_response: str) -> Dict[str, Any]:
        """LLM 응답에서 JSON 추출 및 파싱"""
        
        # JSON 블록 찾기
        json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
        if not json_match:
            raise ValueError("JSON 형식을 찾을 수 없습니다")
        
        json_str = json_match.group(0)
        
        try:
            result = json.loads(json_str)
            
            # 필수 필드 확인 및 기본값 설정
            required_bool_fields = [
                'am_i_under_strong_suspicion',
                'do_i_have_critical_unrevealed_info', 
                'is_majority_vote_target_clear',
                'is_my_team_in_critical_danger'
            ]
            
            for field in required_bool_fields:
                if field not in result:
                    result[field] = False
            
            if 'suspicion_scores' not in result:
                result['suspicion_scores'] = {}
            
            return result
            
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 파싱 오류: {e}")
    
    def _detect_changes(self, previous: Dict[str, Any], current: Dict[str, Any]) -> List[str]:
        """이전 상태와 현재 상태 비교하여 변화 감지"""
        changes = []
        
        # 불린 필드 변화 확인
        bool_fields = [
            'am_i_under_strong_suspicion',
            'do_i_have_critical_unrevealed_info',
            'is_majority_vote_target_clear', 
            'is_my_team_in_critical_danger',
            'am_i_isolated'  # 관계 정보 추가
        ]
        
        for field in bool_fields:
            prev_val = previous.get(field, False)
            curr_val = current.get(field, False)
            if prev_val != curr_val:
                status = "활성화" if curr_val else "비활성화"
                changes.append(f"{field}: {status}")
        
        # 의심도 변화 확인
        prev_suspicions = previous.get('suspicion_scores', {})
        curr_suspicions = current.get('suspicion_scores', {})
        
        for player in set(list(prev_suspicions.keys()) + list(curr_suspicions.keys())):
            prev_score = prev_suspicions.get(player, 0)
            curr_score = curr_suspicions.get(player, 0)
            if abs(prev_score - curr_score) >= 1:  # 1점 이상 변화
                changes.append(f"{player} 의심도: {prev_score} → {curr_score}")
        
        # 관계 변화 확인
        relationship_fields = [
            ('my_strongest_ally', '가장 강한 동맹'),
            ('my_biggest_enemy', '가장 큰 적'),
        ]
        
        for field, korean_name in relationship_fields:
            prev_val = previous.get(field)
            curr_val = current.get(field)
            if prev_val != curr_val:
                changes.append(f"{korean_name}: {prev_val} → {curr_val}")
        
        # 평판 점수 변화 (0.5점 이상)
        prev_reputation = previous.get('my_avg_reputation', 0.0)
        curr_reputation = current.get('my_avg_reputation', 0.0)
        if abs(prev_reputation - curr_reputation) >= 0.5:
            changes.append(f"평균 평판: {prev_reputation:.1f} → {curr_reputation:.1f}")
        
        return changes
    
    def _generate_summary(self, current_state: Dict[str, Any], changes: List[str]) -> str:
        """현재 상황 요약 생성"""
        
        active_alerts = []
        for key, value in current_state.items():
            if key in ['suspicion_scores', 'my_strongest_ally', 'my_biggest_enemy', 
                      'my_avg_reputation', 'allies_count', 'enemies_count']:
                continue
            if value is True:
                active_alerts.append(key)
        
        summary_parts = []
        
        if active_alerts:
            summary_parts.append(f"활성 경고: {len(active_alerts)}개")
        
        if changes:
            summary_parts.append(f"상황 변화: {len(changes)}건")
        
        high_suspicion_players = [
            player for player, score in current_state.get('suspicion_scores', {}).items() 
            if score >= 2
        ]
        if high_suspicion_players:
            summary_parts.append(f"고의심 대상: {len(high_suspicion_players)}명")
        
        # 관계 정보 추가
        if current_state.get('am_i_isolated'):
            summary_parts.append("관계: 고립상태")
        elif current_state.get('my_strongest_ally'):
            summary_parts.append(f"동맹: {current_state['my_strongest_ally']}")
        
        if current_state.get('my_biggest_enemy'):
            summary_parts.append(f"적: {current_state['my_biggest_enemy']}")
        
        return " | ".join(summary_parts) if summary_parts else "상황 안정"
    
    def _get_default_state(self) -> Dict[str, Any]:
        """오류 시 기본 상태 반환"""
        return {
            'current_state': {
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': False,
                'suspicion_scores': {},
                'my_strongest_ally': None,
                'my_biggest_enemy': None,
                'my_avg_reputation': 0.0,
                'am_i_isolated': False,
                'allies_count': 0,
                'enemies_count': 0
            },
            'changes_detected': [],
            'relationship_changes': [],
            'analysis_summary': "분석 오류 - 기본 상태"
        }
    
    def get_current_state(self) -> Dict[str, Any]:
        """현재 센서 상태 반환"""
        return self.previous_state.copy()
    
    def get_priority_alerts(self) -> List[str]:
        """우선순위 경고 사항 반환"""
        alerts = []
        
        if self.previous_state.get('is_my_team_in_critical_danger'):
            alerts.append("팀 위기 상황")
            
        if self.previous_state.get('am_i_under_strong_suspicion'):
            alerts.append("강한 의심 받는 중")
            
        if self.previous_state.get('do_i_have_critical_unrevealed_info'):
            alerts.append("중요 정보 공개 필요")
            
        if self.previous_state.get('is_majority_vote_target_clear'):
            alerts.append("투표 대상 명확화됨")
        
        # 관계 관련 경고 추가
        if self.previous_state.get('am_i_isolated'):
            alerts.append("관계: 고립 상태")
        
        if self.previous_state.get('my_biggest_enemy'):
            alerts.append(f"주의: {self.previous_state['my_biggest_enemy']}와 적대관계")
        
        return alerts
    
    def get_relationship_summary(self) -> Dict[str, Any]:
        """현재 관계 상황 요약"""
        if not self.relationship_tracker:
            return {"error": "관계 추적기가 초기화되지 않음"}
        
        return {
            'strongest_ally': self.previous_state.get('my_strongest_ally'),
            'biggest_enemy': self.previous_state.get('my_biggest_enemy'),
            'avg_reputation': self.previous_state.get('my_avg_reputation', 0.0),
            'isolated': self.previous_state.get('am_i_isolated', False),
            'allies_count': self.previous_state.get('allies_count', 0),
            'enemies_count': self.previous_state.get('enemies_count', 0)
        }


def create_new_sensor_system(player_ref, get_llm_response_func) -> NewSensorSystem:
    """새로운 센서 시스템 생성 함수"""
    return NewSensorSystem(player_ref, get_llm_response_func)

class SpeechPatternAnalyzer:
    """발언 패턴 구조화 분석기"""
    
    def __init__(self, get_llm_response_func):
        self.get_llm_response = get_llm_response_func
        # SpeechPatterns 클래스 사용
        self.patterns = SpeechPatterns()
        
        # 발언 컨텍스트 저장소 추가
        self.speech_context_storage = SpeechContextStorage()
    
    def analyze_speeches(self, discussion_history: str, alive_players: List[str]) -> List[Dict[str, Any]]:
        """토론 기록의 모든 발언을 패턴별로 분석하고 컨텍스트 저장"""
        
        if not discussion_history.strip():
            return []
        
        # 발언들을 개별적으로 분리
        speeches = self._parse_speeches(discussion_history)
        
        # 각 발언을 패턴 분석
        analyzed_speeches = []
        for speech in speeches:
            pattern_result = self._analyze_single_speech(speech, alive_players)
            if pattern_result:
                analyzed_speeches.append(pattern_result)
                
                # 컨텍스트 저장소에 추가
                self.speech_context_storage.add_speech_context(
                    speaker=pattern_result['speaker'],
                    original_content=pattern_result['original_content'],
                    pattern=pattern_result['pattern'],
                    parameter=pattern_result.get('parameter'),
                    structured_output=pattern_result['structured_output']
                )
        
        return analyzed_speeches
    
    def _parse_speeches(self, discussion_history: str) -> List[Dict[str, str]]:
        """토론 기록을 개별 발언으로 분리"""
        speeches = []
        lines = discussion_history.strip().split('\n')
        
        for line in lines:
            if ':' in line:
                speaker, content = line.split(':', 1)
                speeches.append({
                    'speaker': speaker.strip(),
                    'content': content.strip(),
                    'raw_line': line
                })
        
        return speeches
    
    def _analyze_single_speech(self, speech: Dict[str, str], alive_players: List[str]) -> Dict[str, Any]:
        """단일 발언의 패턴 분석"""
        
        speaker = speech['speaker']
        content = speech['content']
        
        # 분석 프롬프트 생성
        analysis_prompt = self._build_pattern_analysis_prompt(speaker, content, alive_players)
        
        try:
            response = self.get_llm_response(analysis_prompt)
            result = self._parse_pattern_response(response)
            
            # 원본 정보 추가
            result['speaker'] = speaker
            result['original_content'] = content
            result['raw_line'] = speech['raw_line']
            
            return result
            
        except Exception as e:
            print(f"❌ speech pattern analysis error: {e}")
            return {
                'speaker': speaker,
                'original_content': content,
                'raw_line': speech['raw_line'],
                'pattern': 'NEUTRAL',
                'parameter': None,
                'structured_output': f"{speaker}:NEUTRAL()"
            }
    
    def _build_pattern_analysis_prompt(self, speaker: str, content: str, alive_players: List[str]) -> str:
        """패턴 분석용 프롬프트 생성"""
        
        # SpeechPatterns 클래스에서 패턴 정보 가져오기
        pattern_summary = SpeechPatterns.get_pattern_summary()
        validation_rules = SpeechPatterns.get_parameter_validation_rules()
        
        # 검증 규칙을 문자열로 변환
        validation_text = []
        for pattern, rule in validation_rules.items():
            validation_text.append(f"• {pattern}(대상) → 대상: {rule}")
        validation_rules_str = "\n".join(validation_text)
        
        prompt = f"""[시스템 메시지]
마피아 게임 발언 패턴 분석 AI입니다. 주어진 발언을 정확한 패턴 함수로 분류해주십시오.

=== 발언 정보 ===
발언자: {speaker}
발언 내용: "{content}"
생존 플레이어: {', '.join(alive_players)}

=== 사용 가능한 패턴 함수 ===
{pattern_summary}

[매개변수 사용 규칙 - 반드시 준수]
{validation_rules_str}

[분석 지침]
1. 발언의 주요 의도를 파악하여 가장 적합한 패턴 함수를 선택하십시오
2. 매개변수는 반드시 위의 규칙에 명시된 값만 사용하십시오
3. 구조화된 출력은 반드시 "발언자:패턴함수(매개변수)" 형식을 따르십시오

[요청 답변 형식 (JSON)]
{{
  "pattern": "패턴명",
  "parameter": "규칙에 명시된 매개변수값 또는 null",
  "structured_output": "발언자:패턴함수(매개변수)"
}}

예시:
- "Alex가 정말 의심스럽다" → {{"pattern": "ATTACK", "parameter": "Alex", "structured_output": "{speaker}:ATTACK(Alex)"}}
- "나는 의사이고 어제 Kelly를 보호했다" → {{"pattern": "REVEAL", "parameter": "ROLE", "structured_output": "{speaker}:REVEAL(ROLE)"}}
- "현재 상황이 복잡하다" → {{"pattern": "ANALYSIS", "parameter": "SITUATION", "structured_output": "{speaker}:ANALYSIS(SITUATION)"}}
"""
        
        return prompt
    
    def _parse_pattern_response(self, llm_response: str) -> Dict[str, Any]:
        """LLM 응답에서 패턴 정보 추출"""
        
        # JSON 블록 찾기
        json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
        if not json_match:
            raise ValueError("JSON 형식을 찾을 수 없습니다")
        
        json_str = json_match.group(0)
        
        try:
            result = json.loads(json_str)
            
            # 필수 필드 확인 및 기본값 설정
            if 'pattern' not in result:
                result['pattern'] = 'NEUTRAL'
            if 'parameter' not in result:
                result['parameter'] = None
            if 'structured_output' not in result:
                # 구조화된 출력 자동 생성
                pattern = result['pattern']
                param = result['parameter']
                if param and param != "null":
                    result['structured_output'] = f"SPEAKER:{pattern}({param})"
                else:
                    result['structured_output'] = f"SPEAKER:{pattern}()"
            
            return result
            
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 파싱 오류: {e}")
    
    def get_structured_outputs(self, analyzed_speeches: List[Dict[str, Any]]) -> List[str]:
        """구조화된 출력 형식만 추출"""
        structured_outputs = []
        
        for speech in analyzed_speeches:
            structured = speech.get('structured_output', '')
            if structured:
                structured_outputs.append(structured)
        
        return structured_outputs
    
    def get_pattern_functions_documentation(self) -> str:
        """패턴 함수 설명서 반환 - SpeechPatterns 클래스 사용"""
        return SpeechPatterns.get_documentation()
    
    def suggest_npc_patterns(self, sensor_data: Dict[str, Any], alive_players: List[str]) -> List[Dict[str, Any]]:
        """NPC 발언용 패턴 추천 - SpeechPatterns 클래스 사용"""
        return SpeechPatterns.suggest_patterns_for_npc(sensor_data, alive_players)
    
    def suggest_best_pattern_for_situation(self, sensor_data: Dict[str, Any], 
                                         alive_players: List[str],
                                         current_discussion: str = "",
                                         my_goal: str = "survive") -> Dict[str, Any]:
        """센서 데이터를 바탕으로 LLM이 최적의 발언 패턴을 선택"""
        
        # 사용 가능한 패턴들 가져오기
        available_patterns = SpeechPatterns.suggest_patterns_for_npc(sensor_data, alive_players)
        
        # LLM 선택 프롬프트 생성
        selection_prompt = self._build_pattern_selection_prompt(
            sensor_data, alive_players, available_patterns, current_discussion, my_goal
        )
        
        try:
            response = self.get_llm_response(selection_prompt)
            result = self._parse_pattern_selection_response(response)
            
            # 선택된 패턴 정보 보강
            if result.get('selected_pattern'):
                pattern_name = result['selected_pattern']
                pattern_info = SpeechPatterns.get_pattern_info(pattern_name)
                result['pattern_info'] = pattern_info
                result['available_patterns'] = available_patterns
            
            return result
            
        except Exception as e:
            print(f"❌ pattern selection error: {e}")
            # 기본 패턴 반환
            return {
                'selected_pattern': 'NEUTRAL',
                'selected_parameter': None,
                'reasoning': '오류로 인한 기본 패턴 선택',
                'confidence': 0.5,
                'structured_output': f"{sensor_data.get('my_name', 'Player')}:NEUTRAL()"
            }
    
    def _build_pattern_selection_prompt(self, sensor_data: Dict[str, Any], 
                                      alive_players: List[str],
                                      available_patterns: List[Dict[str, Any]],
                                      current_discussion: str,
                                      my_goal: str) -> str:
        """패턴 선택용 프롬프트 생성"""
        
        my_name = sensor_data.get('my_name', 'Player')
        
        # 센서 상태 요약
        sensor_summary = []
        key_sensors = [
            ('am_i_under_strong_suspicion', '강한 의심을 받는 중'),
            ('do_i_have_critical_unrevealed_info', '중요 정보 보유'),
            ('is_majority_vote_target_clear', '투표 대상 명확'),
            ('is_my_team_in_critical_danger', '팀 위기 상황'),
            ('am_i_isolated', '관계상 고립'),
        ]
        
        for key, description in key_sensors:
            if sensor_data.get(key, False):
                sensor_summary.append(f"✓ {description}")
        
        if not sensor_summary:
            sensor_summary.append("• 특별한 위기 상황 없음")
        
        # 관계 정보 요약
        relationship_info = []
        if sensor_data.get('my_strongest_ally'):
            relationship_info.append(f"가장 친한 사람: {sensor_data['my_strongest_ally']}")
        if sensor_data.get('my_biggest_enemy'):
            relationship_info.append(f"가장 적대적인 사람: {sensor_data['my_biggest_enemy']}")
        
        avg_rep = sensor_data.get('my_avg_reputation', 0.0)
        relationship_info.append(f"평균 평판: {avg_rep:.2f}")
        
        # 사용 가능한 패턴들 정리
        pattern_options = []
        for i, pattern in enumerate(available_patterns, 1):
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(pattern['priority'], "⚪")
            pattern_options.append(
                f"{i}. {priority_emoji} {pattern['pattern']} (우선순위: {pattern['priority']})\n"
                f"   사용 가능한 매개변수: {pattern['suggested_params']}\n"
                f"   추천 이유: {pattern['reason']}"
            )
        
        prompt = f"""[시스템 메시지]
당신은 마피아 게임에서 플레이어 '{my_name}'의 전략 AI입니다. 
현재 상황을 분석하고 가장 적절한 발언 패턴을 선택해주십시오.

=== 현재 상황 분석 ===
나의 이름: {my_name}
생존자: {', '.join(alive_players)}
나의 목표: {my_goal}

센서 감지 상황:
{chr(10).join(sensor_summary)}

관계 상황:
{chr(10).join(relationship_info) if relationship_info else "관계 정보 없음"}

=== 최근 토론 상황 ===
{current_discussion if current_discussion.strip() else "토론 기록 없음"}

=== 사용 가능한 발언 패턴 (우선순위 순) ===
{chr(10).join(pattern_options)}

[선택 지침]
1. 현재 센서 상황을 우선적으로 고려하십시오
2. 관계 정보를 바탕으로 전략적 선택을 하십시오
3. 패턴의 우선순위를 참고하되, 상황에 따라 유연하게 판단하십시오
4. 매개변수는 반드시 제시된 옵션 중에서만 선택하십시오

[요청 답변 형식 (JSON)]
{{
  "selected_pattern": "선택한패턴명",
  "selected_parameter": "선택한매개변수 또는 null",
  "reasoning": "선택한 이유 (한 문장)",
  "confidence": 신뢰도점수(0.0~1.0),
  "structured_output": "{my_name}:패턴명(매개변수)"
}}

예시:
- 강한 의심을 받는 상황 → {{"selected_pattern": "DEFEND", "selected_parameter": "{my_name}", "reasoning": "의심을 받고 있어 자기 방어가 필요", "confidence": 0.8, "structured_output": "{my_name}:DEFEND({my_name})"}}
- 정보 공개가 필요한 상황 → {{"selected_pattern": "REVEAL", "selected_parameter": "INFO", "reasoning": "중요한 정보를 공개하여 상황을 유리하게 전환", "confidence": 0.9, "structured_output": "{my_name}:REVEAL(INFO)"}}
"""
        
        return prompt
    
    def _parse_pattern_selection_response(self, llm_response: str) -> Dict[str, Any]:
        """LLM 패턴 선택 응답 파싱"""
        
        # JSON 블록 찾기
        json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
        if not json_match:
            raise ValueError("JSON 형식을 찾을 수 없습니다")
        
        json_str = json_match.group(0)
        
        try:
            result = json.loads(json_str)
            
            # 필수 필드 확인 및 기본값 설정
            required_fields = {
                'selected_pattern': 'NEUTRAL',
                'selected_parameter': None,
                'reasoning': '기본 선택',
                'confidence': 0.5,
                'structured_output': 'Player:NEUTRAL()'
            }
            
            for field, default_value in required_fields.items():
                if field not in result:
                    result[field] = default_value
            
            # 신뢰도 범위 확인
            if not (0.0 <= result['confidence'] <= 1.0):
                result['confidence'] = 0.5
            
            return result
            
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON 파싱 오류: {e}")
    
    def get_attack_context_for_player(self, target_player: str, recent_turns: int = 5) -> Dict[str, Any]:
        """특정 플레이어에 대한 공격/의심 발언들 추출"""
        
        attack_patterns = ['ATTACK', 'VOTE_PROPOSE']
        attacks = []
        
        if target_player in self.speech_context_storage.player_mentions:
            # 최근 발언들만 확인
            recent_indices = self.speech_context_storage.player_mentions[target_player][-recent_turns:]
            
            for speech_id in recent_indices:
                speech = self.speech_context_storage.speech_history[speech_id]
                if speech['pattern'] in attack_patterns:
                    attacks.append({
                        'speaker': speech['speaker'],
                        'original_content': speech['original_content'],
                        'pattern': speech['pattern'],
                        'structured_output': speech['structured_output'],
                        'timestamp': speech['timestamp']
                    })
        
        return {
            'target_player': target_player,
            'attacks': attacks,
            'attack_count': len(attacks),
            'main_accusers': list(set([attack['speaker'] for attack in attacks]))
        }
    
    def get_defense_context_for_player(self, target_player: str, recent_turns: int = 5) -> Dict[str, Any]:
        """특정 플레이어에 대한 방어/옹호 발언들 추출"""
        
        defense_patterns = ['DEFEND', 'ALLIANCE']
        defenses = []
        
        if target_player in self.speech_context_storage.player_mentions:
            # 최근 발언들만 확인
            recent_indices = self.speech_context_storage.player_mentions[target_player][-recent_turns:]
            
            for speech_id in recent_indices:
                speech = self.speech_context_storage.speech_history[speech_id]
                if speech['pattern'] in defense_patterns:
                    defenses.append({
                        'speaker': speech['speaker'],
                        'original_content': speech['original_content'],
                        'pattern': speech['pattern'],
                        'structured_output': speech['structured_output'],
                        'timestamp': speech['timestamp']
                    })
        
        return {
            'target_player': target_player,
            'defenses': defenses,
            'defense_count': len(defenses),
            'main_defenders': list(set([defense['speaker'] for defense in defenses]))
        }
    
    def generate_contextual_speech_from_pattern(self, pattern_selection, current_situation, 
                                              my_name: str, speech_style="natural"):
        """컨텍스트를 고려한 발언 생성"""
        try:
            selected_pattern = pattern_selection['selected_pattern']
            selected_parameter = pattern_selection['selected_parameter']
            reasoning = pattern_selection['reasoning']
            
            # 방어 패턴인 경우 공격 컨텍스트 추가
            context_info = ""
            if selected_pattern == 'DEFEND' and selected_parameter == my_name:
                attack_context = self.get_attack_context_for_player(my_name)
                if attack_context['attacks']:
                    context_info = f"\n\n나에 대한 최근 의심/공격 발언들:\n"
                    for attack in attack_context['attacks']:
                        context_info += f"- {attack['speaker']}: \"{attack['original_content']}\"\n"
                    context_info += f"\n위 발언들에 대해 적절히 해명/방어하는 발언을 생성하세요."
            
            # 공격 패턴인 경우 기존 공격 컨텍스트 확인
            elif selected_pattern == 'ATTACK' and selected_parameter in self.speech_context_storage.get_all_mentioned_players():
                existing_attacks = self.get_attack_context_for_player(selected_parameter)
                if existing_attacks['attacks']:
                    context_info = f"\n\n{selected_parameter}에 대한 기존 의심 발언들:\n"
                    for attack in existing_attacks['attacks']:
                        context_info += f"- {attack['speaker']}: \"{attack['original_content']}\"\n"
                    context_info += f"\n이를 참고하여 {selected_parameter}를 의심하는 발언을 생성하세요."
            
            # 발언 생성 프롬프트 작성
            prompt = f"""
게임 상황: {current_situation}

선택된 발언 패턴: {selected_pattern}({selected_parameter})
선택 이유: {reasoning}
{context_info}

이제 위 패턴을 바탕으로 실제 발언을 생성해주세요.

규칙:
1. 선택된 패턴에 맞는 자연스러운 발언을 생성하세요
2. 발언 스타일: {speech_style}
3. 매개변수({selected_parameter})를 적절히 활용하세요
4. 한국어로 자연스럽게 작성하세요
5. 발언만 작성하고 다른 설명은 하지 마세요
6. 컨텍스트 정보가 있다면 이를 고려해서 구체적으로 답변하세요

발언:"""

            # LLM 호출
            response = self.get_llm_response(prompt)
            
            # 발언 추출 (발언만 남기고 불필요한 부분 제거)
            speech = response.strip()
            if speech.startswith('"') and speech.endswith('"'):
                speech = speech[1:-1]
            
            return speech
            
        except Exception as e:
            print(f"speech generation error: {e}")
            return f"죄송합니다. 지금은 말할 말이 없습니다."

    def generate_speech_from_pattern(self, pattern_selection, current_situation, speech_style="natural"):
        """패턴 선택 결과를 기반으로 실제 발언을 생성합니다 (기본 버전)"""
        
        try:
            # LLM용 프롬프트 구성
            prompt = f"""게임 상황: {current_situation}

선택된 패턴: {pattern_selection['selected_pattern']}
매개변수: {pattern_selection['selected_parameter']}
선택 이유: {pattern_selection['reasoning']}

위 패턴과 상황을 바탕으로 자연스러운 한국어 발언을 생성해주세요.

발언 생성 규칙:
1. 한국어로 자연스럽게 작성
2. 선택된 패턴의 의도를 반영
3. 현재 상황에 적합한 톤
4. 간결하고 명확하게 (1-2문장)
5. 따옴표 없이 발언 내용만 반환

발언:"""

            # LLM 호출
            response = self.get_llm_response(prompt)
            
            # 응답에서 발언 내용 추출
            generated_speech = response.strip().strip('"').strip("'")
            
            return generated_speech
            
        except Exception as e:
            return f"발언 생성 중 오류가 발생했습니다: {str(e)}"

class SpeechContextStorage:
    """발언 컨텍스트 저장 및 관리 시스템"""
    
    def __init__(self):
        # 발언 히스토리 저장
        self.speech_history = []
        # 플레이어별 언급 인덱스
        self.player_mentions = {}
    
    def add_speech_context(self, speaker: str, original_content: str, 
                          pattern: str, parameter: str = None, 
                          structured_output: str = ""):
        """발언 컨텍스트 추가"""
        
        context_entry = {
            'id': len(self.speech_history),
            'speaker': speaker,
            'original_content': original_content,
            'pattern': pattern,
            'parameter': parameter,
            'structured_output': structured_output,
            'timestamp': len(self.speech_history)  # 순서 기반 타임스탬프
        }
        
        self.speech_history.append(context_entry)
        
        # 플레이어 언급 인덱싱
        if parameter and self._is_player_name(parameter):
            if parameter not in self.player_mentions:
                self.player_mentions[parameter] = []
            self.player_mentions[parameter].append(context_entry['id'])
    
    def _is_player_name(self, parameter: str) -> bool:
        """매개변수가 플레이어명인지 확인"""
        # ALL, ROLE, INFO, SITUATION 등 키워드가 아닌 경우 플레이어명으로 간주
        keywords = ['ALL', 'ROLE', 'INFO', 'DEDUCTION', 'SITUATION', 'BEHAVIOR', 'LOGIC']
        return parameter not in keywords and parameter is not None
    
    def get_attacks_against_player(self, target_player: str, recent_turns: int = 5) -> Dict[str, Any]:
        """특정 플레이어에 대한 공격/의심 발언들 추출"""
        
        attack_patterns = ['ATTACK', 'VOTE_PROPOSE']
        attacks = []
        
        if target_player in self.player_mentions:
            # 최근 발언들만 확인
            recent_indices = self.player_mentions[target_player][-recent_turns:]
            
            for speech_id in recent_indices:
                speech = self.speech_history[speech_id]
                if speech['pattern'] in attack_patterns:
                    attacks.append({
                        'speaker': speech['speaker'],
                        'original_content': speech['original_content'],
                        'pattern': speech['pattern'],
                        'structured_output': speech['structured_output'],
                        'timestamp': speech['timestamp']
                    })
        
        return {
            'target_player': target_player,
            'attacks': attacks,
            'attack_count': len(attacks),
            'main_accusers': list(set([attack['speaker'] for attack in attacks]))
        }
    
    def get_defenses_for_player(self, target_player: str, recent_turns: int = 5) -> Dict[str, Any]:
        """특정 플레이어에 대한 방어/옹호 발언들 추출"""
        
        defense_patterns = ['DEFEND', 'ALLIANCE']
        defenses = []
        
        if target_player in self.player_mentions:
            # 최근 발언들만 확인
            recent_indices = self.player_mentions[target_player][-recent_turns:]
            
            for speech_id in recent_indices:
                speech = self.speech_history[speech_id]
                if speech['pattern'] in defense_patterns:
                    defenses.append({
                        'speaker': speech['speaker'],
                        'original_content': speech['original_content'],
                        'pattern': speech['pattern'],
                        'structured_output': speech['structured_output'],
                        'timestamp': speech['timestamp']
                    })
        
        return {
            'target_player': target_player,
            'defenses': defenses,
            'defense_count': len(defenses),
            'main_defenders': list(set([defense['speaker'] for defense in defenses]))
        }
    
    def get_all_mentioned_players(self) -> List[str]:
        """언급된 모든 플레이어 목록 반환"""
        return list(self.player_mentions.keys())
    
    def get_player_interaction_summary(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어와의 상호작용 요약"""
        attacks = self.get_attacks_against_player(target_player)
        defenses = self.get_defenses_for_player(target_player)
        
        return {
            'player': target_player,
            'total_mentions': len(self.player_mentions.get(target_player, [])),
            'attacks': attacks,
            'defenses': defenses,
            'net_sentiment': defenses['defense_count'] - attacks['attack_count']
        }
    
    def clear_old_context(self, keep_recent: int = 20):
        """오래된 컨텍스트 정리 (메모리 관리)"""
        if len(self.speech_history) <= keep_recent:
            return
        
        # 최근 발언들만 유지
        self.speech_history = self.speech_history[-keep_recent:]
        
        # 인덱스 재구성
        self.player_mentions = {}
        for i, speech in enumerate(self.speech_history):
            if speech.get('parameter') and self._is_player_name(speech['parameter']):
                player = speech['parameter']
                if player not in self.player_mentions:
                    self.player_mentions[player] = []
                self.player_mentions[player].append(i)

class SpeechPatterns:
    """발언 패턴 정의 - 분석과 생성 양쪽에서 사용"""
    
    PATTERNS = {
        'ATTACK': {
            'format': 'ATTACK(대상)',
            'description': '특정 플레이어를 의심하거나 비난하는 발언',
            'parameter': '의심/공격하는 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'ATTACK(Alex) - Alex를 의심한다고 발언',
            'usage_context': '상대방을 의심할 때, 공격적 발언 시'
        },
        'DEFEND': {
            'format': 'DEFEND(대상)', 
            'description': '특정 플레이어를 옹호하거나 방어하는 발언',
            'parameter': '옹호/방어하는 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'DEFEND(Kelly) - Kelly를 옹호하는 발언',
            'usage_context': '누군가를 보호하고 싶을 때, 의심을 받는 사람을 도울 때'
        },
        'QUESTION': {
            'format': 'QUESTION(대상)',
            'description': '특정 플레이어에게 질문하거나 의견을 구하는 발언',
            'parameter': '질문 대상 플레이어명 (전체 질문시 ALL)',
            'parameter_type': 'player_name_or_all',
            'example': 'QUESTION(Drew) - Drew에게 질문',
            'usage_context': '정보가 필요할 때, 상대방 의도를 파악하고 싶을 때'
        },
        'REVEAL': {
            'format': 'REVEAL(정보타입)',
            'description': '중요한 정보나 역할, 추론을 공개하는 발언',
            'parameter': 'ROLE(역할공개), INFO(정보공개), DEDUCTION(추론공개)',
            'parameter_type': 'info_type',
            'parameter_options': ['ROLE', 'INFO', 'DEDUCTION'],
            'example': 'REVEAL(ROLE) - 자신의 역할 공개',
            'usage_context': '위기 상황에서 역할 공개, 중요한 정보 공유 시'
        },
        'VOTE_PROPOSE': {
            'format': 'VOTE_PROPOSE(대상)',
            'description': '투표 대상을 제안하거나 투표 의도를 밝히는 발언',
            'parameter': '투표 제안 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'VOTE_PROPOSE(Indigo) - Indigo 투표 제안',
            'usage_context': '투표 시간에, 의심스러운 대상을 제거하고 싶을 때'
        },
        'ALLIANCE': {
            'format': 'ALLIANCE(대상)',
            'description': '특정 플레이어와의 협력이나 동맹을 제안하는 발언',
            'parameter': '동맹 제안 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'ALLIANCE(Quinn) - Quinn과 동맹 제안',
            'usage_context': '신뢰할 수 있는 플레이어와 협력하고 싶을 때'
        },
        'ANALYSIS': {
            'format': 'ANALYSIS(주제)',
            'description': '게임 상황이나 플레이어 행동을 분석하는 발언',
            'parameter': 'SITUATION(상황분석), BEHAVIOR(행동분석), LOGIC(논리분석)',
            'parameter_type': 'analysis_type',
            'parameter_options': ['SITUATION', 'BEHAVIOR', 'LOGIC'],
            'example': 'ANALYSIS(SITUATION) - 현재 상황 분석',
            'usage_context': '게임 상황을 정리하고 싶을 때, 논리적 추론을 제시할 때'
        },
        'NEUTRAL': {
            'format': 'NEUTRAL()',
            'description': '일반적인 토론이나 중립적 의견을 제시하는 발언',
            'parameter': '없음 (빈 괄호)',
            'parameter_type': 'none',
            'example': 'NEUTRAL() - 일반적인 대화',
            'usage_context': '특별한 의도 없이 대화 참여, 분위기 조성'
        }
    }
    
    @classmethod
    def get_pattern_list(cls) -> List[str]:
        """패턴 함수 목록 반환"""
        return [info['format'] for info in cls.PATTERNS.values()]
    
    @classmethod
    def get_pattern_summary(cls) -> str:
        """패턴 함수 요약 문자열 반환"""
        return ", ".join(cls.get_pattern_list())
    
    @classmethod
    def get_pattern_info(cls, pattern_name: str) -> Dict[str, Any]:
        """특정 패턴 정보 반환"""
        return cls.PATTERNS.get(pattern_name, {})
    
    @classmethod
    def get_patterns_by_context(cls, context: str) -> List[str]:
        """사용 맥락에 따른 패턴 필터링"""
        matching_patterns = []
        for pattern_name, info in cls.PATTERNS.items():
            if context.lower() in info.get('usage_context', '').lower():
                matching_patterns.append(pattern_name)
        return matching_patterns
    
    @classmethod
    def get_parameter_validation_rules(cls) -> Dict[str, str]:
        """매개변수 검증 규칙 반환"""
        rules = {}
        for pattern_name, info in cls.PATTERNS.items():
            param_type = info.get('parameter_type', 'none')
            if param_type == 'player_name':
                rules[pattern_name] = "생존 플레이어명만 가능"
            elif param_type == 'player_name_or_all':
                rules[pattern_name] = "생존 플레이어명 또는 'ALL'만 가능"
            elif param_type == 'info_type':
                options = info.get('parameter_options', [])
                rules[pattern_name] = f"{', '.join(options)}만 가능"
            elif param_type == 'analysis_type':
                options = info.get('parameter_options', [])
                rules[pattern_name] = f"{', '.join(options)}만 가능"
            else:
                rules[pattern_name] = "매개변수 없음 (빈 괄호)"
        return rules
    
    @classmethod
    def get_documentation(cls) -> str:
        """패턴 함수 설명서 반환"""
        docs = ["=== 발언 패턴 함수 설명서 ===\n"]
        
        for pattern, info in cls.PATTERNS.items():
            docs.append(f"📝 {info['format']}")
            docs.append(f"   설명: {info['description']}")
            docs.append(f"   매개변수: {info['parameter']}")
            docs.append(f"   예시: {info['example']}")
            docs.append(f"   사용 맥락: {info['usage_context']}")
            docs.append("")
        
        return "\n".join(docs)
    
    @classmethod
    def suggest_patterns_for_npc(cls, sensor_data: Dict[str, Any], alive_players: List[str]) -> List[Dict[str, Any]]:
        """센서 데이터 기반 NPC 발언 패턴 추천"""
        suggestions = []
        
        # 예시: 센서 데이터에 따른 패턴 추천 로직
        if sensor_data.get('am_i_under_strong_suspicion', False):
            suggestions.append({
                'pattern': 'DEFEND',
                'priority': 'high',
                'suggested_params': [sensor_data.get('my_name', 'self')],
                'reason': '강한 의심을 받고 있어 자기 방어 필요'
            })
            suggestions.append({
                'pattern': 'ATTACK', 
                'priority': 'medium',
                'suggested_params': alive_players,
                'reason': '의심을 다른 대상으로 돌리기'
            })
        
        if sensor_data.get('do_i_have_critical_unrevealed_info', False):
            suggestions.append({
                'pattern': 'REVEAL',
                'priority': 'high', 
                'suggested_params': ['INFO', 'DEDUCTION'],
                'reason': '중요한 정보 공개가 필요한 상황'
            })
        
        if sensor_data.get('is_majority_vote_target_clear', False):
            suggestions.append({
                'pattern': 'VOTE_PROPOSE',
                'priority': 'medium',
                'suggested_params': alive_players,
                'reason': '투표 대상이 명확해진 상황'
            })
        
        # 기본 패턴들
        suggestions.extend([
            {
                'pattern': 'QUESTION',
                'priority': 'low',
                'suggested_params': alive_players + ['ALL'],
                'reason': '정보 수집용 기본 패턴'
            },
            {
                'pattern': 'ANALYSIS',
                'priority': 'low',
                'suggested_params': ['SITUATION', 'BEHAVIOR', 'LOGIC'],
                'reason': '상황 분석용 기본 패턴'
            }
        ])
        
        return suggestions

def create_speech_pattern_analyzer(get_llm_response_func) -> SpeechPatternAnalyzer:
    """발언 패턴 분석기 생성 함수"""
    return SpeechPatternAnalyzer(get_llm_response_func)

class RelationshipTracker:
    """플레이어 간 관계 추적 및 분석 시스템"""
    
    def __init__(self, my_name: str, all_players: List[str]):
        self.my_name = my_name
        self.all_players = all_players
        
        # 관계 매트릭스 초기화 (발언자 → 대상)
        self.relationship_matrix = {}
        for speaker in all_players:
            self.relationship_matrix[speaker] = {}
            for target in all_players:
                if speaker != target:  # 자기 자신 제외
                    self.relationship_matrix[speaker][target] = 0.0
        
        # 패턴별 점수 가중치
        self.pattern_weights = {
            'ATTACK': -1.0,
            'DEFEND': +1.0,
            'VOTE_PROPOSE': -1.5,
            'ALLIANCE': +2.0,
            'QUESTION': +0.2,  # 관심/소통 의미
            'REVEAL': 0.0,     # 중립적
            'ANALYSIS': 0.0,   # 중립적
            'NEUTRAL': 0.0     # 중립적
        }
        
        # 관계 히스토리 (디버깅/분석용)
        self.relationship_history = []
    
    def update_from_structured_speeches(self, structured_speeches: List[str]) -> Dict[str, Any]:
        """구조화된 발언 목록을 받아서 관계 매트릭스 업데이트"""
        
        updates_made = []
        
        for speech in structured_speeches:
            update_result = self._process_single_speech(speech)
            if update_result:
                updates_made.append(update_result)
        
        # 업데이트 후 분석 결과 반환
        analysis = self.analyze_my_relationships()
        
        return {
            'updates_made': updates_made,
            'relationship_analysis': analysis,
            'current_matrix': self.get_relationship_summary()
        }
    
    def _process_single_speech(self, structured_speech: str) -> Dict[str, Any]:
        """단일 구조화된 발언 처리 (예: "Alex:ATTACK(Kelly)")"""
        
        try:
            # 발언 파싱: "발언자:패턴(대상)" 형식
            if ':' not in structured_speech:
                return None
            
            speaker, pattern_part = structured_speech.split(':', 1)
            speaker = speaker.strip()
            
            # 패턴과 매개변수 추출
            if '(' not in pattern_part or ')' not in pattern_part:
                return None
            
            pattern = pattern_part.split('(')[0].strip()
            param_part = pattern_part.split('(')[1].split(')')[0].strip()
            
            # 관계 영향이 있는 패턴만 처리
            if pattern not in self.pattern_weights:
                return None
            
            weight = self.pattern_weights[pattern]
            if weight == 0.0:
                return None
            
            # 대상이 플레이어명인 경우만 처리 (ALL 등 제외)
            if param_part not in self.all_players:
                return None
            
            target = param_part
            
            # 자기 자신 대상 제외
            if speaker == target:
                return None
            
            # 관계 점수 업데이트
            if speaker in self.relationship_matrix and target in self.relationship_matrix[speaker]:
                old_score = self.relationship_matrix[speaker][target]
                self.relationship_matrix[speaker][target] += weight
                new_score = self.relationship_matrix[speaker][target]
                
                # 히스토리 기록
                update_record = {
                    'speech': structured_speech,
                    'speaker': speaker,
                    'target': target,
                    'pattern': pattern,
                    'weight': weight,
                    'old_score': old_score,
                    'new_score': new_score
                }
                self.relationship_history.append(update_record)
                
                return update_record
        
        except Exception as e:
            print(f"❌ speech processing error: {structured_speech} - {e}")
        
        return None
    
    def analyze_my_relationships(self) -> Dict[str, Any]:
        """나에 대한 관계 분석"""
        
        # 나에 대한 다른 플레이어들의 우호도
        others_to_me = {}
        for other in self.all_players:
            if other != self.my_name and other in self.relationship_matrix:
                if self.my_name in self.relationship_matrix[other]:
                    others_to_me[other] = self.relationship_matrix[other][self.my_name]
        
        # 내가 다른 플레이어들에 대한 우호도
        me_to_others = {}
        if self.my_name in self.relationship_matrix:
            me_to_others = self.relationship_matrix[self.my_name].copy()
        
        # 분석 결과
        analysis = {
            'my_avg_reputation': self._calculate_average_reputation(),
            'who_likes_me': self._get_players_by_relationship_range(others_to_me, 0.5, float('inf')),
            'who_dislikes_me': self._get_players_by_relationship_range(others_to_me, float('-inf'), -0.5),
            'who_neutral_to_me': self._get_players_by_relationship_range(others_to_me, -0.5, 0.5),
            'who_i_like': self._get_players_by_relationship_range(me_to_others, 0.5, float('inf')),
            'who_i_dislike': self._get_players_by_relationship_range(me_to_others, float('-inf'), -0.5),
            'strongest_ally': self._get_strongest_relationship(others_to_me, positive=True),
            'biggest_enemy': self._get_strongest_relationship(others_to_me, positive=False),
            'am_i_isolated': self._am_i_isolated(),
            'relationship_details': {
                'others_to_me': others_to_me,
                'me_to_others': me_to_others
            }
        }
        
        return analysis
    
    def _calculate_average_reputation(self) -> float:
        """나에 대한 평균 우호도 계산"""
        scores = []
        for other in self.all_players:
            if other != self.my_name and other in self.relationship_matrix:
                if self.my_name in self.relationship_matrix[other]:
                    scores.append(self.relationship_matrix[other][self.my_name])
        
        return sum(scores) / len(scores) if scores else 0.0
    
    def _get_players_by_relationship_range(self, relationships: Dict[str, float], 
                                         min_score: float, max_score: float) -> List[str]:
        """지정된 관계 점수 범위에 있는 플레이어 목록"""
        result = []
        for player, score in relationships.items():
            if min_score <= score <= max_score:
                result.append(player)
        return result
    
    def _get_strongest_relationship(self, relationships: Dict[str, float], 
                                  positive: bool = True) -> Dict[str, Any]:
        """가장 강한 관계 (긍정적 또는 부정적) 찾기"""
        if not relationships:
            return {'player': None, 'score': 0.0}
        
        if positive:
            best_player = max(relationships.keys(), key=lambda x: relationships[x])
            best_score = relationships[best_player]
            return {'player': best_player if best_score > 0 else None, 'score': best_score}
        else:
            worst_player = min(relationships.keys(), key=lambda x: relationships[x])
            worst_score = relationships[worst_player]
            return {'player': worst_player if worst_score < 0 else None, 'score': worst_score}
    
    def _am_i_isolated(self) -> bool:
        """내가 고립되었는지 판단 (평균 우호도 -0.5 이하)"""
        avg_reputation = self._calculate_average_reputation()
        return avg_reputation <= -0.5
    
    def get_relationship_summary(self) -> Dict[str, Any]:
        """전체 관계 매트릭스 요약"""
        summary = {
            'matrix': self.relationship_matrix,
            'strongest_alliances': self._find_strongest_alliances(),
            'biggest_conflicts': self._find_biggest_conflicts(),
            'most_popular': self._find_most_popular_player(),
            'most_disliked': self._find_most_disliked_player()
        }
        return summary
    
    def _find_strongest_alliances(self) -> List[Dict[str, Any]]:
        """가장 강한 우호 관계들 찾기"""
        alliances = []
        for speaker in self.relationship_matrix:
            for target, score in self.relationship_matrix[speaker].items():
                if score >= 1.0:  # 강한 우호 관계 기준
                    alliances.append({
                        'from': speaker,
                        'to': target,
                        'score': score
                    })
        
        # 점수 순으로 정렬
        alliances.sort(key=lambda x: x['score'], reverse=True)
        return alliances[:5]  # 상위 5개
    
    def _find_biggest_conflicts(self) -> List[Dict[str, Any]]:
        """가장 큰 갈등 관계들 찾기"""
        conflicts = []
        for speaker in self.relationship_matrix:
            for target, score in self.relationship_matrix[speaker].items():
                if score <= -1.0:  # 강한 적대 관계 기준
                    conflicts.append({
                        'from': speaker,
                        'to': target,
                        'score': score
                    })
        
        # 점수 순으로 정렬 (가장 낮은 점수부터)
        conflicts.sort(key=lambda x: x['score'])
        return conflicts[:5]  # 상위 5개
    
    def _find_most_popular_player(self) -> Dict[str, Any]:
        """가장 인기 있는 플레이어 찾기"""
        popularity_scores = {}
        for player in self.all_players:
            total_score = 0.0
            count = 0
            for other in self.all_players:
                if other != player and other in self.relationship_matrix:
                    if player in self.relationship_matrix[other]:
                        total_score += self.relationship_matrix[other][player]
                        count += 1
            
            if count > 0:
                popularity_scores[player] = total_score / count
        
        if popularity_scores:
            most_popular = max(popularity_scores.keys(), key=lambda x: popularity_scores[x])
            return {'player': most_popular, 'score': popularity_scores[most_popular]}
        
        return {'player': None, 'score': 0.0}
    
    def _find_most_disliked_player(self) -> Dict[str, Any]:
        """가장 미움받는 플레이어 찾기"""
        dislike_scores = {}
        for player in self.all_players:
            total_score = 0.0
            count = 0
            for other in self.all_players:
                if other != player and other in self.relationship_matrix:
                    if player in self.relationship_matrix[other]:
                        total_score += self.relationship_matrix[other][player]
                        count += 1
            
            if count > 0:
                dislike_scores[player] = total_score / count
        
        if dislike_scores:
            most_disliked = min(dislike_scores.keys(), key=lambda x: dislike_scores[x])
            return {'player': most_disliked, 'score': dislike_scores[most_disliked]}
        
        return {'player': None, 'score': 0.0}
    
    def get_sensor_data_for_player(self, target_player: str = None) -> Dict[str, Any]:
        """센서 시스템에서 활용할 수 있는 관계 데이터 반환"""
        if target_player is None:
            target_player = self.my_name
        
        analysis = self.analyze_my_relationships() if target_player == self.my_name else {}
        
        return {
            'am_i_isolated': analysis.get('am_i_isolated', False),
            'my_avg_reputation': analysis.get('my_avg_reputation', 0.0),
            'allies_count': len(analysis.get('who_likes_me', [])),
            'enemies_count': len(analysis.get('who_dislikes_me', [])),
            'strongest_ally': analysis.get('strongest_ally', {}).get('player'),
            'biggest_enemy': analysis.get('biggest_enemy', {}).get('player'),
            'relationship_summary': self.get_relationship_summary()
        }

def create_relationship_tracker(my_name: str, all_players: List[str]) -> RelationshipTracker:
    """관계 추적기 생성 함수"""
    return RelationshipTracker(my_name, all_players)
