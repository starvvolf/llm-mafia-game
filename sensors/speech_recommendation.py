"""
발언 추천 및 생성 시스템
- 기존 sensors.py의 발언 추천 기능을 독립적인 클래스로 분리
- 코드는 그대로 유지하되 더 체계적으로 구조화
"""

import json
import re
from typing import Dict, List, Any, Optional
from .core import SpeechPatterns, SpeechContextStorage


class SpeechRecommendationEngine:
    """발언 추천 엔진 - 상황에 맞는 최적의 발언 패턴 선택"""
    
    def __init__(self, get_llm_response_func):
        self.get_llm_response = get_llm_response_func
        self.speech_patterns = SpeechPatterns()
        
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

    def suggest_npc_patterns(self, sensor_data: Dict[str, Any], alive_players: List[str]) -> List[Dict[str, Any]]:
        """NPC 발언용 패턴 추천"""
        return SpeechPatterns.suggest_patterns_for_npc(sensor_data, alive_players)


class SpeechContextAnalyzer:
    """발언 컨텍스트 분석 - 특정 플레이어에 대한 공격/방어 발언 추출"""
    
    def __init__(self, speech_context_storage: SpeechContextStorage):
        self.speech_context_storage = speech_context_storage
    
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

    def get_player_interaction_summary(self, target_player: str) -> Dict[str, Any]:
        """특정 플레이어와의 상호작용 요약"""
        attacks = self.get_attack_context_for_player(target_player)
        defenses = self.get_defense_context_for_player(target_player)
        
        return {
            'player': target_player,
            'total_mentions': len(self.speech_context_storage.player_mentions.get(target_player, [])),
            'attacks': attacks,
            'defenses': defenses,
            'net_sentiment': defenses['defense_count'] - attacks['attack_count']
        }


class SpeechGenerator:
    """발언 생성기 - 패턴과 컨텍스트를 바탕으로 실제 발언 생성"""
    
    def __init__(self, get_llm_response_func, context_analyzer: Optional[SpeechContextAnalyzer] = None):
        self.get_llm_response = get_llm_response_func
        self.context_analyzer = context_analyzer
    
    def generate_contextual_speech_from_pattern(self, pattern_selection: Dict[str, Any], 
                                              current_situation: str,
                                              my_name: str, 
                                              speech_style: str = "natural") -> str:
        """컨텍스트를 고려한 발언 생성"""
        try:
            selected_pattern = pattern_selection['selected_pattern']
            selected_parameter = pattern_selection['selected_parameter']
            reasoning = pattern_selection['reasoning']
            
            # 방어 패턴인 경우 공격 컨텍스트 추가
            context_info = ""
            if self.context_analyzer and selected_pattern == 'DEFEND' and selected_parameter == my_name:
                attack_context = self.context_analyzer.get_attack_context_for_player(my_name)
                if attack_context['attacks']:
                    context_info = f"\n\n나에 대한 최근 의심/공격 발언들:\n"
                    for attack in attack_context['attacks']:
                        context_info += f"- {attack['speaker']}: \"{attack['original_content']}\"\n"
                    context_info += f"\n위 발언들에 대해 적절히 해명/방어하는 발언을 생성하세요."
            
            # 공격 패턴인 경우 기존 공격 컨텍스트 확인
            elif (self.context_analyzer and selected_pattern == 'ATTACK' and 
                  selected_parameter in self.context_analyzer.speech_context_storage.get_all_mentioned_players()):
                existing_attacks = self.context_analyzer.get_attack_context_for_player(selected_parameter)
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

    def generate_speech_from_pattern(self, pattern_selection: Dict[str, Any], 
                                   current_situation: str, 
                                   speech_style: str = "natural") -> str:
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


class SmartSpeechSystem:
    """통합 발언 시스템 - 추천, 분석, 생성을 모두 통합"""
    
    def __init__(self, get_llm_response_func, speech_context_storage: Optional[SpeechContextStorage] = None):
        self.recommendation_engine = SpeechRecommendationEngine(get_llm_response_func)
        
        if speech_context_storage:
            self.context_analyzer = SpeechContextAnalyzer(speech_context_storage)
            self.speech_generator = SpeechGenerator(get_llm_response_func, self.context_analyzer)
        else:
            self.context_analyzer = None
            self.speech_generator = SpeechGenerator(get_llm_response_func)
    
    def recommend_and_generate_speech(self, sensor_data: Dict[str, Any],
                                    alive_players: List[str],
                                    current_situation: str,
                                    current_discussion: str = "",
                                    my_goal: str = "survive",
                                    speech_style: str = "natural") -> Dict[str, Any]:
        """발언 추천부터 생성까지 원스톱 처리"""
        
        # 1. 패턴 추천
        pattern_selection = self.recommendation_engine.suggest_best_pattern_for_situation(
            sensor_data, alive_players, current_discussion, my_goal
        )
        
        # 2. 발언 생성
        my_name = sensor_data.get('my_name', 'Player')
        
        if self.context_analyzer:
            # 컨텍스트 분석 기반 생성
            generated_speech = self.speech_generator.generate_contextual_speech_from_pattern(
                pattern_selection, current_situation, my_name, speech_style
            )
        else:
            # 기본 생성
            generated_speech = self.speech_generator.generate_speech_from_pattern(
                pattern_selection, current_situation, speech_style
            )
        
        return {
            'pattern_selection': pattern_selection,
            'generated_speech': generated_speech,
            'system_info': {
                'recommendation_engine': 'SpeechRecommendationEngine',
                'context_analyzer': 'SpeechContextAnalyzer' if self.context_analyzer else None,
                'speech_generator': 'SpeechGenerator'
            }
        }

    def get_available_patterns(self, sensor_data: Dict[str, Any], alive_players: List[str]) -> List[Dict[str, Any]]:
        """현재 상황에서 사용 가능한 패턴들 조회"""
        return self.recommendation_engine.suggest_npc_patterns(sensor_data, alive_players)

    def analyze_player_context(self, target_player: str, recent_turns: int = 5) -> Optional[Dict[str, Any]]:
        """특정 플레이어에 대한 컨텍스트 분석"""
        if self.context_analyzer:
            return self.context_analyzer.get_player_interaction_summary(target_player)
        return None


# 팩토리 함수들
def create_speech_recommendation_engine(get_llm_response_func) -> SpeechRecommendationEngine:
    """발언 추천 엔진 생성"""
    return SpeechRecommendationEngine(get_llm_response_func)

def create_speech_context_analyzer(speech_context_storage: SpeechContextStorage) -> SpeechContextAnalyzer:
    """발언 컨텍스트 분석기 생성"""
    return SpeechContextAnalyzer(speech_context_storage)

def create_speech_generator(get_llm_response_func, context_analyzer: Optional[SpeechContextAnalyzer] = None) -> SpeechGenerator:
    """발언 생성기 생성"""
    return SpeechGenerator(get_llm_response_func, context_analyzer)

def create_smart_speech_system(get_llm_response_func, speech_context_storage: Optional[SpeechContextStorage] = None) -> SmartSpeechSystem:
    """통합 발언 시스템 생성"""
    return SmartSpeechSystem(get_llm_response_func, speech_context_storage) 