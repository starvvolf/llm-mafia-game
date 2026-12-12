#!/usr/bin/env python3
"""
발언 추천 시스템 테스트
새로 클래스화된 발언 추천 및 생성 시스템을 테스트합니다.
"""

import sys
import os

# 경로 설정
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'src'))

# sensors 패키지에서 새로운 클래스들 import
from sensors import (
    create_smart_speech_system,
    create_speech_recommendation_engine,
    create_speech_generator,
    create_speech_context_storage,
    SmartSpeechSystem,
    SpeechRecommendationEngine
)

# LLM 응답 함수 (src/openai_client.py 사용)
from openai_client import get_llm_response

def test_speech_recommendation_system():
    """새로운 발언 추천 시스템 테스트"""
    
    print("🎯 발언 추천 시스템 테스트 시작")
    print("=" * 50)
    
    # 테스트용 센서 데이터 구성
    sensor_data = {
        'my_name': 'Alex',
        'am_i_under_strong_suspicion': True,  # 강한 의심 받는 상황
        'do_i_have_critical_unrevealed_info': False,
        'is_majority_vote_target_clear': False,
        'is_my_team_in_critical_danger': False,
        'am_i_isolated': False,
        'my_strongest_ally': 'Kelly',
        'my_biggest_enemy': 'Charlie',
        'my_avg_reputation': -0.8
    }
    
    alive_players = ['Alex', 'Kelly', 'Charlie', 'Dana', 'Eve']
    current_situation = "1일차 토론 단계에서 Alex가 여러 플레이어들로부터 의심을 받고 있는 상황"
    current_discussion = """
Charlie: Alex가 너무 조용하다. 뭔가 숨기는 것 같아.
Dana: 맞아, Alex의 행동이 수상해. 
Eve: Alex, 어떻게 생각해?
"""
    
    print(f"📊 테스트 상황:")
    print(f"  - 플레이어: {sensor_data['my_name']}")
    print(f"  - 생존자: {alive_players}")
    print(f"  - 상황: 강한 의심을 받는 중")
    print(f"  - 평균 평판: {sensor_data['my_avg_reputation']}")
    print(f"  - 가장 친한 사람: {sensor_data['my_strongest_ally']}")
    print(f"  - 가장 적대적인 사람: {sensor_data['my_biggest_enemy']}")
    print()
    
    # 1. 발언 추천 엔진 단독 테스트
    print("🔍 1. 발언 추천 엔진 테스트")
    print("-" * 30)
    
    try:
        recommendation_engine = create_speech_recommendation_engine(
            lambda prompt: get_llm_response(prompt, "openai/gpt-4o-mini")
        )
        
        pattern_selection = recommendation_engine.suggest_best_pattern_for_situation(
            sensor_data, alive_players, current_discussion, "survive"
        )
        
        print(f"✅ 추천된 패턴: {pattern_selection['selected_pattern']}")
        print(f"📝 매개변수: {pattern_selection['selected_parameter']}")
        print(f"💭 추천 이유: {pattern_selection['reasoning']}")
        print(f"🎯 신뢰도: {pattern_selection['confidence']:.2f}")
        print(f"📋 구조화된 출력: {pattern_selection['structured_output']}")
        print()
        
    except Exception as e:
        print(f"❌ 발언 추천 엔진 테스트 실패: {e}")
        print()
    
    # 2. 통합 발언 시스템 테스트
    print("🚀 2. 통합 발언 시스템 테스트")
    print("-" * 30)
    
    try:
        # 컨텍스트 저장소 포함한 스마트 시스템 생성
        context_storage = create_speech_context_storage()
        smart_system = create_smart_speech_system(
            lambda prompt: get_llm_response(prompt, "openai/gpt-4o-mini"),
            context_storage
        )
        
        # 발언 추천부터 생성까지 원스톱 처리
        result = smart_system.recommend_and_generate_speech(
            sensor_data=sensor_data,
            alive_players=alive_players,
            current_situation=current_situation,
            current_discussion=current_discussion,
            my_goal="survive",
            speech_style="defensive"
        )
        
        print(f"✅ 패턴 선택 결과:")
        pattern_info = result['pattern_selection']
        print(f"  📋 패턴: {pattern_info['selected_pattern']}({pattern_info['selected_parameter']})")
        print(f"  💭 이유: {pattern_info['reasoning']}")
        print(f"  🎯 신뢰도: {pattern_info['confidence']:.2f}")
        print()
        
        print(f"🗣️ 생성된 발언:")
        print(f'  "{result["generated_speech"]}"')
        print()
        
        print(f"⚙️ 시스템 정보:")
        for key, value in result['system_info'].items():
            print(f"  - {key}: {value}")
        print()
        
    except Exception as e:
        print(f"❌ 통합 발언 시스템 테스트 실패: {e}")
        print()
    
    # 3. 사용 가능한 패턴 조회 테스트
    print("📋 3. 사용 가능한 패턴 조회 테스트")
    print("-" * 30)
    
    try:
        if 'smart_system' in locals():
            available_patterns = smart_system.get_available_patterns(sensor_data, alive_players)
            
            print(f"✅ 현재 상황에서 사용 가능한 패턴: {len(available_patterns)}개")
            for i, pattern in enumerate(available_patterns, 1):
                priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(pattern['priority'], "⚪")
                print(f"  {i}. {priority_emoji} {pattern['pattern']} (우선순위: {pattern['priority']})")
                print(f"     💡 이유: {pattern['reason']}")
                print(f"     📝 매개변수: {pattern['suggested_params']}")
                print()
        
    except Exception as e:
        print(f"❌ 패턴 조회 테스트 실패: {e}")
    
    print("🎯 발언 추천 시스템 테스트 완료!")

if __name__ == "__main__":
    test_speech_recommendation_system() 