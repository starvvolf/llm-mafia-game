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
        self.information_tracker = None  # 정보 추적기 추가
        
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
            'enemies_count': 0,
            
            # 정보 추적 관련 추가
            'information_pressure_level': 'low',
            'recent_critical_reveals': [],
            'contradictions_involving_me': []
        }
        
        # 역할별 특수 상태
        if self.player_ref.role == Role.POLICE:
            self.previous_state['did_i_find_a_mafia_last_night'] = False
        elif self.player_ref.role == Role.DOCTOR:
            self.previous_state['did_i_save_someone_last_night'] = False
        elif self.player_ref.role == Role.MAFIA:
            self.previous_state['is_mafia_team_exposed'] = False
    
    def initialize_relationship_system(self, all_players_names: List[str]):
        """관계 추적 시스템과 정보 추적 시스템 초기화"""
        try:
            self.relationship_tracker = create_relationship_tracker(self.player_ref.name, all_players_names)
            self.information_tracker = create_information_tracker(self.player_ref.name, all_players_names)
            
            # 🎯 LLM 함수 연결
            if hasattr(self, 'get_llm_response_func') and self.get_llm_response_func:
                self.information_tracker.get_llm_response_func = self.get_llm_response_func
            
            print(f"relationship tracker ready: {len(all_players_names)} players")
            print(f"information tracker ready")
            return True
        except Exception as e:
            print(f"relationship tracker init failed: {e}")
            return False
    
    def analyze_situation_change(self, game_state: Dict[str, Any], 
                               all_players: List, 
                               discussion_history: str = "",
                               recent_events: str = "") -> Dict[str, Any]:
        """상황 변화 분석 - 관계 + 정보 분석"""
        
        if not self.relationship_tracker or not self.information_tracker:
            self.initialize_relationship_system([p.name for p in all_players])
        
        changes = []
        
        try:
            # 최근 발언들을 구조화된 형태로 변환
            if hasattr(self, 'speech_analyzer') and discussion_history:
                analyzed_speeches = self.speech_analyzer.analyze_speeches(discussion_history, [p.name for p in all_players])
                structured_speeches = self.speech_analyzer.get_structured_outputs(analyzed_speeches)
            else:
                structured_speeches = []
            
            # 관계 분석 업데이트
            if structured_speeches:
                relationship_changes = self.relationship_tracker.update_from_structured_speeches(structured_speeches)
                if relationship_changes.get('changes'):
                    changes.append(f"관계 변화 감지: {relationship_changes['changes']}개 업데이트")
                    print(f"📊 relationships: {relationship_changes['changes']} updated")
            
            # 정보 분석 업데이트
            if structured_speeches:
                info_changes = self.information_tracker.update_from_structured_speeches(structured_speeches)
                if info_changes.get('new_info_count', 0) > 0:
                    changes.append(f"새로운 정보: {info_changes['new_info_count']}개 발견")
                    print(f"🔍 information: {info_changes['new_info_count']} new")
                
                if info_changes.get('new_contradictions', 0) > 0:
                    changes.append(f"모순 발견: {info_changes['new_contradictions']}개")
                    print(f"⚠️ contradictions: {info_changes['new_contradictions']} new")
                
                # 역할 충돌 감지 (A 케이스)
                role_collisions = self.information_tracker.detect_role_collisions()
                if role_collisions:
                    changes.append(f"역할 충돌: {len(role_collisions)}개 감지")
                    print(f"🚨 role collisions: {len(role_collisions)}")
                    
                    # 충돌 세부사항 출력
                    for collision in role_collisions:
                        role = collision['role']
                        claimers = collision['claimers']
                        print(f"   → {role}: {', '.join(claimers)} ({len(claimers)} claims)")
            
            # 이전 상태와 비교하여 변화 감지
            current_state = self._calculate_current_state(all_players, structured_speeches)
            detected_changes = self._detect_changes(self.previous_state, current_state)
            
            changes.extend(detected_changes)
            
            # 상태 업데이트
            self.previous_state = current_state.copy()
            
            return {
                'status': 'success',
                'changes_detected': len(changes) > 0,
                'changes': changes,
                'current_state': current_state,
                'structured_speeches': structured_speeches
            }
            
        except Exception as e:
            print(f"❌ situation analysis error: {e}")
            return {
                'status': 'error', 
                'error': str(e),
                'changes': []
            }
    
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
        
        # 디버깅: LLM 응답 출력
        print(f"🔍 raw LLM response:\n{llm_response}")
        print(f"🔍 length: {len(llm_response)} chars")
        
        # JSON 블록 찾기
        json_match = re.search(r'\{.*\}', llm_response, re.DOTALL)
        if not json_match:
            print("❌ no JSON block found")
            raise ValueError("JSON 형식을 찾을 수 없습니다")
        
        json_str = json_match.group(0)
        print(f"🔍 extracted JSON:\n{json_str}")
        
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
            print(f"❌ JSON parse failed: {e}")
            print(f"❌ JSON: {json_str}")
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
                      'my_avg_reputation', 'allies_count', 'enemies_count',
                      'information_pressure_level', 'recent_critical_reveals', 'contradictions_involving_me']:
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
        
        # 정보 추적 정보 추가
        info_pressure = current_state.get('information_pressure_level', 'low')
        if info_pressure == 'high':
            summary_parts.append("정보압박: 높음")
        elif info_pressure == 'medium':
            summary_parts.append("정보압박: 중간")
        
        recent_reveals = current_state.get('recent_critical_reveals', [])
        if recent_reveals:
            summary_parts.append(f"최근중요정보: {len(recent_reveals)}건")
        
        contradictions = current_state.get('contradictions_involving_me', [])
        if contradictions:
            summary_parts.append(f"모순감지: {len(contradictions)}건")
        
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
                'enemies_count': 0,
                # 정보 추적 관련 기본값 추가
                'information_pressure_level': 'low',
                'recent_critical_reveals': [],
                'contradictions_involving_me': []
            },
            'changes_detected': [],
            'relationship_changes': [],
            'information_changes': [],  # 정보 변화도 기본값 추가
            'analysis_summary': "분석 오류 - 기본 상태"
        }
    
    def get_current_state(self) -> Dict[str, Any]:
        """현재 센서 상태 반환"""
        return self.previous_state.copy()
    
    def get_priority_alerts(self) -> List[str]:
        """우선순위 경고 목록 반환"""
        alerts = []
        
        # 기존 경고들
        if self.previous_state.get('am_i_under_strong_suspicion', False):
            alerts.append("🚨 CRITICAL: 강한 의심을 받고 있음")
        
        if self.previous_state.get('do_i_have_critical_unrevealed_info', False):
            alerts.append("⚠️ HIGH: 중요한 미공개 정보 보유")
        
        if self.previous_state.get('is_my_team_in_critical_danger', False):
            alerts.append("🔴 CRITICAL: 팀이 위험한 상황")
        
        if self.previous_state.get('am_i_isolated', False):
            alerts.append("😔 MEDIUM: 고립된 상태")
        
        # 정보 압박 경고
        pressure_level = self.previous_state.get('information_pressure_level', 'low')
        if pressure_level == 'high':
            alerts.append("📢 HIGH: 정보 공개 압박 높음")
        
        if self.information_tracker:
            # A 케이스: 역할 충돌 경고
            collision_check = self.information_tracker.check_player_in_collisions(self.my_name)
            if collision_check.get('is_in_collision', False):
                collision_count = collision_check.get('collision_count', 0)
                alerts.append(f"⚔️ CRITICAL: 역할 충돌 상황 ({collision_count}건)")
            
            # 전체 역할 충돌 상황
            collisions = self.information_tracker.detect_role_collisions()
            if collisions:
                critical_collisions = [c for c in collisions if c['severity'] == 'CRITICAL']
                if critical_collisions:
                    alerts.append(f"🚨 GAME: {len(critical_collisions)}개 역할 충돌 감지")
            
            # B 케이스: 조사 결과 vs 역할 주장 모순 경고
            investigation_analysis = self.information_tracker.get_investigation_claim_analysis()
            my_contradictions = [
                c for c in investigation_analysis['contradiction_details']
                if c['target_player'] == self.my_name or c['investigator'] == self.my_name
            ]
            
            if my_contradictions:
                alerts.append(f"🎯 CRITICAL: 조사 결과 모순 ({len(my_contradictions)}건)")
            
            # 전체 조사 모순 상황
            if investigation_analysis['total_contradictions'] > 0:
                alerts.append(f"🔍 GAME: {investigation_analysis['total_contradictions']}개 조사 모순 감지")
        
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
    
    def get_information_summary(self) -> Dict[str, Any]:
        """정보 추적 상태 요약 - 역할 충돌 정보 포함"""
        if not self.information_tracker:
            return {'error': 'Information tracker not initialized'}
        
        # 기본 정보 요약
        basic_info = self.information_tracker.get_sensor_data_for_player(self.my_name)
        
        # 역할 충돌 분석 추가 (A 케이스)
        collision_analysis = self.information_tracker.get_role_collision_analysis()
        unique_role_verification = self.information_tracker.get_unique_role_verification()
        
        # 조사 결과 vs 역할 주장 분석 추가 (B 케이스)
        investigation_analysis = self.information_tracker.get_investigation_claim_analysis()
        
        summary = {
            'my_reveals_count': basic_info.get('total_reveals', 0),
            'should_reveal_role': basic_info.get('should_reveal_role', False),
            'reveal_urgency': basic_info.get('reveal_urgency', 'LOW'),
            'information_pressure': basic_info.get('information_pressure', 'low'),
            'role_claims': basic_info.get('role_claims', {}),
            'contradictions': basic_info.get('contradictions', []),
            'game_phase': basic_info.get('game_phase', 'early'),
            
            # A 케이스: 역할 충돌 정보
            'collision_analysis': collision_analysis,
            'unique_role_status': unique_role_verification,
            'am_i_in_collision': collision_analysis['total_collisions'] > 0 and 
                                self.my_name in [p for c in collision_analysis['collision_details'] 
                                               for p in c.get('claimers', [])],
            
            # B 케이스: 조사 결과 vs 역할 주장 분석
            'investigation_analysis': investigation_analysis,
            'am_i_in_investigation_contradiction': any(
                c['target_player'] == self.my_name or c['investigator'] == self.my_name 
                for c in investigation_analysis['contradiction_details']
            )
        }
        
        return summary
    
    def check_role_authenticity(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어의 역할 진위 여부 분석"""
        if not self.information_tracker:
            return {'error': 'Information tracker not initialized'}
        
        # 플레이어의 역할 주장 히스토리
        role_history = self.information_tracker.get_player_role_claims_history(target_player)
        
        # 충돌 여부 확인
        collision_check = self.information_tracker.check_player_in_collisions(target_player)
        
        # 예측 정보
        predictions = self.information_tracker.predict_real_roles()
        player_prediction = predictions['predictions'].get(target_player, {})
        
        authenticity_score = 1.0  # 기본 신뢰도
        
        # 신뢰도 감소 요인들
        if role_history.get('has_contradictions', False):
            authenticity_score -= 0.4  # 역할 변경 시 -40%
        
        if collision_check.get('is_in_collision', False):
            authenticity_score -= 0.5  # 충돌 상황 시 -50%
        
        if player_prediction.get('confidence', 1.0) < 0.5:
            authenticity_score -= 0.3  # 예측 신뢰도 낮을 때 -30%
        
        authenticity_score = max(0.0, authenticity_score)  # 0 이하로 내려가지 않게
        
        return {
            'player': target_player,
            'role_claims': role_history,
            'collision_status': collision_check,
            'prediction': player_prediction,
            'authenticity_score': round(authenticity_score, 2),
            'trust_level': 'HIGH' if authenticity_score > 0.7 else 
                          'MEDIUM' if authenticity_score > 0.4 else 'LOW',
            'recommendation': self._get_trust_recommendation(authenticity_score, collision_check, role_history)
        }
    
    def _get_trust_recommendation(self, authenticity_score: float, collision_check: Dict, role_history: Dict) -> str:
        """신뢰도 기반 추천"""
        if authenticity_score > 0.8:
            return "신뢰할 수 있는 플레이어로 보임"
        elif collision_check.get('is_in_collision', False):
            return "역할 충돌로 인해 의심스러움. 추가 검증 필요"
        elif role_history.get('has_contradictions', False):
            return "역할 변경 이력으로 인해 주의 깊게 관찰 필요"
        elif authenticity_score < 0.3:
            return "매우 의심스러운 플레이어. 투표 고려 대상"
        else:
            return "중간 정도 신뢰. 더 많은 정보 필요"
    
    def get_player_information_profile(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어의 정보 공개 프로필 반환"""
        if not self.information_tracker:
            return {"error": "정보 추적기가 초기화되지 않음"}
        
        return self.information_tracker.get_information_about_player(target_player)
    
    def get_recent_critical_information(self) -> List[Dict[str, Any]]:
        """최근 공개된 중요 정보들 반환"""
        if not self.information_tracker:
            return []
        
        critical_analysis = self.information_tracker._analyze_critical_information()
        return critical_analysis.get('recent_reveals', [])
    
    def check_information_contradictions(self, target_player: str = None) -> List[Dict[str, Any]]:
        """정보 모순 체크 (특정 플레이어 또는 전체)"""
        if not self.information_tracker:
            return []
        
        if target_player:
            player_info = self.information_tracker.get_information_about_player(target_player)
            return player_info.get('contradictions', [])
        else:
            return self.information_tracker.contradictions
    
    def should_reveal_information(self) -> Dict[str, Any]:
        """정보 공개 필요성 판단"""
        
        recommendations = {
            'should_reveal': False,
            'urgency_level': 'low',
            'recommended_reveal_type': None,
            'reasons': []
        }
        
        # 현재 센서 상태 기반 판단
        current_state = self.get_current_state()
        
        # 1. 강한 의심을 받고 있는 경우
        if current_state.get('am_i_under_strong_suspicion'):
            recommendations['should_reveal'] = True
            recommendations['urgency_level'] = 'high'
            recommendations['recommended_reveal_type'] = 'ROLE'
            recommendations['reasons'].append('강한 의심을 받고 있어 역할 공개 필요')
        
        # 2. 정보 공개 압박이 높은 경우
        if current_state.get('information_pressure_level') == 'high':
            recommendations['should_reveal'] = True
            if recommendations['urgency_level'] == 'low':
                recommendations['urgency_level'] = 'medium'
            recommendations['recommended_reveal_type'] = 'INFO'
            recommendations['reasons'].append('다른 플레이어들 대비 정보 공개 부족')
        
        # 3. 중요한 미공개 정보가 있는 경우
        if current_state.get('do_i_have_critical_unrevealed_info'):
            recommendations['should_reveal'] = True
            if recommendations['urgency_level'] == 'low':
                recommendations['urgency_level'] = 'medium'
            recommendations['recommended_reveal_type'] = 'INFO'
            recommendations['reasons'].append('중요한 정보를 가지고 있어 공개 검토 필요')
        
        # 4. 고립 상태인 경우
        if current_state.get('am_i_isolated'):
            recommendations['should_reveal'] = True
            if recommendations['urgency_level'] == 'low':
                recommendations['urgency_level'] = 'medium'
            recommendations['recommended_reveal_type'] = 'DEDUCTION'
            recommendations['reasons'].append('고립 상태 해소를 위한 추론 공개 필요')
        
        return recommendations

    def _calculate_suspicion_level(self, structured_speeches: List[str], 
                                  alive_players: List[str],
                                  relationship_data: Dict[str, Any]) -> Dict[str, Any]:
        """구조화된 발언 기반 의심도 계산 - 내가 얼마나 의심받는지"""
        
        my_name = self.player_ref.player_name
        
        # 1. 직접 공격 지표 계산
        attack_to_me = 0
        vote_to_me = 0
        question_role_to_me = 0
        question_to_me = 0
        defend_for_me = 0
        
        # 공격자 목록 추적
        attackers = set()
        voters = set()
        role_questioners = set()
        
        for speech in structured_speeches:
            if ':' in speech and '(' in speech and ')' in speech:
                try:
                    speaker, pattern_part = speech.split(':', 1)
                    pattern = pattern_part.split('(')[0].strip()
                    target = pattern_part.split('(')[1].split(')')[0].strip()
                    
                    if target == my_name:
                        if pattern == 'ATTACK':
                            attack_to_me += 1
                            attackers.add(speaker.strip())
                        elif pattern == 'VOTE_PROPOSE':
                            vote_to_me += 1
                            voters.add(speaker.strip())
                        elif pattern == 'QUESTION_ROLE':
                            question_role_to_me += 1
                            role_questioners.add(speaker.strip())
                        elif pattern == 'QUESTION':
                            question_to_me += 1
                        elif pattern == 'DEFEND':
                            defend_for_me += 1
                except:
                    continue
        
        # 2. 공격 강도 계산 (패턴별 가중치 적용)
        attack_intensity = (attack_to_me * 1.0) + (vote_to_me * 1.5) + (question_role_to_me * 0.5)
        
        # 3. 상대적 지표 계산
        total_alive = len(alive_players)
        unique_attackers_count = len(attackers | voters | role_questioners)  # 나를 의심하는 고유 플레이어 수
        attacker_ratio = unique_attackers_count / max(total_alive - 1, 1)  # 나를 제외한 생존자 대비 비율
        
        # 4. 관계 기반 지표
        avg_reputation = relationship_data.get('my_avg_reputation', 0.0)
        enemies_count = relationship_data.get('enemies_count', 0)
        am_i_isolated = relationship_data.get('am_i_isolated', False)
        
        # 5. 방어 보너스 (나를 방어하는 발언이 있으면 의심도 감소)
        defense_bonus = defend_for_me * -0.3
        
        # 6. 종합 의심도 점수 계산
        suspicion_score = (
            attack_intensity +                    # 직접 공격 강도
            (attacker_ratio * 2.0) +             # 공격자 비율 (최대 2점)
            (abs(avg_reputation) * 0.5) +        # 평판 기반 (절댓값)
            (enemies_count * 0.3) +              # 적의 수
            (1.0 if am_i_isolated else 0.0) +    # 고립 상태 보너스
            defense_bonus                        # 방어 발언 보너스
        )
        
        # 7. 의심도 임계값 판단
        # 기본 임계값: 2.5 (조정 가능)
        base_threshold = 2.5
        
        # 생존자 수에 따른 동적 임계값 조정
        if total_alive <= 4:
            threshold = base_threshold * 0.8  # 후반부에는 의심도 임계값 낮춤
        elif total_alive >= 8:
            threshold = base_threshold * 1.2  # 초반에는 의심도 임계값 높춤
        else:
            threshold = base_threshold
        
        is_under_strong_suspicion = suspicion_score >= threshold
        
        return {
            'is_under_strong_suspicion': is_under_strong_suspicion,
            'suspicion_score': round(suspicion_score, 2),
            'threshold': round(threshold, 2),
            'details': {
                'direct_attacks': attack_to_me,
                'vote_proposals': vote_to_me,
                'role_questions': question_role_to_me,
                'normal_questions': question_to_me,
                'defenses_for_me': defend_for_me,
                'unique_attackers': list(attackers | voters | role_questioners),
                'attacker_ratio': round(attacker_ratio, 2),
                'attack_intensity': round(attack_intensity, 2),
                'avg_reputation': round(avg_reputation, 2),
                'enemies_count': enemies_count,
                'isolated': am_i_isolated,
                'defense_bonus': round(defense_bonus, 2)
            }
        }
    
    def _calculate_others_suspicion_levels(self, structured_speeches: List[str], 
                                         alive_players: List[str],
                                         relationship_data: Dict[str, Any]) -> Dict[str, Any]:
        """내 기준에서 다른 플레이어들의 의심도 계산 - 시민 관점 마피아 탐지"""
        
        my_name = self.player_ref.player_name
        other_players = [p for p in alive_players if p != my_name]
        
        suspicion_scores = {}
        analysis_details = {}
        
        for target_player in other_players:
            score, details = self._analyze_player_suspicion(target_player, structured_speeches, alive_players)
            suspicion_scores[target_player] = score
            analysis_details[target_player] = details
        
        # 가장 의심스러운 플레이어 찾기
        most_suspicious_player = None
        highest_score = 0.0
        if suspicion_scores:
            most_suspicious_player = max(suspicion_scores.keys(), key=lambda x: suspicion_scores[x])
            highest_score = suspicion_scores[most_suspicious_player]
        
        # 의심 임계값 (동적 조정)
        base_threshold = 3.0
        total_alive = len(alive_players)
        if total_alive <= 4:
            threshold = base_threshold * 0.7  # 후반부: 더 민감하게
        elif total_alive >= 8:
            threshold = base_threshold * 1.3  # 초반부: 더 신중하게
        else:
            threshold = base_threshold
        
        high_suspicion_players = {
            player: score for player, score in suspicion_scores.items() 
            if score >= threshold
        }
        
        return {
            'player_suspicion_scores': suspicion_scores,
            'most_suspicious_player': most_suspicious_player,
            'highest_suspicion_score': highest_score,
            'high_suspicion_players': high_suspicion_players,
            'suspicion_threshold': round(threshold, 2),
            'analysis_details': analysis_details,
            'summary': f"{len(high_suspicion_players)}명의 고의심 대상 발견 (임계값: {threshold:.1f})"
        }
    
    def _analyze_player_suspicion(self, target_player: str, structured_speeches: List[str], 
                                alive_players: List[str]) -> Tuple[float, Dict[str, Any]]:
        """단일 플레이어의 의심도 세부 분석"""
        
        my_name = self.player_ref.player_name
        
        # 1. 공격성 지표 (다른 사람을 부당하게 공격하는 빈도)
        aggressiveness_score = self._calculate_aggressiveness_score(target_player, structured_speeches)
        
        # 2. 일관성 지표 (발언의 일관성 부족)
        inconsistency_score = self._calculate_inconsistency_score(target_player, structured_speeches)
        
        # 3. 선동성 지표 (근거 없는 날조나 선동)
        manipulation_score = self._calculate_manipulation_score(target_player, structured_speeches)
        
        # 4. 회피성 지표 (질문 회피, 부적절한 답변)
        evasiveness_score = self._calculate_evasiveness_score(target_player, structured_speeches)
        
        # 5. 관계 기반 보정
        relationship_modifier = self._get_relationship_modifier(target_player)
        
        # 6. 종합 의심도 계산
        total_suspicion = (
            aggressiveness_score * 1.2 +     # 공격성 (높은 가중치)
            inconsistency_score * 1.0 +      # 일관성 부족
            manipulation_score * 1.5 +       # 선동성 (가장 높은 가중치)
            evasiveness_score * 0.8 +        # 회피성
            relationship_modifier             # 관계 보정 (-1.0 ~ +1.0)
        )
        
        # 음수 방지
        total_suspicion = max(0.0, total_suspicion)
        
        details = {
            'aggressiveness': round(aggressiveness_score, 2),
            'inconsistency': round(inconsistency_score, 2),
            'manipulation': round(manipulation_score, 2),
            'evasiveness': round(evasiveness_score, 2),
            'relationship_modifier': round(relationship_modifier, 2),
            'total_score': round(total_suspicion, 2)
        }
        
        return round(total_suspicion, 2), details
    
    def _calculate_aggressiveness_score(self, target_player: str, structured_speeches: List[str]) -> float:
        """공격성 지표 계산 - 다른 사람을 얼마나 자주/강하게 공격하는가"""
        
        attack_count = 0
        vote_propose_count = 0
        role_question_count = 0
        total_speeches = 0
        
        for speech in structured_speeches:
            if speech.startswith(f"{target_player}:"):
                total_speeches += 1
                if "ATTACK(" in speech:
                    attack_count += 1
                elif "VOTE_PROPOSE(" in speech:
                    vote_propose_count += 1
                elif "QUESTION_ROLE(" in speech:
                    role_question_count += 1
        
        if total_speeches == 0:
            return 0.0
        
        # 공격성 점수 = (공격 빈도 * 가중치의 합) / 총 발언 수
        attack_intensity = (attack_count * 1.0) + (vote_propose_count * 1.5) + (role_question_count * 0.5)
        aggressiveness_ratio = attack_intensity / total_speeches
        
        # 0-3 스케일로 정규화
        return min(3.0, aggressiveness_ratio * 5.0)
    
    def _calculate_inconsistency_score(self, target_player: str, structured_speeches: List[str]) -> float:
        """일관성 지표 계산 - 발언 패턴의 일관성 부족 정도"""
        
        player_speeches = [s for s in structured_speeches if s.startswith(f"{target_player}:")]
        
        if len(player_speeches) < 2:
            return 0.0
        
        # 패턴 변화 분석
        patterns = []
        targets = []
        
        for speech in player_speeches:
            try:
                pattern_part = speech.split(':', 1)[1]
                pattern = pattern_part.split('(')[0].strip()
                target = pattern_part.split('(')[1].split(')')[0].strip()
                patterns.append(pattern)
                if target and target != 'ALL' and target not in ['ROLE', 'INFO', 'DEDUCTION', 'SITUATION', 'BEHAVIOR', 'LOGIC']:
                    targets.append(target)
            except:
                continue
        
        inconsistency_score = 0.0
        
        # 1. 동일 대상에 대한 태도 변화 (ATTACK -> DEFEND 등)
        target_attitude_changes = 0
        for target in set(targets):
            target_patterns = []
            for i, speech in enumerate(player_speeches):
                if f"({target})" in speech:
                    pattern = speech.split(':', 1)[1].split('(')[0].strip()
                    target_patterns.append(pattern)
            
            # 상반된 패턴 체크 (ATTACK <-> DEFEND, ATTACK <-> ALLIANCE)
            if 'ATTACK' in target_patterns and ('DEFEND' in target_patterns or 'ALLIANCE' in target_patterns):
                target_attitude_changes += 1
        
        # 2. 패턴 다양성 지나침 (너무 자주 전략을 바꿈)
        pattern_diversity = len(set(patterns)) / len(patterns) if patterns else 0
        if pattern_diversity > 0.8:  # 80% 이상 다른 패턴 사용
            inconsistency_score += 1.0
        
        # 3. 태도 변화 점수
        inconsistency_score += target_attitude_changes * 1.5
        
        return min(3.0, inconsistency_score)
    
    def _calculate_manipulation_score(self, target_player: str, structured_speeches: List[str]) -> float:
        """선동성 지표 계산 - 근거 없는 공격이나 선동적 발언"""
        
        player_speeches = [s for s in structured_speeches if s.startswith(f"{target_player}:")]
        
        if not player_speeches:
            return 0.0
        
        manipulation_indicators = 0.0
        
        # 1. 연속적인 공격 패턴 (같은 대상을 계속 공격)
        consecutive_attacks = {}
        for speech in player_speeches:
            if "ATTACK(" in speech:
                try:
                    target = speech.split('ATTACK(')[1].split(')')[0]
                    if target not in consecutive_attacks:
                        consecutive_attacks[target] = 0
                    consecutive_attacks[target] += 1
                except:
                    continue
        
        # 동일 대상에 대한 과도한 공격
        for target, count in consecutive_attacks.items():
            if count >= 3:  # 3회 이상 같은 대상 공격
                manipulation_indicators += (count - 2) * 0.5
        
        # 2. 공격 후 즉시 투표 제안 (몰아가기 패턴)
        attack_vote_combo = 0
        for i in range(len(player_speeches) - 1):
            current = player_speeches[i]
            next_speech = player_speeches[i + 1]
            if "ATTACK(" in current and "VOTE_PROPOSE(" in next_speech:
                # 같은 대상인지 확인
                try:
                    attack_target = current.split('ATTACK(')[1].split(')')[0]
                    vote_target = next_speech.split('VOTE_PROPOSE(')[1].split(')')[0]
                    if attack_target == vote_target:
                        attack_vote_combo += 1
                except:
                    continue
        
        manipulation_indicators += attack_vote_combo * 1.0
        
        # 3. 과도한 역할 의심 (QUESTION_ROLE 남발)
        role_questions = len([s for s in player_speeches if "QUESTION_ROLE(" in s])
        if role_questions >= 2:
            manipulation_indicators += (role_questions - 1) * 0.3
        
        return min(3.0, manipulation_indicators)
    
    def _calculate_evasiveness_score(self, target_player: str, structured_speeches: List[str]) -> float:
        """회피성 지표 계산 - 질문 회피, 부적절한 답변 경향"""
        
        # 이 지표는 현재 구조화된 발언만으로는 정확히 측정하기 어려움
        # 추후 발언 내용 분석이나 질문-답변 매칭 로직 추가 가능
        
        player_speeches = [s for s in structured_speeches if s.startswith(f"{target_player}:")]
        
        if not player_speeches:
            return 0.0
        
        evasiveness_indicators = 0.0
        
        # 1. 중립적 발언만 지나치게 많은 경우 (회피 성향)
        neutral_count = len([s for s in player_speeches if "NEUTRAL()" in s])
        total_speeches = len(player_speeches)
        
        if total_speeches > 0:
            neutral_ratio = neutral_count / total_speeches
            if neutral_ratio > 0.6:  # 60% 이상이 중립 발언
                evasiveness_indicators += (neutral_ratio - 0.5) * 2.0
        
        # 2. 분석 패턴만 과도하게 사용 (구체적 입장 회피)
        analysis_count = len([s for s in player_speeches if "ANALYSIS(" in s])
        if total_speeches > 0:
            analysis_ratio = analysis_count / total_speeches
            if analysis_ratio > 0.4:  # 40% 이상이 분석 발언
                evasiveness_indicators += (analysis_ratio - 0.3) * 1.5
        
        # 3. 질문만 계속하고 자신의 입장은 밝히지 않음
        question_count = len([s for s in player_speeches if "QUESTION(" in s])
        position_statements = len([s for s in player_speeches if any(pattern in s for pattern in ["ATTACK(", "DEFEND(", "VOTE_PROPOSE(", "REVEAL("])])
        
        if question_count >= 2 and position_statements == 0:
            evasiveness_indicators += 1.0
        
        return min(3.0, evasiveness_indicators)
    
    def _get_relationship_modifier(self, target_player: str) -> float:
        """관계 기반 의심도 보정값 계산"""
        
        if not self.relationship_tracker:
            return 0.0
        
        # 관계 매트릭스에서 나와 대상 간의 관계 점수 확인
        my_name = self.player_ref.player_name
        
        try:
            # 내가 그에 대한 평가
            my_evaluation = self.relationship_tracker.relationship_matrix.get(my_name, {}).get(target_player, 0.0)
            
            # 그가 나에 대한 평가
            his_evaluation = self.relationship_tracker.relationship_matrix.get(target_player, {}).get(my_name, 0.0)
            
            # 관계 보정값 계산
            # 상호 적대적 관계면 의심도 증가, 우호적 관계면 의심도 감소
            relationship_modifier = 0.0
            
            # 내가 그를 싫어하면 의심도 증가
            if my_evaluation <= -1.0:
                relationship_modifier += abs(my_evaluation) * 0.3
            elif my_evaluation >= 1.0:
                relationship_modifier -= my_evaluation * 0.2  # 좋아하면 의심도 감소
            
            # 그가 나를 공격적으로 대하면 의심도 증가
            if his_evaluation <= -1.0:
                relationship_modifier += abs(his_evaluation) * 0.2
            
            return max(-1.0, min(1.0, relationship_modifier))  # -1.0 ~ 1.0 범위로 제한
            
        except Exception as e:
            return 0.0

def create_new_sensor_system(player_ref, get_llm_response_func) -> NewSensorSystem:
    """새로운 센서 시스템 생성 함수"""
    return NewSensorSystem(player_ref, get_llm_response_func)

PATTERN_PROMPT_KO = """마피아 게임의 발언 하나를 패턴으로 분류하세요. 한 발언에 여러 패턴이 있으면 모두 넣으세요.

패턴(대상)
- ATTACK(플레이어): 의심·비난
- DEFEND(플레이어): 옹호
- QUESTION(플레이어 또는 ALL): 질문·의견 요청
- QUESTION_ROLE(플레이어): 역할을 물음
- REVEAL(ROLE | INFO | DEDUCTION): 자기 역할 공개 | 조사 결과 같은 정보 공개 | 추론 공개
- VOTE_PROPOSE(플레이어): 투표 제안·투표 의사
- ALLIANCE(플레이어): 협력·동맹 제안
- ANALYSIS(SITUATION | BEHAVIOR | LOGIC): 상황·행동·논리 분석
- NEUTRAL(): 그 밖의 말

규칙
- 대상(parameter)은 위에 적힌 값만. 플레이어 자리는 살아 있는 플레이어 이름만, 없으면 null.
- REVEAL이면 claim에 역할 코드(POLICE 경찰, DOCTOR 의사, MAFIA 마피아, VILLAGER 시민)를 넣으세요. ROLE은 발언자 자신의 역할, INFO는 about에 적은 플레이어의 역할입니다. REVEAL이 아니면 claim과 about은 null.

예: "나 경찰인데 어젯밤 Gray 조사했더니 마피아야, Gray 찍자"
→ REVEAL(ROLE) claim=POLICE / REVEAL(INFO) about=Gray claim=MAFIA / VOTE_PROPOSE(Gray)"""

PATTERN_PROMPT_EN = """Classify one speech from a Mafia game into patterns. If a speech contains several patterns, include all of them.

Patterns (parameter)
- ATTACK(player): suspects or blames
- DEFEND(player): defends
- QUESTION(player or ALL): asks a question or an opinion
- QUESTION_ROLE(player): asks for someone's role
- REVEAL(ROLE | INFO | DEDUCTION): reveals own role | reveals information such as an investigation result | reveals a deduction
- VOTE_PROPOSE(player): proposes or announces a vote
- ALLIANCE(player): proposes cooperation
- ANALYSIS(SITUATION | BEHAVIOR | LOGIC): analyzes the situation, behavior, or logic
- NEUTRAL(): anything else

Rules
- Use only the parameter values above. A player parameter must be a living player's name; otherwise null.
- For REVEAL, put the role code in claim (POLICE, DOCTOR, MAFIA, VILLAGER). ROLE is the speaker's own role; INFO is the role of the player in about. If not REVEAL, claim and about are null.

Example: "I'm the Police, I checked Gray last night and Gray is Mafia, vote Gray"
→ REVEAL(ROLE) claim=POLICE / REVEAL(INFO) about=Gray claim=MAFIA / VOTE_PROPOSE(Gray)"""


CLAIM_ROLES = ["POLICE", "DOCTOR", "MAFIA", "VILLAGER"]   # REVEAL claim 값 (언어와 상관없는 코드)


def _lang_code():
    try:
        from i18n import code
        return code()
    except Exception:
        return "ko"


# English descriptions of the speech patterns (the Korean ones are in SpeechPatterns.PATTERNS)
PATTERN_TEXT_EN = {
    "ATTACK": ("ATTACK(target)", "Suspects or blames a specific player", "the player being suspected or attacked",
               'ATTACK(Alex) - "Alex is really suspicious", "Alex is acting weird", "Alex seems like Mafia"'),
    "DEFEND": ("DEFEND(target)", "Defends or vouches for a specific player", "the player being defended",
               'DEFEND(Kelly) - "Kelly is definitely town", "Suspecting Kelly makes no sense"'),
    "QUESTION": ("QUESTION(target)", "Asks a specific player a question or their opinion", "the player asked (ALL for everyone)",
                 'QUESTION(Drew) - "Drew, what do you think?", QUESTION(ALL) - "What does everyone think?"'),
    "QUESTION_ROLE": ("QUESTION_ROLE(target)", "Directly asks a player for their role", "the player whose role is asked",
                      'QUESTION_ROLE(Alex) - "Alex, what is your role?", "Tell us who you are, Alex"'),
    "REVEAL": ("REVEAL(info_type)", "Reveals a role, information, or a deduction", "ROLE (own role), INFO (information), DEDUCTION (reasoning)",
               'REVEAL(ROLE) - "I am the Doctor", REVEAL(INFO) - "I investigated Alex last night", REVEAL(DEDUCTION) - "By my logic Kelly is Mafia"'),
    "VOTE_PROPOSE": ("VOTE_PROPOSE(target)", "Proposes a vote target or states a vote intention", "the player proposed for the vote",
                     'VOTE_PROPOSE(Indigo) - "Let\'s vote Indigo", "I\'m voting for Indigo"'),
    "ALLIANCE": ("ALLIANCE(target)", "Proposes cooperation or an alliance with a player", "the player proposed as an ally",
                 'ALLIANCE(Quinn) - "Quinn, let\'s find the Mafia together", "I trust Quinn"'),
    "ANALYSIS": ("ANALYSIS(topic)", "Analyzes the game situation or someone's behavior", "SITUATION, BEHAVIOR, LOGIC",
                 'ANALYSIS(SITUATION) - "Two people have died so far...", ANALYSIS(BEHAVIOR) - "Look at how Alex has been acting..."'),
    "NEUTRAL": ("NEUTRAL()", "General chat or a neutral opinion", "none (empty)",
                'NEUTRAL() - "Nice game so far", "Good luck everyone"'),
}


def _build_pattern_analysis_prompt_en(speaker, content, alive_players):
    details = []
    for name, (fmt, desc, param, ex) in PATTERN_TEXT_EN.items():
        details.append(f"- {fmt}: {desc}\n  Example: {ex}\n  Parameter: {param}")
    rules = []
    for name, info in SpeechPatterns.PATTERNS.items():
        kind = info.get('parameter_type', 'none')
        if kind == 'player_name':
            r = "a living player's name only"
        elif kind == 'player_name_or_all':
            r = "a living player's name or 'ALL'"
        elif kind in ('info_type', 'analysis_type'):
            r = "only " + ", ".join(info.get('parameter_options', []))
        else:
            r = "no parameter"
        rules.append(f"- {name}: {r}")
    nl = "\n"
    return f"""[System]
You classify speeches in a Mafia game into pattern functions.

=== Speech ===
Speaker: {speaker}
Content: "{content}"
Living players: {', '.join(alive_players)}

=== Pattern functions ===
{nl.join(details)}

[Parameter rules - must follow]
{nl.join(rules)}

[How to classify]
1. Pick the pattern(s) that match the intent of the speech.
2. One speech can contain several patterns; include all of them, each as its own item.
3. Use only parameter values allowed by the rules above.

[Answer]
Put every matching pattern in the patterns array. Each item has pattern and parameter (a valid value, or null).
For REVEAL, put the revealed role code in claim (POLICE, DOCTOR, MAFIA, VILLAGER). REVEAL(ROLE) is the speaker's own role; REVEAL(INFO) is the role of the player in about (e.g. the Police revealing a result). If not REVEAL, claim and about are null.
"""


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
        speeches = self._parse_speeches(discussion_history, alive_players)
        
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
    
    def _parse_speeches(self, discussion_history: str, alive_players: List[str] = None) -> List[Dict[str, str]]:
        """토론 기록을 개별 발언으로 분리 (유효한 플레이어만 필터링)"""
        speeches = []
        lines = discussion_history.strip().split('\n')
        
        for line in lines:
            if ':' in line:
                speaker, content = line.split(':', 1)
                speaker = speaker.strip()
                
                # alive_players가 제공된 경우, 유효한 플레이어 이름만 처리
                if alive_players is not None and speaker not in alive_players:
                    continue  # 유효하지 않은 플레이어 이름인 경우 해당 줄 무시
                
                speeches.append({
                    'speaker': speaker,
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
            schema = self._build_pattern_schema(alive_players)
            try:
                response = self.get_llm_response(analysis_prompt, schema=schema, schema_name="speech_patterns")
            except TypeError:
                # 스키마 인자를 못 받는 옛 함수와의 호환
                response = self.get_llm_response(analysis_prompt)
            if not response or response.startswith("ERROR"):
                raise ValueError(f"LLM 응답 실패: {response}")
            result = self._parse_pattern_response(response)
            result = self._validate_patterns(result, speaker, alive_players)
            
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
    
    @staticmethod
    def _build_pattern_schema(alive_players: List[str]) -> Dict[str, Any]:
        """패턴 분석 응답의 JSON Schema (structured output, strict)"""
        options = []
        for info in SpeechPatterns.PATTERNS.values():
            options += info.get('parameter_options', [])
        param_values = list(dict.fromkeys(list(alive_players) + ['ALL'] + options))
        return {
            "type": "object",
            "additionalProperties": False,
            "required": ["patterns"],
            "properties": {
                "patterns": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["pattern", "parameter", "claim", "about"],
                        "properties": {
                            "pattern": {"type": "string", "enum": list(SpeechPatterns.PATTERNS.keys())},
                            "parameter": {"anyOf": [
                                {"type": "string", "enum": param_values},
                                {"type": "null"},
                            ]},
                            # REVEAL 전용: 밝힌 역할, INFO면 누구에 대한 정보인지
                            "claim": {"anyOf": [{"type": "string", "enum": CLAIM_ROLES}, {"type": "null"}]},
                            "about": {"anyOf": [{"type": "string", "enum": list(alive_players)}, {"type": "null"}]},
                        },
                    },
                },
            },
        }

    @staticmethod
    def _validate_patterns(result: Dict[str, Any], speaker: str, alive_players: List[str]) -> Dict[str, Any]:
        """패턴별 매개변수 종류 검사, structured_output은 코드에서 생성"""
        cleaned = []
        for item in result.get('all_patterns', []):
            name = item.get('pattern')
            info = SpeechPatterns.PATTERNS.get(name)
            if not info:
                continue
            param = item.get('parameter')
            kind = info.get('parameter_type', 'none')
            if kind == 'player_name':
                ok = param in alive_players
            elif kind == 'player_name_or_all':
                ok = param in alive_players or param == 'ALL'
            elif kind in ('info_type', 'analysis_type'):
                ok = param in info.get('parameter_options', [])
            else:
                ok = True
                param = None
            if not ok:
                param = None
            out = f"{speaker}:{name}({param or ''})"
            claim = item.get('claim') if item.get('claim') in CLAIM_ROLES else None
            about = item.get('about') if item.get('about') in alive_players else None
            if name == 'REVEAL' and claim:
                # 예: "Alex:REVEAL(ROLE) 경찰", "Alex:REVEAL(INFO) Gray 마피아"
                out += " " + (f"{about} {claim}" if param == 'INFO' and about else claim)
            cleaned.append({
                'pattern': name,
                'parameter': param,
                'claim': claim,
                'about': about,
                'structured_output': out,
                'param_valid': ok,
            })
        if not cleaned:
            cleaned = [{'pattern': 'NEUTRAL', 'parameter': None,
                        'structured_output': f"{speaker}:NEUTRAL()", 'param_valid': True}]
        main = cleaned[0]
        return {'pattern': main['pattern'], 'parameter': main['parameter'],
                'structured_output': main['structured_output'], 'all_patterns': cleaned}

    def _build_pattern_analysis_prompt(self, speaker: str, content: str, alive_players: List[str]) -> str:
        """패턴 분석용 프롬프트 (GAME_LANGUAGE에 따라 한국어/영어).
        고정된 설명을 앞에, 발언·생존자처럼 바뀌는 부분을 맨 뒤에 둔다 (짧게 + 캐시가 잡히게)."""
        tail = (f"\n\n{'Living players' if _lang_code() == 'en' else '생존자'}: {', '.join(alive_players)}\n"
                f"{'Speaker' if _lang_code() == 'en' else '발언자'}: {speaker}\n"
                f"{'Speech' if _lang_code() == 'en' else '발언'}: \"{content}\"")
        return (PATTERN_PROMPT_EN if _lang_code() == "en" else PATTERN_PROMPT_KO) + tail

    def _build_pattern_analysis_prompt_ko(self, speaker: str, content: str, alive_players: List[str]) -> str:
        """패턴 분석용 프롬프트 생성"""
        
        # SpeechPatterns 클래스에서 패턴 정보 가져오기
        pattern_details = []
        validation_rules = SpeechPatterns.get_parameter_validation_rules()
        
        # 각 패턴의 상세 정보 구성
        for pattern_name, pattern_info in SpeechPatterns.PATTERNS.items():
            pattern_details.append(
                f"• {pattern_info['format']}: {pattern_info['description']}\n"
                f"  예시: {pattern_info['example']}\n"
                f"  매개변수: {pattern_info['parameter']}"
            )
        
        pattern_details_str = "\n".join(pattern_details)
        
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
{pattern_details_str}

[매개변수 사용 규칙 - 반드시 준수]
{validation_rules_str}

[분석 지침]
1. 발언의 의도를 파악하여 적합한 패턴 함수를 선택하십시오
2. **하나의 발언이 여러 패턴을 포함할 수 있습니다. 여러 패턴이 적용된다면 모두 선택해주세요**
3. 매개변수는 반드시 위의 규칙에 명시된 값만 사용하십시오
4. 여러 패턴이 있는 경우 각각 별도의 객체로 분리해주세요
5. 위의 예시들을 참고하여 발언 내용과 가장 유사한 패턴을 선택하십시오

[답변]
patterns 배열에 해당하는 패턴을 모두 넣으세요. 각 항목은 pattern(패턴명)과 parameter(규칙에 맞는 값, 없으면 null)입니다.
REVEAL이면 claim에 밝힌 역할 코드(POLICE=경찰, DOCTOR=의사, MAFIA=마피아, VILLAGER=시민)를 넣으세요. REVEAL(ROLE)은 발언자 자신의 역할, REVEAL(INFO)는 about에 넣은 플레이어의 역할(예: 경찰이 조사 결과를 밝힘)입니다. REVEAL이 아니면 claim과 about은 null.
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
            
            # 새로운 복수 패턴 형식 처리
            if 'patterns' in result:
                # 여러 패턴이 있는 경우 - 첫 번째 패턴을 메인으로 사용하고, 모든 패턴 정보를 보존
                patterns_list = result['patterns']
                if patterns_list and len(patterns_list) > 0:
                    # 첫 번째 패턴을 기본 형식으로 변환 (기존 코드 호환성)
                    main_pattern = patterns_list[0]
                    converted_result = {
                        'pattern': main_pattern.get('pattern', 'NEUTRAL'),
                        'parameter': main_pattern.get('parameter', None),
                        'structured_output': main_pattern.get('structured_output', ''),
                        'all_patterns': patterns_list  # 모든 패턴 정보 추가
                    }
                else:
                    # 빈 패턴 배열인 경우 기본값
                    converted_result = {
                        'pattern': 'NEUTRAL',
                        'parameter': None,
                        'structured_output': 'SPEAKER:NEUTRAL()',
                        'all_patterns': []
                    }
                
                return converted_result
            
            # 기존 단일 패턴 형식 처리 (하위 호환성)
            else:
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
                
                # 단일 패턴을 배열 형태로도 저장
                result['all_patterns'] = [{
                    'pattern': result['pattern'],
                    'parameter': result['parameter'],
                    'structured_output': result['structured_output']
                }]
                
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
    
    def get_attack_context_for_player(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어에 대한 공격 컨텍스트 반환 (SpeechContextStorage 사용)"""
        if self.speech_context_storage:
            return self.speech_context_storage.get_attacks_against_player(target_player)
        return {'target_player': target_player, 'attacks': [], 'attack_count': 0, 'main_accusers': []}

def create_speech_pattern_analyzer(get_llm_response_func) -> SpeechPatternAnalyzer:
    """발언 패턴 분석기 생성 함수"""
    return SpeechPatternAnalyzer(get_llm_response_func)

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
            'example': 'ATTACK(Alex) - "Alex가 정말 의심스럽다", "Alex의 행동이 이상해", "Alex가 마피아 같다"',
            'usage_context': '상대방을 의심할 때, 공격적 발언 시'
        },
        'DEFEND': {
            'format': 'DEFEND(대상)', 
            'description': '특정 플레이어를 옹호하거나 방어하는 발언',
            'parameter': '옹호/방어하는 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'DEFEND(Kelly) - "Kelly는 시민이 확실하다", "Kelly를 의심하는 건 말이 안 된다", "Kelly는 무고하다"',
            'usage_context': '누군가를 보호하고 싶을 때, 의심을 받는 사람을 도울 때'
        },
        'QUESTION': {
            'format': 'QUESTION(대상)',
            'description': '특정 플레이어에게 질문하거나 의견을 구하는 발언',
            'parameter': '질문 대상 플레이어명 (전체 질문시 ALL)',
            'parameter_type': 'player_name_or_all',
            'example': 'QUESTION(Drew) - "Drew는 어떻게 생각해?", "Drew에게 질문이 있다", QUESTION(ALL) - "모두들 의견은?"',
            'usage_context': '정보가 필요할 때, 상대방 의도를 파악하고 싶을 때'
        },
        'QUESTION_ROLE': {
            'format': 'QUESTION_ROLE(대상)',
            'description': '특정 플레이어에게 역할/직업을 직접적으로 묻는 발언',
            'parameter': '역할을 묻고 싶은 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'QUESTION_ROLE(Alex) - "Alex, 당신 역할이 뭔가요?", "Alex는 무슨 직업인지 말해봐", "Alex의 정체를 밝혀라"',
            'usage_context': '의심스러운 플레이어의 정체를 밝히고 싶을 때, 역할 공개를 압박할 때'
        },
        'REVEAL': {
            'format': 'REVEAL(정보타입)',
            'description': '중요한 정보나 역할, 추론을 공개하는 발언',
            'parameter': 'ROLE(역할공개), INFO(정보공개), DEDUCTION(추론공개)',
            'parameter_type': 'info_type',
            'parameter_options': ['ROLE', 'INFO', 'DEDUCTION'],
            'example': 'REVEAL(ROLE) - "나는 의사다", REVEAL(INFO) - "어제 밤에 Alex를 조사했다", REVEAL(DEDUCTION) - "내 분석으론 Kelly가 마피아다"',
            'usage_context': '위기 상황에서 역할 공개, 중요한 정보 공유 시'
        },
        'VOTE_PROPOSE': {
            'format': 'VOTE_PROPOSE(대상)',
            'description': '투표 대상을 제안하거나 투표 의도를 밝히는 발언',
            'parameter': '투표 제안 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'VOTE_PROPOSE(Indigo) - "Indigo를 투표하자", "Indigo에게 투표할 것이다", "Indigo를 제거해야 한다"',
            'usage_context': '투표 시간에, 의심스러운 대상을 제거하고 싶을 때'
        },
        'ALLIANCE': {
            'format': 'ALLIANCE(대상)',
            'description': '특정 플레이어와의 협력이나 동맹을 제안하는 발언',
            'parameter': '동맹 제안 대상 플레이어명',
            'parameter_type': 'player_name',
            'example': 'ALLIANCE(Quinn) - "Quinn과 함께 마피아를 찾자", "Quinn을 믿고 협력하겠다", "Quinn과 연합하자"',
            'usage_context': '신뢰할 수 있는 플레이어와 협력하고 싶을 때'
        },
        'ANALYSIS': {
            'format': 'ANALYSIS(주제)',
            'description': '게임 상황이나 플레이어 행동을 분석하는 발언',
            'parameter': 'SITUATION(상황분석), BEHAVIOR(행동분석), LOGIC(논리분석)',
            'parameter_type': 'analysis_type',
            'parameter_options': ['SITUATION', 'BEHAVIOR', 'LOGIC'],
            'example': 'ANALYSIS(SITUATION) - "지금까지 2명이 죽었고...", ANALYSIS(BEHAVIOR) - "Alex의 행동 패턴을 보면...", ANALYSIS(LOGIC) - "논리적으로 생각해보면..."',
            'usage_context': '게임 상황을 정리하고 싶을 때, 논리적 추론을 제시할 때'
        },
        'NEUTRAL': {
            'format': 'NEUTRAL()',
            'description': '일반적인 토론이나 중립적 의견을 제시하는 발언',
            'parameter': '없음 (빈 괄호)',
            'parameter_type': 'none',
            'example': 'NEUTRAL() - "오늘 날씨가 좋네요", "게임이 흥미롭습니다", "모두들 힘내세요"',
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
        
        # 높은 의심도 플레이어가 있는 경우 역할 질문 추천
        high_suspicion_players = []
        suspicion_scores = sensor_data.get('suspicion_scores', {})
        for player, score in suspicion_scores.items():
            if score >= 2:  # 높은 의심도 기준
                high_suspicion_players.append(player)
        
        if high_suspicion_players:
            suggestions.append({
                'pattern': 'QUESTION_ROLE',
                'priority': 'medium',
                'suggested_params': high_suspicion_players,
                'reason': f'의심스러운 플레이어들({len(high_suspicion_players)}명)의 역할 확인 필요'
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
                'pattern': 'QUESTION_ROLE',
                'priority': 'low',
                'suggested_params': alive_players,
                'reason': '역할 정보 수집용 기본 패턴'
            },
            {
                'pattern': 'ANALYSIS',
                'priority': 'low',
                'suggested_params': ['SITUATION', 'BEHAVIOR', 'LOGIC'],
                'reason': '상황 분석용 기본 패턴'
            }
        ])
        
        return suggestions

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
            'QUESTION_ROLE': -0.3,  # 의심/압박 의미 (역할 캐묻기)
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

class InformationTracker:
    """정보 공개 추적 및 분석 시스템 - REVEAL 패턴 특화"""
    
    def __init__(self, my_name: str, all_players: List[str]):
        self.my_name = my_name
        self.all_players = all_players
        self.current_turn = 0
        
        # 정보 저장소
        self.information_database = []
        
        # 역할 주장 추적
        self.role_index_map = {  # 역할 인덱스 -> 역할명
            1: 'POLICE',
            2: 'DOCTOR', 
            3: 'MAFIA',
            4: 'VILLAGER'
        }
        self.player_role_claims = {}  # 플레이어명 -> [역할 인덱스들]
        self.role_reveals = {}  # 플레이어명 -> 역할 공개 정보 (누락된 속성 추가)
        
        # 역할 제약 (유니크 역할들)
        self.role_constraints = {
            'POLICE': {'max_count': 1},
            'DOCTOR': {'max_count': 1}, 
            'MAFIA': {'max_count': int(__import__('os').getenv('MAFIA_COUNT', '2') or 2)},
            'VILLAGER': {'max_count': None}  # 무제한
        }
        
        # 역할 이름-인덱스 매핑 (양방향)
        self.role_name_to_index = {  # 역할명 -> 인덱스 (누락된 속성 추가)
            'POLICE': 1,
            'DOCTOR': 2,
            'MAFIA': 3,
            'VILLAGER': 4
        }
        
        # 역할별 키워드 매핑
        self.role_keywords = {
            'POLICE': ['경찰', 'police', '수사관', '형사'],
            'DOCTOR': ['의사', 'doctor', '닥터', '치료사'],
            'MAFIA': ['마피아', 'mafia', '악역', '범인'],
            'VILLAGER': ['시민', 'villager', '선량한', '일반인']
        }
        
        # 모순 추적
        self.contradictions = []
        self.role_collisions = []
        self.investigation_results = []
        self.deductions = []  # 추론 정보 저장 (누락된 속성 추가)
        
        # 🎯 LLM 판단 시스템 추가
        self.contradiction_judgments = []
        self.get_llm_response_func = None
        
        # 정보 중요도 가중치
        self.importance_weights = {
            'ROLE': 3.0,      # 역할 공개 (가장 중요)
            'INFO': 2.5,      # 정보 공개 (경찰 조사 결과 등)
            'DEDUCTION': 1.5  # 추론 공개 (논리적 분석)
        }
    
    def update_from_structured_speeches(self, structured_speeches: List[str]) -> Dict[str, Any]:
        """구조화된 발언에서 REVEAL 패턴 추출 및 정보 업데이트"""
        
        new_information = []
        
        for speech in structured_speeches:
            info_result = self._process_reveal_speech(speech)
            if info_result:
                new_information.append(info_result)
        
        # 모순 감지
        contradictions_found = self._detect_contradictions()
        
        return {
            'new_information': new_information,
            'contradictions_found': contradictions_found,
            'database_summary': self._get_database_summary()
        }
    
    def _process_reveal_speech(self, structured_speech: str) -> Dict[str, Any]:
        """
        REVEAL 발언 처리 (역할 충돌 감지 + 조사 모순 감지 + LLM 판단)
        """
        changes = {
            'new_info_count': 0,
            'new_contradictions': 0,
            'speaker': None,
            'reveal_type': None
        }
        
        try:
            # REVEAL(...) 패턴 추출
            if '(' not in structured_speech or ')' not in structured_speech:
                return changes
                
            start_idx = structured_speech.find('(') + 1
            end_idx = structured_speech.find(')')
            reveal_content = structured_speech[start_idx:end_idx].strip()
            
            # 타입과 내용 분리
            if reveal_content.startswith('ROLE') or reveal_content.startswith('INFO') or reveal_content.startswith('DEDUCTION'):
                parts = reveal_content.split(')', 1)
                if len(parts) == 2:
                    reveal_type = parts[0].strip()
                    content = parts[1].strip()
                else:
                    reveal_type = reveal_content
                    content_start = structured_speech.find(') ') + 2
                    content = structured_speech[content_start:].strip()
            else:
                return changes
            
            # 화자 추출
            speaker = structured_speech.split(':')[0].strip()
            changes['speaker'] = speaker
            changes['reveal_type'] = reveal_type
            
            # 역할 공개 처리 (A케이스: 역할 충돌 감지)
            if reveal_type == 'ROLE':
                role = self._extract_role_from_content(content)
                if role:
                    # 역할 인덱스 관리
                    if role not in self.role_index_map.values():
                        next_index = len(self.role_index_map)
                        self.role_index_map[next_index] = role
                    
                    role_index = None
                    for idx, r in self.role_index_map.items():
                        if r == role:
                            role_index = idx
                            break
                    
                    # 플레이어 역할 주장 기록
                    if speaker not in self.player_role_claims:
                        self.player_role_claims[speaker] = []
                    self.player_role_claims[speaker].append(role_index)
                    
                    # A케이스: 같은 플레이어의 역할 모순 체크
                    if len(self.player_role_claims[speaker]) > 1:
                        unique_roles = set(self.player_role_claims[speaker])
                        if len(unique_roles) > 1:
                            role_contradiction = {
                                'type': 'ROLE_CONTRADICTION',
                                'player': speaker,
                                'conflicting_roles': [self.role_index_map[idx] for idx in unique_roles],
                                'detected_at': self.current_turn,
                                'severity': 'HIGH'
                            }
                            self.contradictions.append(role_contradiction)
                            changes['new_contradictions'] += 1
                            print(f" role contradiction: {speaker} claimed several roles")
                            
                            #  즉시 LLM 판단 호출
                            judgment = self.judge_contradiction_with_llm(role_contradiction)
                    
                    # A케이스: 역할 충돌 감지 (여러 명이 같은 유니크 역할 주장)
                    role_collisions = self.detect_role_collisions()
                    for collision in role_collisions:
                        if collision not in self.role_collisions:
                            self.role_collisions.append(collision)
                            changes['new_contradictions'] += 1
                            print(f" role collision: {len(collision['claimers'])} players claim {collision['role']}")
                            
                            #  즉시 LLM 판단 호출
                            judgment = self.judge_contradiction_with_llm(collision)
                    
                    # B케이스: 조사 결과 vs 역할 주장 모순 체크
                    investigation_contradictions = self._check_investigation_vs_claim_contradiction(
                        target_player=speaker,
                        claimed_role=role
                    )
                    if investigation_contradictions:
                        self.contradictions.extend(investigation_contradictions)
                        changes['new_contradictions'] += len(investigation_contradictions)
                        
                        #  각 조사 모순에 대해 즉시 LLM 판단 호출
                        for inv_contradiction in investigation_contradictions:
                            judgment = self.judge_contradiction_with_llm(inv_contradiction)
            
            # 정보 공개 처리 (B케이스: 조사 결과)
            elif reveal_type == 'INFO':
                investigation_result = self._extract_investigation_result(speaker, content)
                if investigation_result:
                    self.investigation_results.append(investigation_result)
                    
                    # B케이스: 새로운 조사 결과 vs 기존 역할 주장 모순 체크
                    investigation_contradictions = self._check_investigation_vs_claim_contradiction(
                        investigation_result['target'], investigation_result=investigation_result
                    )
                    if investigation_contradictions:
                        self.contradictions.extend(investigation_contradictions)
                        changes['new_contradictions'] += len(investigation_contradictions)
                        
                        #  각 조사 모순에 대해 즉시 LLM 판단 호출
                        for inv_contradiction in investigation_contradictions:
                            judgment = self.judge_contradiction_with_llm(inv_contradiction)
            
            # 정보 데이터베이스에 저장
            info_entry = {
                'turn': self.current_turn,
                'speaker': speaker,
                'reveal_type': reveal_type,
                'content': content,
                'original_content': content,
                'structured_speech': structured_speech
            }
            
            self.information_database.append(info_entry)
            changes['new_info_count'] += 1
            
        except Exception as e:
            print(f"❌ REVEAL processing error: {e}")
            
        return changes
    
    def _extract_role_from_content(self, content: str) -> str:
        """발언 내용에서 역할 키워드 추출"""
        content_lower = content.lower()
        
        # 각 역할의 키워드들을 체크
        for role, keywords in self.role_keywords.items():
            for keyword in keywords:
                if keyword.lower() in content_lower:
                    return role
        
        return None
    
    def get_player_role_claims_history(self, player_name: str) -> Dict[str, Any]:
        """플레이어의 역할 주장 히스토리 조회"""
        if player_name not in self.player_role_claims:
            return {'error': f'Player {player_name} not found'}
        
        claims = self.player_role_claims[player_name]
        role_names = [self.role_index_map[idx] for idx in claims]
        
        return {
            'player': player_name,
            'claim_count': len(claims),
            'role_indices': claims,
            'role_names': role_names,
            'has_contradictions': len(set(claims)) > 1,
            'unique_roles': list(set(role_names))
        }
    
    def get_all_role_claims_summary(self) -> Dict[str, Any]:
        """모든 플레이어의 역할 주장 요약"""
        summary = {
            'total_claims': 0,
            'players_with_claims': 0,
            'players_with_contradictions': 0,
            'role_distribution': {role: 0 for role in self.role_index_map.values()},
            'contradiction_details': []
        }
        
        for player, claims in self.player_role_claims.items():
            if claims:
                summary['players_with_claims'] += 1
                summary['total_claims'] += len(claims)
                
                # 최신 주장 기준으로 역할 분포 계산
                if claims:
                    latest_role = self.role_index_map[claims[-1]]
                    summary['role_distribution'][latest_role] += 1
                
                # 모순 체크
                if len(set(claims)) > 1:
                    summary['players_with_contradictions'] += 1
                    summary['contradiction_details'].append({
                        'player': player,
                        'conflicting_roles': [self.role_index_map[idx] for idx in set(claims)]
                    })
        
        return summary
    
    def _categorize_information(self, info_entry: Dict[str, Any]):
        """정보를 타입별로 분류하여 저장"""
        
        speaker = info_entry['speaker']
        reveal_type = info_entry['reveal_type']
        timestamp = info_entry['timestamp']
        
        if reveal_type == 'ROLE':
            # 역할 공개
            if speaker not in self.role_reveals:
                self.role_reveals[speaker] = {
                    'revealed_at': timestamp,
                    'trustworthiness': info_entry['trustworthiness'],
                    'claimed_role': 'Unknown',  # 실제 역할명은 별도 분석 필요
                    'verification_status': 'unverified'
                }
            
        elif reveal_type == 'INFO':
            # 정보 공개 (주로 경찰 조사 결과)
            info_data = {
                'speaker': speaker,
                'timestamp': timestamp,
                'info_type': 'investigation_or_special',
                'trustworthiness': info_entry['trustworthiness'],
                'content_summary': '세부 분석 필요'  # 실제 내용 분석은 별도 로직
            }
            self.investigation_results.append(info_data)
            
        elif reveal_type == 'DEDUCTION':
            # 추론 공개
            deduction_data = {
                'speaker': speaker,
                'timestamp': timestamp,
                'logic_strength': self._estimate_logic_strength(speaker),
                'trustworthiness': info_entry['trustworthiness']
            }
            self.deductions.append(deduction_data)
    
    def _calculate_trustworthiness(self, speaker: str, reveal_type: str) -> float:
        """정보의 신뢰도 계산 (0.0 ~ 1.0)"""
        
        base_trust = 0.7  # 기본 신뢰도
        
        # 역할 공개는 검증 가능하므로 높은 신뢰도
        if reveal_type == 'ROLE':
            base_trust = 0.8
        
        # 정보 공개는 중간 신뢰도 (검증 필요)
        elif reveal_type == 'INFO':
            base_trust = 0.6
        
        # 추론은 상대적으로 낮은 신뢰도
        elif reveal_type == 'DEDUCTION':
            base_trust = 0.5
        
        # 발언자의 이전 정보 공개 이력 고려
        speaker_history = [info for info in self.information_database if info['speaker'] == speaker]
        if len(speaker_history) > 2:  # 너무 많이 정보 공개하면 신뢰도 하락
            base_trust *= 0.9
        
        return round(base_trust, 2)
    
    def _estimate_logic_strength(self, speaker: str) -> float:
        """추론의 논리적 강도 추정 (0.0 ~ 1.0)"""
        
        # 기본 논리 강도
        base_strength = 0.6
        
        # 해당 플레이어의 이전 추론 성공률 등을 고려할 수 있음
        # 현재는 단순화하여 기본값 반환
        
        return base_strength
    
    def _detect_contradictions(self) -> List[Dict[str, Any]]:
        """모순 감지 - 역할 인덱스 테이블 기반"""
        current_contradictions = []
        
        # 역할 주장 모순 감지 (이미 실시간으로 처리됨)
        for player, claims in self.player_role_claims.items():
            unique_claims = set(claims)
            if len(unique_claims) > 1:
                # 역할 변경 히스토리 분석
                role_changes = []
                prev_role = None
                for i, role_idx in enumerate(claims):
                    current_role = self.role_index_map[role_idx]
                    if prev_role and prev_role != current_role:
                        role_changes.append({
                            'from': prev_role,
                            'to': current_role,
                            'turn': i
                        })
                    prev_role = current_role
                
                contradiction = {
                    'type': 'ROLE_CLAIM_CONTRADICTION',
                    'player': player,
                    'unique_roles': [self.role_index_map[idx] for idx in unique_claims],
                    'role_indices': list(unique_claims),
                    'claim_sequence': [self.role_index_map[idx] for idx in claims],
                    'role_changes': role_changes,
                    'severity': 'HIGH' if len(unique_claims) > 2 else 'MEDIUM'
                }
                current_contradictions.append(contradiction)
        
        # 정보 일관성 체크 추가
        self._check_information_consistency(current_contradictions)
        
        return current_contradictions
    
    def _check_information_consistency(self, contradictions_list: List[Dict[str, Any]]):
        """정보 일관성 체크"""
        # 경찰 조사 결과 vs 역할 주장 비교
        for investigation in self.investigation_results:
            target = investigation.get('target')
            claimed_role = investigation.get('result')
            
            if target in self.player_role_claims:
                player_claims = self.player_role_claims[target]
                if player_claims:
                    latest_claim_idx = player_claims[-1]
                    latest_claim = self.role_index_map[latest_claim_idx]
                    
                    # 경찰 조사 결과와 자기 주장이 다른 경우
                    if claimed_role and claimed_role != latest_claim:
                        contradictions_list.append({
                            'type': 'INVESTIGATION_CLAIM_MISMATCH',
                            'target_player': target,
                            'claimed_role': latest_claim,
                            'investigation_result': claimed_role,
                            'severity': 'CRITICAL'
                        })
    
    def get_role_claim_statistics(self) -> Dict[str, Any]:
        """역할 주장 통계 분석"""
        stats = {
            'claim_frequency': {role: 0 for role in self.role_index_map.values()},
            'most_claimed_role': None,
            'least_claimed_role': None,
            'players_without_claims': [],
            'suspicious_patterns': []
        }
        
        # 역할별 주장 빈도 계산
        for player, claims in self.player_role_claims.items():
            if not claims:
                stats['players_without_claims'].append(player)
            else:
                # 최신 주장 기준
                latest_role = self.role_index_map[claims[-1]]
                stats['claim_frequency'][latest_role] += 1
                
                # 의심스러운 패턴 감지
                if len(claims) > 2:  # 역할을 3번 이상 바꾼 경우
                    stats['suspicious_patterns'].append({
                        'player': player,
                        'pattern': 'EXCESSIVE_ROLE_CHANGES',
                        'change_count': len(set(claims)),
                        'claim_history': [self.role_index_map[idx] for idx in claims]
                    })
        
        # 가장/가장 적게 주장된 역할
        if stats['claim_frequency']:
            stats['most_claimed_role'] = max(stats['claim_frequency'], key=stats['claim_frequency'].get)
            stats['least_claimed_role'] = min(stats['claim_frequency'], key=stats['claim_frequency'].get)
        
        return stats
    
    def predict_real_roles(self) -> Dict[str, Any]:
        """역할 주장 패턴 분석을 통한 실제 역할 예측"""
        predictions = {}
        confidence_scores = {}
        
        for player in self.all_players:
            claims = self.player_role_claims.get(player, [])
            
            if not claims:
                # 역할을 주장하지 않은 플레이어 - 의심도 증가
                predictions[player] = {
                    'predicted_role': 'UNKNOWN',
                    'confidence': 0.0,
                    'reasoning': '역할 미공개'
                }
            elif len(set(claims)) == 1:
                # 일관된 주장 - 신뢰도 높음
                role_name = self.role_index_map[claims[0]]
                predictions[player] = {
                    'predicted_role': role_name,
                    'confidence': 0.8,
                    'reasoning': '일관된 역할 주장'
                }
            else:
                # 역할 변경 - 신뢰도 낮음
                latest_role = self.role_index_map[claims[-1]]
                predictions[player] = {
                    'predicted_role': latest_role,
                    'confidence': 0.3,
                    'reasoning': f'역할 변경 감지 ({len(set(claims))}가지 역할 주장)'
                }
        
        return {
            'predictions': predictions,
            'summary': {
                'total_players': len(self.all_players),
                'players_with_claims': len([p for p in self.all_players if self.player_role_claims.get(p)]),
                'consistent_claimers': len([p for p in self.all_players if len(set(self.player_role_claims.get(p, []))) <= 1]),
                'role_changers': len([p for p in self.all_players if len(set(self.player_role_claims.get(p, []))) > 1])
            }
        }
    
    def _get_database_summary(self) -> Dict[str, Any]:
        """정보 데이터베이스 요약"""
        
        # 타입별 카운트
        type_counts = {}
        for info in self.information_database:
            reveal_type = info['reveal_type']
            type_counts[reveal_type] = type_counts.get(reveal_type, 0) + 1
        
        # 플레이어별 정보 공개 횟수
        player_counts = {}
        for info in self.information_database:
            speaker = info['speaker']
            player_counts[speaker] = player_counts.get(speaker, 0) + 1
        
        # 가장 많이 정보를 공개한 플레이어
        most_revealing_player = None
        if player_counts:
            most_revealing_player = max(player_counts.keys(), key=lambda x: player_counts[x])
        
        return {
            'total_information_count': len(self.information_database),
            'type_breakdown': type_counts,
            'player_reveal_counts': player_counts,
            'most_revealing_player': {
                'player': most_revealing_player,
                'count': player_counts.get(most_revealing_player, 0)
            },
            'role_reveals_count': len(self.role_reveals),
            'investigation_results_count': len(self.investigation_results),
            'deductions_count': len(self.deductions),
            'contradictions_count': len(self.contradictions)
        }
    
    def get_sensor_data_for_player(self, target_player: str = None) -> Dict[str, Any]:
        """센서 시스템용 정보 데이터 반환 - 역할 추적 포함"""
        # 대상 플레이어 (없으면 자기 자신)
        target = target_player if target_player else self.my_name
        
        # 플레이어 역할 주장 히스토리
        role_history = self.get_player_role_claims_history(target)
        
        # 전체 정보 요약
        db_summary = self._get_database_summary()
        
        # 모순 감지 결과
        contradictions = self._detect_contradictions()
        target_contradictions = [c for c in contradictions if c.get('player') == target or c.get('target_player') == target]
        
        # 역할 예측
        role_predictions = self.predict_real_roles()
        target_prediction = role_predictions['predictions'].get(target, {})
        
        sensor_data = {
            'player_name': target,
            'role_claims': role_history,
            'prediction': target_prediction,
            'contradictions': target_contradictions,
            'information_pressure': self._calculate_information_pressure(),
            'total_reveals': len([info for info in self.information_database if info['speaker'] == target]),
            'database_summary': db_summary,
            'game_phase': self._determine_information_phase(),
            'role_statistics': self.get_role_claim_statistics()
        }
        
        # 대상별 추가 정보
        if target == self.my_name:
            # 자신에 대한 정보
            sensor_data.update({
                'should_reveal_role': len(role_history['role_indices']) == 0,  # 역할 미공개 시 true
                'reveal_urgency': 'HIGH' if not role_history['role_indices'] and len(self.information_database) > 3 else 'LOW',
                'information_advantage': self._calculate_information_advantage()
            })
        else:
            # 다른 플레이어에 대한 정보
            sensor_data.update({
                'trust_level': self._calculate_trustworthiness(target, 'ROLE'),
                'suspected_real_role': target_prediction.get('predicted_role', 'UNKNOWN'),
                'suspicious_behavior': len(target_contradictions) > 0
            })
        
        return sensor_data
    
    def _calculate_information_pressure(self) -> str:
        """정보 공개 압박 수준 계산"""
        
        total_players = len(self.all_players)
        total_reveals = len(self.information_database)
        my_reveals = len([info for info in self.information_database if info['speaker'] == self.my_name])
        
        # 다른 사람들의 평균 공개 횟수
        others_total_reveals = total_reveals - my_reveals
        others_count = total_players - 1
        others_avg_reveals = others_total_reveals / max(others_count, 1)
        
        # 압박 수준 판단
        if my_reveals == 0 and others_avg_reveals >= 1.5:
            return "high"  # 나만 정보 공개 안 함
        elif my_reveals < others_avg_reveals * 0.5:
            return "medium"  # 다른 사람들보다 적게 공개
        else:
            return "low"  # 적절한 수준
    
    def _calculate_information_advantage(self) -> Dict[str, Any]:
        """정보 우위 계산"""
        my_reveals = len([info for info in self.information_database if info['speaker'] == self.my_name])
        total_reveals = len(self.information_database)
        
        others_reveals = total_reveals - my_reveals
        avg_others_reveals = others_reveals / max(1, len(self.all_players) - 1)
        
        return {
            'my_reveal_count': my_reveals,
            'average_others_reveals': round(avg_others_reveals, 1),
            'information_balance': 'GIVING_TOO_MUCH' if my_reveals > avg_others_reveals * 1.5 else 
                                  'GIVING_TOO_LITTLE' if my_reveals < avg_others_reveals * 0.5 else 'BALANCED',
            'recommendation': self._get_information_strategy_recommendation(my_reveals, avg_others_reveals)
        }
    
    def _get_information_strategy_recommendation(self, my_reveals: int, avg_others: float) -> str:
        """정보 전략 추천"""
        if my_reveals > avg_others * 1.5:
            return "정보 공개를 줄이고 다른 플레이어들의 정보를 더 수집하세요"
        elif my_reveals < avg_others * 0.5:
            return "신뢰 구축을 위해 적당한 정보 공개가 필요합니다"
        else:
            return "현재 정보 공개 수준이 적절합니다"
    
    def get_information_about_player(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어에 대한 모든 정보 반환"""
        
        # 해당 플레이어가 공개한 정보
        reveals_by_player = [
            info for info in self.information_database 
            if info['speaker'] == target_player
        ]
        
        # 해당 플레이어의 역할 주장
        role_claim = self.role_reveals.get(target_player, None)
        
        # 해당 플레이어와 관련된 모순
        related_contradictions = [
            c for c in self.contradictions 
            if c.get('player') == target_player
        ]
        
        # 신뢰도 평가
        avg_trustworthiness = 0.0
        if reveals_by_player:
            avg_trustworthiness = sum(info['trustworthiness'] for info in reveals_by_player) / len(reveals_by_player)
        
        return {
            'player_name': target_player,
            'total_reveals': len(reveals_by_player),
            'reveals_by_type': {
                'ROLE': len([r for r in reveals_by_player if r['reveal_type'] == 'ROLE']),
                'INFO': len([r for r in reveals_by_player if r['reveal_type'] == 'INFO']),
                'DEDUCTION': len([r for r in reveals_by_player if r['reveal_type'] == 'DEDUCTION'])
            },
            'role_claim': role_claim,
            'contradictions': related_contradictions,
            'avg_trustworthiness': round(avg_trustworthiness, 2),
            'reveal_history': reveals_by_player
        }
    
    def _analyze_critical_information(self) -> Dict[str, Any]:
        """최근 공개 정보·모순·역할 충돌 요약"""
        return {
            'recent_reveals': list(self.information_database[-5:]),
            'contradictions': list(self.contradictions),
            'role_collisions': list(self.role_collisions),
        }

    def get_game_information_overview(self) -> Dict[str, Any]:
        """게임 전체 정보 현황 개요"""
        
        summary = self._get_database_summary()
        critical_analysis = self._analyze_critical_information()
        
        # 정보 공개 활발도
        total_players = len(self.all_players)
        reveals_per_player = summary['total_information_count'] / total_players
        
        activity_level = "low"
        if reveals_per_player >= 2.0:
            activity_level = "high"
        elif reveals_per_player >= 1.0:
            activity_level = "medium"
        
        return {
            'summary': summary,
            'critical_analysis': critical_analysis,
            'information_activity_level': activity_level,
            'reveals_per_player_avg': round(reveals_per_player, 2),
            'game_information_phase': self._determine_information_phase()
        }
    
    def _determine_information_phase(self) -> str:
        """게임의 정보 공개 단계 판단"""
        
        role_reveals_count = len(self.role_reveals)
        total_players = len(self.all_players)
        
        if role_reveals_count == 0:
            return "early_phase"  # 초기 단계 - 역할 공개 없음
        elif role_reveals_count <= total_players * 0.3:
            return "information_gathering"  # 정보 수집 단계
        elif role_reveals_count <= total_players * 0.6:
            return "revelation_phase"  # 본격 공개 단계
        else:
            return "endgame_phase"  # 종반 단계 - 대부분 역할 공개
    
    def detect_role_collisions(self) -> List[Dict[str, Any]]:
        """역할 중복 주장 감지 (A 케이스)"""
        current_collisions = []
        
        # 현재 각 역할을 주장하는 플레이어들 집계
        role_claimers = {}
        for player, claims in self.player_role_claims.items():
            if claims:  # 역할 주장이 있는 경우
                latest_role_index = claims[-1]  # 최신 주장
                latest_role = self.role_index_map[latest_role_index]
                
                if latest_role not in role_claimers:
                    role_claimers[latest_role] = []
                role_claimers[latest_role].append(player)
        
        # 역할별 제약 조건 체크
        for role, claimers in role_claimers.items():
            constraints = self.role_constraints.get(role, {'max_count': 1})
            max_allowed = constraints['max_count']
            if max_allowed is None:   # 시민은 몇 명이 주장해도 충돌 아님
                continue

            if len(claimers) > max_allowed:
                # 역할 중복 발견!
                collision = {
                    'type': 'ROLE_COLLISION',
                    'role': role,
                    'role_index': self.role_name_to_index[role],
                    'claimers': claimers,
                    'claimer_count': len(claimers),
                    'max_allowed': max_allowed,
                    'severity': 'CRITICAL' if role in ['POLICE', 'DOCTOR'] else 'HIGH',
                    'detected_at': len(self.information_database)
                }
                current_collisions.append(collision)
                
                print(f"🚨 duplicate role: {len(claimers)} players claim {role} ({', '.join(claimers)})")
        
        # 새로운 충돌만 저장 (중복 방지)
        for collision in current_collisions:
            collision_key = f"{collision['role']}_{sorted(collision['claimers'])}"
            existing = any(
                c.get('role') == collision['role'] and 
                set(c.get('claimers', [])) == set(collision['claimers'])
                for c in self.role_collisions
            )
            if not existing:
                self.role_collisions.append(collision)
        
        return current_collisions
    
    def get_role_collision_analysis(self) -> Dict[str, Any]:
        """역할 중복 상황 분석"""
        collisions = self.detect_role_collisions()
        
        analysis = {
            'total_collisions': len(collisions),
            'critical_collisions': len([c for c in collisions if c['severity'] == 'CRITICAL']),
            'collision_details': collisions,
            'most_contested_role': None,
            'suspicious_players': []
        }
        
        if collisions:
            # 가장 많이 경쟁하는 역할 찾기
            max_claimers = max(collisions, key=lambda x: x['claimer_count'])
            analysis['most_contested_role'] = {
                'role': max_claimers['role'],
                'claimers': max_claimers['claimers'],
                'count': max_claimers['claimer_count']
            }
            
            # 여러 충돌에 연루된 의심스러운 플레이어들
            all_collision_players = []
            for collision in collisions:
                all_collision_players.extend(collision['claimers'])
            
            from collections import Counter
            player_collision_count = Counter(all_collision_players)
            analysis['suspicious_players'] = [
                {'player': player, 'collision_count': count}
                for player, count in player_collision_count.items()
                if count > 1  # 여러 충돌에 연루된 플레이어
            ]
        
        return analysis
    
    def check_player_in_collisions(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어가 역할 충돌에 연루되었는지 체크"""
        collisions = self.detect_role_collisions()
        
        player_collisions = [
            c for c in collisions 
            if target_player in c.get('claimers', [])
        ]
        
        return {
            'player': target_player,
            'is_in_collision': len(player_collisions) > 0,
            'collision_count': len(player_collisions),
            'involved_collisions': player_collisions,
            'risk_level': 'HIGH' if len(player_collisions) > 0 else 'LOW'
        }
    
    def get_unique_role_verification(self) -> Dict[str, Any]:
        """특수 역할(경찰, 의사) 검증 상태"""
        unique_roles = ['POLICE', 'DOCTOR']
        verification = {}
        
        for role in unique_roles:
            claimers = []
            for player, claims in self.player_role_claims.items():
                if claims and self.role_index_map[claims[-1]] == role:
                    claimers.append(player)
            
            verification[role] = {
                'claimers': claimers,
                'claimer_count': len(claimers),
                'status': 'VERIFIED' if len(claimers) == 1 else 
                         'COLLISION' if len(claimers) > 1 else 'UNCLAIMED',
                'needs_investigation': len(claimers) > 1
            }
        
        return verification
    
    def _extract_investigation_result(self, investigator: str, content: str) -> Dict[str, Any]:
        """조사 결과 추출 (REVEAL(INFO) 패턴에서)"""
        content_lower = content.lower()
        
        # 조사 대상 찾기 - 플레이어 이름들 체크
        target_player = None
        for player in self.all_players:
            if player.lower() in content_lower and player != investigator:
                target_player = player
                break
        
        if not target_player:
            return None
        
        # 조사 결과 추출
        result = None
        if any(keyword in content_lower for keyword in ['마피아', 'mafia', '악역', '범인']):
            result = 'MAFIA'
        elif any(keyword in content_lower for keyword in ['시민', 'villager', '일반인', '평민', '선량한']):
            result = 'VILLAGER'
        elif any(keyword in content_lower for keyword in ['의사', 'doctor']):
            result = 'DOCTOR'
        elif any(keyword in content_lower for keyword in ['경찰', 'police']):
            result = 'POLICE'
        elif any(keyword in content_lower for keyword in ['무죄', '선량', '깨끗']):
            result = 'INNOCENT'  # 일반적인 무죄 판정
        elif any(keyword in content_lower for keyword in ['유죄', '수상', '의심']):
            result = 'GUILTY'    # 일반적인 유죄 판정
        
        if result:
            return {
                'investigator': investigator,
                'target': target_player,
                'result': result,
                'original_content': content,
                'turn': len(self.information_database)
            }
        
        return None
    
    def _check_investigation_vs_claim_contradiction(self, target_player: str, claimed_role: str = None, investigation_result: Dict = None) -> List[Dict[str, Any]]:
        """B 케이스: 조사 결과 vs 역할 주장 모순 감지"""
        contradictions = []
        
        # 케이스 1: 새로운 역할 주장 vs 기존 조사 결과
        if claimed_role:
            for investigation in self.investigation_results:
                if investigation['target'] == target_player:
                    investigation_says = investigation['result']
                    player_claims = claimed_role
                    
                    # 모순 체크
                    is_contradiction = self._is_investigation_claim_contradiction(investigation_says, player_claims)
                    if is_contradiction:
                        contradiction = {
                            'type': 'INVESTIGATION_VS_CLAIM',
                            'target_player': target_player,
                            'investigator': investigation['investigator'],
                            'investigation_result': investigation_says,
                            'claimed_role': player_claims,
                            'severity': 'CRITICAL',
                            'detected_at': len(self.information_database),
                            'description': f"{investigation['investigator']}의 조사: {investigation_says} vs {target_player}의 주장: {player_claims}"
                        }
                        contradictions.append(contradiction)
                        print(f"🚨 investigation contradiction: {investigation['investigator']} found {target_player} = {investigation_says}, but {target_player} claims {player_claims}")
        
        # 케이스 2: 새로운 조사 결과 vs 기존 역할 주장
        if investigation_result:
            target = investigation_result['target']
            investigation_says = investigation_result['result']
            
            # 해당 플레이어의 기존 역할 주장들 확인
            if target in self.player_role_claims and self.player_role_claims[target]:
                latest_claim_index = self.player_role_claims[target][-1]
                latest_claim = self.role_index_map[latest_claim_index]
                
                # 모순 체크
                is_contradiction = self._is_investigation_claim_contradiction(investigation_says, latest_claim)
                if is_contradiction:
                    contradiction = {
                        'type': 'INVESTIGATION_VS_CLAIM',
                        'target_player': target,
                        'investigator': investigation_result['investigator'],
                        'investigation_result': investigation_says,
                        'claimed_role': latest_claim,
                        'severity': 'CRITICAL',
                        'detected_at': len(self.information_database),
                        'description': f"{investigation_result['investigator']}의 조사: {investigation_says} vs {target}의 주장: {latest_claim}"
                    }
                    contradictions.append(contradiction)
                    print(f"🚨 investigation contradiction: {investigation_result['investigator']} found {target} = {investigation_says}, but {target} claims {latest_claim}")
        
        return contradictions
    
    def _is_investigation_claim_contradiction(self, investigation_result: str, claimed_role: str) -> bool:
        """
        조사 결과와 역할 주장 간의 모순 판별 (현실적인 경찰 능력)
        경찰은 MAFIA vs INNOCENT만 구분 가능
        """
        # 정규화
        investigation_result = investigation_result.upper()
        claimed_role = claimed_role.upper()
        
        # 모순 케이스들
        if investigation_result == "MAFIA":
            # 마피아 조사 결과인데 선량한 역할 주장
            good_roles = ["VILLAGER", "POLICE", "DOCTOR"] 
            return claimed_role in good_roles
            
        elif investigation_result == "INNOCENT":
            # 무고한 시민 조사 결과인데 마피아 주장  
            return claimed_role == "MAFIA"
            
        return False
    
    def get_investigation_claim_analysis(self) -> Dict[str, Any]:
        """조사 결과 vs 역할 주장 분석 요약"""
        analysis = {
            'total_investigations': len(self.investigation_results),
            'total_contradictions': len([c for c in self.contradictions if c.get('type') == 'INVESTIGATION_VS_CLAIM']),
            'contradiction_details': [],
            'suspicious_investigators': [],
            'suspicious_targets': []
        }
        
        # 모순 세부사항
        for contradiction in self.contradictions:
            if contradiction.get('type') == 'INVESTIGATION_VS_CLAIM':
                analysis['contradiction_details'].append(contradiction)
        
        # 의심스러운 조사자들 (모순이 많은)
        investigator_contradictions = {}
        for contradiction in analysis['contradiction_details']:
            investigator = contradiction['investigator']
            if investigator not in investigator_contradictions:
                investigator_contradictions[investigator] = 0
            investigator_contradictions[investigator] += 1
        
        analysis['suspicious_investigators'] = [
            {'investigator': inv, 'contradiction_count': count}
            for inv, count in investigator_contradictions.items()
            if count > 0
        ]
        
        # 의심스러운 대상들 (모순에 연루된)
        target_contradictions = {}
        for contradiction in analysis['contradiction_details']:
            target = contradiction['target_player']
            if target not in target_contradictions:
                target_contradictions[target] = 0
            target_contradictions[target] += 1
        
        analysis['suspicious_targets'] = [
            {'target': target, 'contradiction_count': count}
            for target, count in target_contradictions.items()
            if count > 0
        ]
        
        return analysis
    
    def get_player_all_speeches(self, player_name: str) -> List[str]:
        """특정 플레이어의 모든 발언 수집"""
        player_speeches = []
        
        for entry in self.information_database:
            if entry['speaker'] == player_name:
                # 원본 발언 + 구조화된 발언
                speech_info = f"턴 {entry.get('turn', '?')}: {entry.get('original_content', '')}"
                if entry.get('structured_speech'):
                    speech_info += f" → {entry['structured_speech']}"
                player_speeches.append(speech_info)
        
        return player_speeches
    
    def get_mentions_about_players(self, target_players: List[str]) -> List[str]:
        """다른 사람들이 특정 플레이어들을 언급한 발언들 수집"""
        mentions = []
        
        for entry in self.information_database:
            speaker = entry['speaker']
            content = entry.get('original_content', '').lower()
            
            # 타겟 플레이어들이 아닌 다른 사람의 발언에서
            if speaker not in target_players:
                # 타겟 플레이어들이 언급되었는지 확인
                for target in target_players:
                    if target.lower() in content:
                        mention_info = f"턴 {entry.get('turn', '?')}: {speaker}: {entry.get('original_content', '')}"
                        mentions.append(mention_info)
                        break  # 한 번만 추가
        
        return mentions
    
    def build_contradiction_judgment_context(self, contradiction: Dict) -> Dict[str, Any]:
        """모순 판단을 위한 맥락 정보 구성"""
        involved_players = []
        
        # 모순 유형별로 관련 플레이어 추출
        if contradiction['type'] == 'ROLE_COLLISION':
            involved_players = [contradiction['player1'], contradiction['player2']]
        elif contradiction['type'] == 'INVESTIGATION_VS_CLAIM':
            involved_players = [contradiction['investigator'], contradiction['target_player']]
        
        context = {
            'contradiction_details': contradiction,
            'involved_players': involved_players,
            'player_speeches': {},
            'third_party_mentions': [],
            'game_context': {
                'current_turn': self.current_turn,
                'total_players': len(self.all_players),
                'my_name': self.my_name
            }
        }
        
        # 각 관련 플레이어의 모든 발언 수집
        for player in involved_players:
            context['player_speeches'][player] = self.get_player_all_speeches(player)
        
        # 제3자 언급들 수집
        context['third_party_mentions'] = self.get_mentions_about_players(involved_players)
        
        return context
    
    def judge_contradiction_with_llm(self, contradiction: Dict) -> Dict[str, Any]:
        """LLM을 통한 모순 판단"""
        if not hasattr(self, 'get_llm_response_func') or not self.get_llm_response_func:
            # LLM 함수가 없으면 기본 판단 반환
            return self._get_default_judgment(contradiction)
        
        # 맥락 정보 구성
        context = self.build_contradiction_judgment_context(contradiction)
        
        # LLM 프롬프트 생성
        prompt = self._build_judgment_prompt(context)
        
        try:
            # LLM 호출
            llm_response = self.get_llm_response_func(prompt)
            judgment = self._parse_judgment_response(llm_response, context)
            
            # 판단 결과 저장
            self.contradiction_judgments.append({
                'contradiction_id': len(self.contradictions),
                'judgment': judgment,
                'timestamp': self.current_turn,
                'context_used': context
            })
            
            print(f"🤖 LLM contradiction judgment: {judgment.get('summary', '')}")
            return judgment
            
        except Exception as e:
            print(f"❌ LLM judgment failed: {e}")
            return self._get_default_judgment(contradiction)
    
    def _build_judgment_prompt(self, context: Dict) -> str:
        """모순 판단을 위한 LLM 프롬프트 생성"""
        contradiction = context['contradiction_details']
        involved_players = context['involved_players']
        
        prompt = f""" 마피아 게임에서 모순이 감지되었습니다!

【모순 상황】
- 유형: {contradiction['type']}
- 관련자: {', '.join(involved_players)}
- 설명: {contradiction.get('description', '')}
- 심각도: {contradiction.get('severity', 'MEDIUM')}

"""
        
        # 각 플레이어의 발언들
        for player in involved_players:
            speeches = context['player_speeches'].get(player, [])
            prompt += f"【{player}의 모든 발언】\n"
            if speeches:
                for speech in speeches[-10:]:  # 최근 10개만
                    prompt += f"- {speech}\n"
            else:
                prompt += "- (발언 없음)\n"
            prompt += "\n"
        
        # 제3자 언급들
        mentions = context['third_party_mentions']
        prompt += "【다른 플레이어들의 관련 언급】\n"
        if mentions:
            for mention in mentions[-15:]:  # 최근 15개만
                prompt += f"- {mention}\n"
        else:
            prompt += "- (언급 없음)\n"
        prompt += "\n"
        
        prompt += """【판단 요청】
다음 형식으로 답변해주세요:

CREDIBILITY_ANALYSIS:
{플레이어명}: {신뢰도 점수 0-100} - {이유}

CONTRADICTION_SEVERITY: {LOW/MEDIUM/HIGH/CRITICAL}

LIKELY_LIAR: {거짓말 가능성이 높은 플레이어명}

RECOMMENDED_ACTION: {ATTACK_[플레이어]/DEFEND_[플레이어]/INVESTIGATE_MORE/STAY_NEUTRAL}

CONFIDENCE: {판단 확신도 0-100}

EXPLANATION: {상세한 분석 설명}
"""
        
        return prompt
    
    def _parse_judgment_response(self, llm_response: str, context: Dict) -> Dict[str, Any]:
        """LLM 응답을 파싱하여 판단 결과 구성"""
        lines = llm_response.strip().split('\n')
        judgment = {
            'credibility_analysis': {},
            'contradiction_severity': 'MEDIUM',
            'likely_liar': None,
            'recommended_action': 'STAY_NEUTRAL',
            'confidence': 50,
            'explanation': '',
            'summary': ''
        }
        
        current_section = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            if line.startswith('CREDIBILITY_ANALYSIS:'):
                current_section = 'credibility'
                continue
            elif line.startswith('CONTRADICTION_SEVERITY:'):
                judgment['contradiction_severity'] = line.split(':', 1)[1].strip()
                continue
            elif line.startswith('LIKELY_LIAR:'):
                judgment['likely_liar'] = line.split(':', 1)[1].strip()
                continue
            elif line.startswith('RECOMMENDED_ACTION:'):
                judgment['recommended_action'] = line.split(':', 1)[1].strip()
                continue
            elif line.startswith('CONFIDENCE:'):
                try:
                    judgment['confidence'] = int(line.split(':', 1)[1].strip())
                except:
                    judgment['confidence'] = 50
                continue
            elif line.startswith('EXPLANATION:'):
                judgment['explanation'] = line.split(':', 1)[1].strip()
                current_section = 'explanation'
                continue
            
            # 섹션별 처리
            if current_section == 'credibility' and ':' in line:
                parts = line.split(':', 1)
                if len(parts) == 2:
                    player = parts[0].strip()
                    rest = parts[1].strip()
                    # 점수와 이유 분리
                    if ' - ' in rest:
                        score_str, reason = rest.split(' - ', 1)
                        try:
                            score = int(score_str.strip())
                        except:
                            score = 50
                    else:
                        score = 50
                        reason = rest
                    
                    judgment['credibility_analysis'][player] = {
                        'score': score,
                        'reason': reason
                    }
            elif current_section == 'explanation':
                judgment['explanation'] += ' ' + line
        
        # 요약 생성
        if judgment['likely_liar']:
            judgment['summary'] = f"{judgment['likely_liar']}가 거짓말 (확신도: {judgment['confidence']}%)"
        
        return judgment
    
    def _get_default_judgment(self, contradiction: Dict) -> Dict[str, Any]:
        """LLM 사용 불가시 기본 판단"""
        return {
            'credibility_analysis': {},
            'contradiction_severity': contradiction.get('severity', 'MEDIUM'),
            'likely_liar': None,
            'recommended_action': 'INVESTIGATE_MORE',
            'confidence': 30,
            'explanation': 'LLM 판단 불가로 기본 응답',
            'summary': '추가 조사 필요'
        }

def create_information_tracker(my_name: str, all_players: List[str]) -> InformationTracker:
    """정보 추적기 생성 함수"""
    return InformationTracker(my_name, all_players)

class PatternRecommender:
    """발언 패턴 추천 전용 클래스"""
    
    def __init__(self, get_llm_response_func):
        self.get_llm_response = get_llm_response_func
        self.speech_patterns = SpeechPatterns()
    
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
    
    def recommend_contextual_pattern(self, sensor_data: Dict[str, Any], 
                                   alive_players: List[str],
                                   current_phase: str = "discussion",
                                   urgency_level: str = "normal") -> Dict[str, Any]:
        """맥락과 긴급도를 고려한 패턴 추천"""
        
        # 긴급도별 필터링
        base_patterns = self.suggest_npc_patterns(sensor_data, alive_players)
        
        if urgency_level == "high":
            # 긴급 상황: high priority 패턴만
            filtered_patterns = [p for p in base_patterns if p['priority'] == 'high']
        elif urgency_level == "low":
            # 여유 상황: 모든 패턴 사용 가능
            filtered_patterns = base_patterns
        else:
            # 일반 상황: high, medium priority 패턴
            filtered_patterns = [p for p in base_patterns if p['priority'] in ['high', 'medium']]
        
        # 페이즈별 조정
        if current_phase == "voting":
            # 투표 시간에는 VOTE_PROPOSE 우선순위 상승
            for pattern in filtered_patterns:
                if pattern['pattern'] == 'VOTE_PROPOSE':
                    pattern['priority'] = 'high'
        
        elif current_phase == "night":
            # 밤 시간에는 정보 공개 패턴 우선순위 하락
            for pattern in filtered_patterns:
                if pattern['pattern'] == 'REVEAL':
                    pattern['priority'] = 'low'
        
        return {
            'recommended_patterns': filtered_patterns,
            'context': {
                'phase': current_phase,
                'urgency': urgency_level,
                'total_options': len(filtered_patterns)
            }
        }
    
    def get_pattern_usage_statistics(self, speech_history: List[Dict]) -> Dict[str, Any]:
        """패턴 사용 통계 분석"""
        
        pattern_counts = {}
        player_pattern_usage = {}
        
        for speech in speech_history:
            pattern = speech.get('pattern', 'UNKNOWN')
            speaker = speech.get('speaker', 'UNKNOWN')
            
            # 전체 패턴 카운트
            if pattern not in pattern_counts:
                pattern_counts[pattern] = 0
            pattern_counts[pattern] += 1
            
            # 플레이어별 패턴 사용
            if speaker not in player_pattern_usage:
                player_pattern_usage[speaker] = {}
            if pattern not in player_pattern_usage[speaker]:
                player_pattern_usage[speaker][pattern] = 0
            player_pattern_usage[speaker][pattern] += 1
        
        # 가장 많이 사용된 패턴
        most_used_pattern = max(pattern_counts.keys(), key=lambda x: pattern_counts[x]) if pattern_counts else None
        
        # 가장 적게 사용된 패턴
        least_used_pattern = min(pattern_counts.keys(), key=lambda x: pattern_counts[x]) if pattern_counts else None
        
        return {
            'total_patterns': pattern_counts,
            'player_usage': player_pattern_usage,
            'most_used': {
                'pattern': most_used_pattern,
                'count': pattern_counts.get(most_used_pattern, 0)
            },
            'least_used': {
                'pattern': least_used_pattern,
                'count': pattern_counts.get(least_used_pattern, 0)
            },
            'diversity_score': len(pattern_counts) / max(len(SpeechPatterns.PATTERNS), 1)  # 패턴 다양성 점수
        }

    def generate_contextual_speech_from_pattern(self, pattern_selection, current_situation, 
                                              my_name: str, speech_style="natural",
                                              speech_context_storage=None):
        """컨텍스트를 고려한 발언 생성"""
        try:
            selected_pattern = pattern_selection['selected_pattern']
            selected_parameter = pattern_selection['selected_parameter']
            reasoning = pattern_selection['reasoning']
            
            # 방어 패턴인 경우 공격 컨텍스트 추가
            context_info = ""
            if selected_pattern == 'DEFEND' and selected_parameter == my_name:
                attack_context = self._get_attack_context_for_player(my_name, speech_context_storage)
                if attack_context['attacks']:
                    context_info = f"\n\n나에 대한 최근 의심/공격 발언들:\n"
                    for attack in attack_context['attacks']:
                        context_info += f"- {attack['speaker']}: \"{attack['original_content']}\"\n"
                    context_info += f"\n위 발언들에 대해 적절히 해명/방어하는 발언을 생성하세요."
            
            # 공격 패턴인 경우 기존 공격 컨텍스트 확인
            elif selected_pattern == 'ATTACK' and speech_context_storage:
                mentioned_players = speech_context_storage.get_all_mentioned_players()
                if selected_parameter in mentioned_players:
                    existing_attacks = self._get_attack_context_for_player(selected_parameter, speech_context_storage)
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
    
    def _get_attack_context_for_player(self, target_player: str, speech_context_storage=None) -> Dict[str, Any]:
        """특정 플레이어에 대한 공격 컨텍스트 반환 (SpeechContextStorage 사용)"""
        if speech_context_storage:
            return speech_context_storage.get_attacks_against_player(target_player)
        return {'target_player': target_player, 'attacks': [], 'attack_count': 0, 'main_accusers': []}

def create_pattern_recommender(get_llm_response_func) -> PatternRecommender:
    """패턴 추천기 생성 함수"""
    return PatternRecommender(get_llm_response_func)
