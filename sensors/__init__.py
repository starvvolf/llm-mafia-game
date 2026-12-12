"""
Sensors 패키지 - 마피아 게임 AI 센서 시스템

기존 src/sensors.py의 모든 기능을 모듈화하여 제공합니다.
코드는 그대로 유지하되 사용하기 편리하도록 구조화했습니다.
"""

# 핵심 클래스들 임포트
from .core import (
    NewSensorSystem,
    SpeechPatternAnalyzer, 
    RelationshipTracker,
    SpeechPatterns,
    SpeechContextStorage
)

# 새로운 발언 추천 시스템 클래스들 임포트
from .speech_recommendation import (
    SpeechRecommendationEngine,
    SpeechContextAnalyzer,
    SpeechGenerator,
    SmartSpeechSystem
)

# 생성 함수들 임포트
from .factory import (
    create_new_sensor_system,
    create_speech_pattern_analyzer,
    create_relationship_tracker,
    create_speech_context_storage,
    # 새로운 팩토리 함수들
    create_speech_recommendation_engine,
    create_speech_context_analyzer,
    create_speech_generator,
    create_smart_speech_system,
    # 통합 생성 함수들
    create_full_sensor_suite,
    create_speech_only_suite
)

# 유틸리티 및 테스트 도구
from .utils import (
    Role,
    TestPlayer,
    get_llm_response_with_fallback
)

# 테스트 모듈
try:
    from .test import (
        run_comprehensive_test,
        run_quick_test,
        create_test_environment
    )
except ImportError:  # 테스트 모듈은 저장소에 포함하지 않음
    run_comprehensive_test = run_quick_test = create_test_environment = None

# 버전 정보
__version__ = "1.0.0"
__author__ = "Mafia Game AI Team"

# 패키지 레벨에서 쉽게 사용할 수 있는 메인 함수들
def create_sensor_system(player_ref, llm_response_func):
    """센서 시스템 생성 (메인 진입점)"""
    return create_new_sensor_system(player_ref, llm_response_func)

def analyze_speeches(discussion_history, player_names, llm_response_func):
    """발언 분석 (간편 사용)"""
    analyzer = create_speech_pattern_analyzer(llm_response_func)
    return analyzer.analyze_speeches(discussion_history, player_names)

def track_relationships(my_name, all_players):
    """관계 추적 (간편 사용)"""
    return create_relationship_tracker(my_name, all_players)

def recommend_speech(sensor_data, alive_players, llm_response_func, current_discussion="", my_goal="survive"):
    """발언 추천 (간편 사용)"""
    engine = create_speech_recommendation_engine(llm_response_func)
    return engine.suggest_best_pattern_for_situation(sensor_data, alive_players, current_discussion, my_goal)

def generate_smart_speech(sensor_data, alive_players, current_situation, llm_response_func, **kwargs):
    """스마트 발언 생성 (간편 사용 - 추천부터 생성까지)"""
    smart_system = create_smart_speech_system(llm_response_func)
    return smart_system.recommend_and_generate_speech(sensor_data, alive_players, current_situation, **kwargs)

# 패키지 정보
__all__ = [
    # 핵심 클래스
    'NewSensorSystem',
    'SpeechPatternAnalyzer', 
    'RelationshipTracker',
    'SpeechPatterns',
    'SpeechContextStorage',
    
    # 새로운 발언 추천 시스템 클래스들
    'SpeechRecommendationEngine',
    'SpeechContextAnalyzer',
    'SpeechGenerator', 
    'SmartSpeechSystem',
    
    # 기존 팩토리 함수
    'create_new_sensor_system',
    'create_speech_pattern_analyzer', 
    'create_relationship_tracker',
    'create_speech_context_storage',
    
    # 새로운 팩토리 함수들
    'create_speech_recommendation_engine',
    'create_speech_context_analyzer',
    'create_speech_generator',
    'create_smart_speech_system',
    
    # 통합 팩토리 함수들
    'create_full_sensor_suite',
    'create_speech_only_suite',
    
    # 유틸리티
    'Role',
    'TestPlayer',
    'get_llm_response_with_fallback',
    
    # 테스트
    'run_comprehensive_test',
    'run_quick_test',
    'create_test_environment',
    
    # 편의 함수
    'create_sensor_system',
    'analyze_speeches',
    'track_relationships',
    'recommend_speech',
    'generate_smart_speech'
] 
# 정보 추적(직업 주장·조사 결과·모순 감지)은 src/sensors.py에 있음
try:
    from src.sensors import InformationTracker, create_information_tracker
except ImportError:
    pass
