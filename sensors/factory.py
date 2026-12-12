"""
센서 시스템 팩토리 모듈
- 모든 센서 관련 클래스들의 생성 함수 제공
- 기존 코드 유지하면서 편리한 인터페이스 제공
"""

from typing import List, Optional
from .core import (
    NewSensorSystem, 
    SpeechPatternAnalyzer, 
    RelationshipTracker,
    SpeechContextStorage
)
from .speech_recommendation import (
    SpeechRecommendationEngine,
    SpeechContextAnalyzer, 
    SpeechGenerator,
    SmartSpeechSystem
)

# 기존 센서 시스템 팩토리 함수들
def create_new_sensor_system(player_ref, get_llm_response_func) -> NewSensorSystem:
    """새로운 센서 시스템 생성 함수"""
    return NewSensorSystem(player_ref, get_llm_response_func)

def create_speech_pattern_analyzer(get_llm_response_func) -> SpeechPatternAnalyzer:
    """발언 패턴 분석기 생성 함수"""
    return SpeechPatternAnalyzer(get_llm_response_func)

def create_relationship_tracker(my_name: str, all_players: List[str]) -> RelationshipTracker:
    """관계 추적기 생성 함수"""
    return RelationshipTracker(my_name, all_players)

def create_speech_context_storage() -> SpeechContextStorage:
    """발언 컨텍스트 저장소 생성 함수"""
    return SpeechContextStorage()

# 새로운 발언 추천 시스템 팩토리 함수들
def create_speech_recommendation_engine(get_llm_response_func) -> SpeechRecommendationEngine:
    """발언 추천 엔진 생성 함수"""
    return SpeechRecommendationEngine(get_llm_response_func)

def create_speech_context_analyzer(speech_context_storage: SpeechContextStorage) -> SpeechContextAnalyzer:
    """발언 컨텍스트 분석기 생성 함수"""
    return SpeechContextAnalyzer(speech_context_storage)

def create_speech_generator(get_llm_response_func, context_analyzer: Optional[SpeechContextAnalyzer] = None) -> SpeechGenerator:
    """발언 생성기 생성 함수"""
    return SpeechGenerator(get_llm_response_func, context_analyzer)

def create_smart_speech_system(get_llm_response_func, speech_context_storage: Optional[SpeechContextStorage] = None) -> SmartSpeechSystem:
    """통합 발언 시스템 생성 함수"""
    return SmartSpeechSystem(get_llm_response_func, speech_context_storage)

# 통합 생성 함수들
def create_full_sensor_suite(player_ref, get_llm_response_func, all_players: List[str]):
    """전체 센서 시스템 패키지 생성"""
    
    # 기본 센서 시스템
    sensor_system = create_new_sensor_system(player_ref, get_llm_response_func)
    
    # 발언 분석기
    speech_analyzer = create_speech_pattern_analyzer(get_llm_response_func)
    
    # 관계 추적기
    relationship_tracker = create_relationship_tracker(player_ref.player_name, all_players)
    
    # 발언 컨텍스트 저장소
    context_storage = create_speech_context_storage()
    
    # 통합 발언 시스템
    smart_speech_system = create_smart_speech_system(get_llm_response_func, context_storage)
    
    return {
        'sensor_system': sensor_system,
        'speech_analyzer': speech_analyzer, 
        'relationship_tracker': relationship_tracker,
        'context_storage': context_storage,
        'smart_speech_system': smart_speech_system
    }

def create_speech_only_suite(get_llm_response_func, with_context: bool = True):
    """발언 관련 시스템만 생성"""
    
    components = {
        'recommendation_engine': create_speech_recommendation_engine(get_llm_response_func),
        'speech_generator': create_speech_generator(get_llm_response_func)
    }
    
    if with_context:
        context_storage = create_speech_context_storage()
        context_analyzer = create_speech_context_analyzer(context_storage)
        smart_system = create_smart_speech_system(get_llm_response_func, context_storage)
        
        components.update({
            'context_storage': context_storage,
            'context_analyzer': context_analyzer,
            'smart_speech_system': smart_system
        })
    
    return components 