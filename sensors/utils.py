"""
센서 시스템 유틸리티 모듈
- 기존 코드에서 사용하던 Role, TestPlayer 등 유틸리티 제공
- 기존 코드와의 호환성 유지
"""

from enum import Enum
from typing import Any, Dict, List, Optional

# Role 정의 (기존 코드 호환)
class Role(Enum):
    VILLAGER = "Villager"
    MAFIA = "Mafia" 
    POLICE = "Police"
    DOCTOR = "Doctor"

class TestPlayer:
    """테스트용 플레이어 클래스"""
    
    def __init__(self, player_name: str, role: Role, alive: bool = True):
        self.player_name = player_name
        self.role = role
        self.alive = alive
    
    def __str__(self):
        status = "생존" if self.alive else "사망"
        return f"{self.player_name}({self.role.value}, {status})"
    
    def __repr__(self):
        return self.__str__()

def get_llm_response_with_fallback(prompt: str, get_llm_response_func, fallback_response: str = "응답을 생성할 수 없습니다.") -> str:
    """LLM 응답을 받되 실패 시 대체 응답 반환"""
    try:
        return get_llm_response_func(prompt)
    except Exception as e:
        print(f"⚠️ LLM call failed: {e}")
        return fallback_response

def create_test_players(names: List[str], roles: List[Role] = None) -> List[TestPlayer]:
    """테스트용 플레이어들 생성"""
    if roles is None:
        # 기본 역할 배정: 첫 번째는 마피아, 두 번째는 경찰, 나머지는 시민
        roles = []
        for i, _ in enumerate(names):
            if i == 0:
                roles.append(Role.MAFIA)
            elif i == 1:
                roles.append(Role.POLICE)
            else:
                roles.append(Role.VILLAGER)
    
    players = []
    for name, role in zip(names, roles):
        players.append(TestPlayer(name, role))
    
    return players

def create_test_sensor_data(my_name: str, **kwargs) -> Dict[str, Any]:
    """테스트용 센서 데이터 생성"""
    default_data = {
        'my_name': my_name,
        'am_i_under_strong_suspicion': False,
        'do_i_have_critical_unrevealed_info': False,
        'is_majority_vote_target_clear': False,
        'is_my_team_in_critical_danger': False,
        'am_i_isolated': False,
        'my_strongest_ally': None,
        'my_biggest_enemy': None,
        'my_avg_reputation': 0.0,
        'allies_count': 0,
        'enemies_count': 0,
        'suspicion_scores': {}
    }
    
    # kwargs로 받은 값들로 업데이트
    default_data.update(kwargs)
    return default_data

def print_test_result(test_name: str, success: bool, details: str = ""):
    """테스트 결과 출력"""
    status = "✅ 성공" if success else "❌ 실패"
    print(f"{status} {test_name}")
    if details:
        print(f"   {details}")

def mock_llm_response(prompt: str) -> str:
    """목 LLM 응답 (테스트용)"""
    if "JSON" in prompt and "selected_pattern" in prompt:
        # 패턴 선택 응답
        return '''
        {
            "selected_pattern": "DEFEND",
            "selected_parameter": "Alex",
            "reasoning": "강한 의심을 받고 있어 자기 방어가 필요",
            "confidence": 0.8,
            "structured_output": "Alex:DEFEND(Alex)"
        }
        '''
    elif "발언:" in prompt:
        # 발언 생성 응답
        return "저는 무고합니다. 여러분들이 오해하고 계시는 것 같아요."
    elif "pattern" in prompt and "parameter" in prompt:
        # 패턴 분석 응답
        return '''
        {
            "pattern": "ATTACK",
            "parameter": "Alex",
            "structured_output": "Charlie:ATTACK(Alex)"
        }
        '''
    else:
        # 기본 상황 분석 응답
        return '''
        {
            "am_i_under_strong_suspicion": true,
            "do_i_have_critical_unrevealed_info": false,
            "is_majority_vote_target_clear": false,
            "is_my_team_in_critical_danger": false,
            "suspicion_scores": {
                "Charlie": 2,
                "Dana": 1
            }
        }
        '''

# 기존 코드 호환성을 위한 alias
TestRole = Role 