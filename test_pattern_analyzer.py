#!/usr/bin/env python3
"""
발언 패턴 분석기 테스트
"""

import sys
import os

# src 디렉토리를 경로에 추가
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(current_dir, 'src')
sys.path.append(current_dir)
sys.path.append(src_dir)

from sensors import create_speech_pattern_analyzer, SpeechPatterns, create_relationship_tracker, NewSensorSystem
from config import USE_LOCAL_OLLAMA

# 실제 게임에서 사용하는 LLM 함수 import
if USE_LOCAL_OLLAMA:
    from ollama_client import get_llm_response as _get_llm_response
else:
    from openai_client import get_llm_response as _get_llm_response

# sensors.py에서 사용할 수 있도록 래퍼 함수 생성
def get_llm_response_wrapper(prompt):
    """발언 패턴 분석용 LLM 응답 래퍼 함수"""
    model_name = "openai/gpt-4o-mini"  # 기본 모델 사용
    return _get_llm_response(model_name, prompt)

def test_relationship_tracker():
    """관계 추적기 테스트"""
    
    print("🤝 === 관계 추적기 테스트 ===")
    print()
    
    # 테스트 플레이어 설정
    all_players = ['Alex', 'Kelly', 'Drew', 'Indigo']
    my_name = 'Alex'
    
    # 관계 추적기 생성
    tracker = create_relationship_tracker(my_name, all_players)
    
    print(f"📊 관계 추적기 초기화 완료 (나: {my_name})")
    print(f"   전체 플레이어: {all_players}")
    print()
    
    # 테스트용 구조화된 발언들 (이전 패턴 분석 결과)
    structured_speeches = [
        "Alex:QUESTION(ALL)",           # Alex가 모두에게 질문
        "Kelly:QUESTION(Alex)",         # Kelly가 Alex에게 질문 (+0.2)
        "Drew:ANALYSIS(SITUATION)",     # Drew가 상황 분석 (중립)
        "Indigo:REVEAL(INFO)",          # Indigo가 정보 공개 (중립)
        "Alex:QUESTION(Indigo)",        # Alex가 Indigo에게 질문 (+0.2)
        "Kelly:VOTE_PROPOSE(Indigo)",   # Kelly가 Indigo 투표 제안 (-1.5)
        "Drew:ANALYSIS(SITUATION)"      # Drew가 상황 분석 (중립)
    ]
    
    print("🎯 테스트 발언들:")
    for i, speech in enumerate(structured_speeches, 1):
        print(f"   {i}. {speech}")
    print()
    
    # 관계 업데이트 실행
    print("🔄 관계 매트릭스 업데이트 중...")
    result = tracker.update_from_structured_speeches(structured_speeches)
    
    print(f"✅ 업데이트 완료! {len(result['updates_made'])}건의 관계 변화")
    print()
    
    # 업데이트 내역 출력
    print("📈 관계 변화 내역:")
    for update in result['updates_made']:
        print(f"   • {update['speech']} → {update['target']}에 대한 {update['speaker']}의 우호도: {update['old_score']} → {update['new_score']} ({update['weight']:+.1f})")
    print()
    
    # 나에 대한 관계 분석
    analysis = result['relationship_analysis']
    print("🎯 나(Alex)에 대한 관계 분석:")
    print(f"   평균 평판: {analysis['my_avg_reputation']:.2f}")
    print(f"   나를 좋아하는 사람: {analysis['who_likes_me']}")
    print(f"   나를 싫어하는 사람: {analysis['who_dislikes_me']}")
    print(f"   나에게 중립적인 사람: {analysis['who_neutral_to_me']}")
    print(f"   가장 강한 동맹: {analysis['strongest_ally']}")
    print(f"   가장 큰 적: {analysis['biggest_enemy']}")
    print(f"   고립 상태: {analysis['am_i_isolated']}")
    print()
    
    # 전체 관계 요약
    summary = result['current_matrix']
    print("🌐 전체 관계 네트워크 요약:")
    print(f"   가장 인기 있는 플레이어: {summary['most_popular']}")
    print(f"   가장 미움받는 플레이어: {summary['most_disliked']}")
    
    if summary['strongest_alliances']:
        print("   강한 우호 관계:")
        for alliance in summary['strongest_alliances']:
            print(f"     - {alliance['from']} → {alliance['to']}: {alliance['score']:.1f}")
    
    if summary['biggest_conflicts']:
        print("   강한 갈등 관계:")
        for conflict in summary['biggest_conflicts']:
            print(f"     - {conflict['from']} → {conflict['to']}: {conflict['score']:.1f}")
    print()
    
    # 센서 데이터 추출
    sensor_data = tracker.get_sensor_data_for_player()
    print("📡 센서 시스템용 데이터:")
    print(f"   am_i_isolated: {sensor_data['am_i_isolated']}")
    print(f"   my_avg_reputation: {sensor_data['my_avg_reputation']:.2f}")
    print(f"   allies_count: {sensor_data['allies_count']}")
    print(f"   enemies_count: {sensor_data['enemies_count']}")
    print(f"   strongest_ally: {sensor_data['strongest_ally']}")
    print(f"   biggest_enemy: {sensor_data['biggest_enemy']}")
    print()
    
    print("🎉 === 관계 추적기 테스트 완료 ===")
    print()

def test_npc_pattern_suggestions():
    """NPC 발언 패턴 추천 테스트"""
    
    print("🎯 === NPC 발언 패턴 추천 테스트 ===")
    print()
    
    # 다양한 센서 시나리오 테스트
    test_scenarios = [
        {
            'name': '강한 의심을 받는 상황',
            'sensor_data': {
                'my_name': 'Alex',
                'am_i_under_strong_suspicion': True,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': False
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo']
        },
        {
            'name': '중요 정보를 가진 상황',
            'sensor_data': {
                'my_name': 'Kelly',
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': True,
                'is_majority_vote_target_clear': True,
                'is_my_team_in_critical_danger': False
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo']
        },
        {
            'name': '평상시 상황',
            'sensor_data': {
                'my_name': 'Drew',
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': False
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo']
        }
    ]
    
    for scenario in test_scenarios:
        print(f"📋 시나리오: {scenario['name']}")
        print(f"   센서 상태: {scenario['sensor_data']}")
        print()
        
        suggestions = SpeechPatterns.suggest_patterns_for_npc(
            scenario['sensor_data'], 
            scenario['alive_players']
        )
        
        print("💡 추천 발언 패턴:")
        for i, suggestion in enumerate(suggestions, 1):
            priority_emoji = {"high": "🔴", "medium": "🟡", "low": "🟢"}.get(suggestion['priority'], "⚪")
            print(f"   {i}. {priority_emoji} {suggestion['pattern']}")
            print(f"      우선순위: {suggestion['priority']}")
            print(f"      추천 매개변수: {suggestion['suggested_params']}")
            print(f"      이유: {suggestion['reason']}")
            print()
        
        print("-" * 60)
        print()

def test_speech_pattern_analyzer():
    """발언 패턴 분석기 테스트 - 실제 LLM 사용"""
    
    print("🔍 === 발언 패턴 분석기 테스트 시작 (실제 LLM 사용) ===")
    print()
    
    # 패턴 분석기 생성 (실제 LLM 함수 사용)
    analyzer = create_speech_pattern_analyzer(get_llm_response_wrapper)
    
    # 패턴 함수 설명서 출력
    print("=" * 50)
    print("패턴 함수 설명서:")
    print("=" * 50)
    print(SpeechPatterns.get_documentation())
    
    # 테스트용 토론 기록
    sample_discussion = """Alex: 안녕하세요 모두들. 어제 밤에 Quinn이 죽었네요. 누군가 의심스러운 행동을 본 사람이 있나요?
Kelly: Alex, 당신이 너무 빨리 상황을 정리하려고 하는 것 같은데 혹시 뭔가 숨기는 게 있나요?
Drew: Kelly가 Alex를 의심하는 것도 이해되지만, 지금은 정보를 모으는 게 중요할 것 같아요.
Indigo: 나는 의사고 어제 밤에 Alex를 보호했어요. 다행히 공격받지 않았네요.
Alex: Indigo가 의사라니... 정말인가요? 증명할 수 있나요?
Kelly: Indigo 투표하는 게 어떨까요? 너무 갑작스럽게 역할을 공개했어요.
Drew: 잠깐, Kelly가 너무 공격적인 것 같은데. 시민끼리 싸우면 마피아만 좋잖아요."""
    
    alive_players = ["Alex", "Kelly", "Drew", "Indigo"]
    
    print("📝 테스트 토론 기록:")
    print("-" * 50)
    for line in sample_discussion.split('\n'):
        if line.strip():
            print(f"  {line}")
    print()
    
    # 패턴 분석 실행 (실제 LLM 사용)
    print("🔬 패턴 분석 실행 중... (LLM 호출)")
    try:
        analyzed_speeches = analyzer.analyze_speeches(sample_discussion, alive_players)
        
        print(f"✅ 분석 완료! {len(analyzed_speeches)}개 발언 분석됨")
        print()
        
        # 구조화된 출력만 표시
        print("🎯 구조화된 발언 패턴 분석 결과:")
        print("-" * 50)
        
        structured_outputs = analyzer.get_structured_outputs(analyzed_speeches)
        for i, output in enumerate(structured_outputs, 1):
            print(f"{i:2d}. {output}")
        
        print()
        print("🎉 === 발언 패턴 분석기 테스트 완료 ===")
        print()
        
        return structured_outputs  # 관계 추적기 테스트에서 사용할 수 있도록 반환
        
    except Exception as e:
        print(f"❌ LLM 분석 중 오류 발생: {e}")
        print("💡 LLM 서비스가 실행 중인지 확인해주세요.")
        print(f"🔧 현재 설정: USE_LOCAL_OLLAMA = {USE_LOCAL_OLLAMA}")
        return []

def test_integrated_sensor_system():
    """통합된 센서 시스템 테스트 - 관계 정보 포함"""
    
    print("🎛️ === 통합 센서 시스템 테스트 ===")
    print()
    
    # 가상의 플레이어 객체 생성
    class MockPlayer:
        def __init__(self, name, role_value):
            self.player_name = name
            from enum import Enum
            class Role(Enum):
                VILLAGER = "Villager"
                MAFIA = "Mafia" 
                POLICE = "Police"
                DOCTOR = "Doctor"
            self.role = Role.DOCTOR if role_value == "Doctor" else Role.VILLAGER
    
    # 테스트 플레이어들
    test_players = [
        MockPlayer("Alex", "Doctor"),
        MockPlayer("Kelly", "Villager"),
        MockPlayer("Drew", "Villager"),
        MockPlayer("Indigo", "Villager")
    ]
    
    # Alex 입장에서 센서 시스템 생성
    alex_player = test_players[0]
    sensor_system = NewSensorSystem(alex_player, get_llm_response_wrapper)
    
    print(f"🎯 {alex_player.player_name} ({alex_player.role.value}) 센서 시스템 생성")
    print()
    
    # 게임 상태 설정
    game_state = {
        'current_day': 2,
        'current_phase': '토론',
        'players': [p.player_name for p in test_players],
        'survivors': [p.player_name for p in test_players if p.player_name != 'Quinn'],
        'deceased': ['Quinn']
    }
    
    # 토론 기록 (이전 테스트와 동일)
    discussion_history = """Alex: 안녕하세요 모두들. 어제 밤에 Quinn이 죽었네요. 누군가 의심스러운 행동을 본 사람이 있나요?
Kelly: Alex, 당신이 너무 빨리 상황을 정리하려고 하는 것 같은데 혹시 뭔가 숨기는 게 있나요?
Drew: Kelly가 Alex를 의심하는 것도 이해되지만, 지금은 정보를 모으는 게 중요할 것 같아요.
Indigo: 나는 의사고 어제 밤에 Alex를 보호했어요. 다행히 공격받지 않았네요.
Alex: Indigo가 의사라니... 정말인가요? 증명할 수 있나요?
Kelly: Indigo 투표하는 게 어떨까요? 너무 갑작스럽게 역할을 공개했어요.
Drew: 잠깐, Kelly가 너무 공격적인 것 같은데. 시민끼리 싸우면 마피아만 좋잖아요."""
    
    print("📚 분석 대상 토론:")
    print("-" * 50)
    for line in discussion_history.split('\n'):
        if line.strip():
            print(f"  {line}")
    print()
    
    # 센서 분석 실행
    print("🔬 통합 센서 분석 실행 중...")
    print("   1️⃣ LLM 상황 분석")
    print("   2️⃣ 발언 패턴 분석")
    print("   3️⃣ 관계 매트릭스 업데이트")
    print("   4️⃣ 센서 상태 통합")
    print()
    
    try:
        # 가상의 all_players 객체 생성 (alive 속성 포함)
        class MockPlayerWithAlive:
            def __init__(self, name, alive=True):
                self.player_name = name
                self.alive = alive
        
        all_players_with_alive = [
            MockPlayerWithAlive("Alex", True),
            MockPlayerWithAlive("Kelly", True),
            MockPlayerWithAlive("Drew", True),
            MockPlayerWithAlive("Indigo", True),
            MockPlayerWithAlive("Quinn", False)  # 사망
        ]
        
        result = sensor_system.analyze_situation_change(
            game_state=game_state,
            all_players=all_players_with_alive,
            discussion_history=discussion_history,
            recent_events="Quinn이 마피아의 공격으로 사망"
        )
        
        print("✅ 센서 분석 완료!")
        print()
        
        # 현재 센서 상태 출력
        current_state = result['current_state']
        print("📊 현재 센서 상태:")
        print(f"   🚨 강한 의심을 받는 중: {current_state.get('am_i_under_strong_suspicion', False)}")
        print(f"   💡 중요 정보 보유: {current_state.get('do_i_have_critical_unrevealed_info', False)}")
        print(f"   🎯 투표 대상 명확: {current_state.get('is_majority_vote_target_clear', False)}")
        print(f"   ⚠️ 팀 위기 상황: {current_state.get('is_my_team_in_critical_danger', False)}")
        print()
        
        # 관계 정보 출력
        print("🤝 관계 센서 상태:")
        print(f"   👥 가장 친한 사람: {current_state.get('my_strongest_ally', 'None')}")
        print(f"   🔥 가장 적대적인 사람: {current_state.get('my_biggest_enemy', 'None')}")
        print(f"   📈 평균 평판: {current_state.get('my_avg_reputation', 0.0):.2f}")
        print(f"   🏝️ 고립 상태: {current_state.get('am_i_isolated', False)}")
        print(f"   🤝 동맹 수: {current_state.get('allies_count', 0)}명")
        print(f"   💀 적 수: {current_state.get('enemies_count', 0)}명")
        print()
        
        # 변화 감지 결과
        if result.get('changes_detected'):
            print("🔄 감지된 상황 변화:")
            for change in result['changes_detected']:
                print(f"   • {change}")
            print()
        
        # 관계 변화 결과
        if result.get('relationship_changes'):
            print("💫 관계 변화:")
            for change in result['relationship_changes']:
                print(f"   • {change['speech']} → {change['target']}에 대한 {change['speaker']}의 우호도: {change['old_score']:.1f} → {change['new_score']:.1f}")
            print()
        
        # 상황 요약
        print(f"📝 상황 요약: {result.get('analysis_summary', 'N/A')}")
        print()
        
        # 우선순위 알림
        alerts = sensor_system.get_priority_alerts()
        if alerts:
            print("🚨 우선순위 알림:")
            for alert in alerts:
                print(f"   • {alert}")
            print()
        
        # 관계 요약
        relationship_summary = sensor_system.get_relationship_summary()
        print("📋 관계 요약:")
        for key, value in relationship_summary.items():
            print(f"   {key}: {value}")
        print()
        
        print("🎉 === 통합 센서 시스템 테스트 완료 ===")
        print()
        
    except Exception as e:
        print(f"❌ 통합 센서 분석 중 오류: {e}")
        import traceback
        traceback.print_exc()
        print()

def test_llm_pattern_selection():
    """LLM 패턴 선택 및 발언 생성 테스트"""
    
    print("🤖 === LLM 패턴 선택 & 발언 생성 테스트 ===")
    print()
    
    # 패턴 분석기 생성
    analyzer = create_speech_pattern_analyzer(get_llm_response_wrapper)
    
    # 먼저 기존 토론을 분석하여 컨텍스트 구축
    previous_discussion = """Alex: 안녕하세요 모두들. 어제 밤에 Quinn이 죽었네요. 누군가 의심스러운 행동을 본 사람이 있나요?
Kelly: Alex, 당신이 너무 빨리 상황을 정리하려고 하는 것 같은데 혹시 뭔가 숨기는 게 있나요?
Drew: Kelly가 Alex를 의심하는 것도 이해되지만, 지금은 정보를 모으는 게 중요할 것 같아요.
Indigo: 나는 의사고 어제 밤에 Alex를 보호했어요. 다행히 공격받지 않았네요.
Alex: Indigo가 의사라니... 정말인가요? 증명할 수 있나요?
Kelly: Indigo 투표하는 게 어떨까요? 너무 갑작스럽게 역할을 공개했어요.
Drew: 잠깐, Kelly가 너무 공격적인 것 같은데. 시민끼리 싸우면 마피아만 좋잖아요.
Kelly: Alex가 너무 의심스럽다. 어제부터 계속 이상한 발언만 하고 있어.
Indigo: 나도 Alex가 좀 수상하긴 해."""
    
    # 컨텍스트 구축을 위해 기존 토론 분석
    print("📚 컨텍스트 구축을 위한 기존 토론 분석 중...")
    alive_players = ['Alex', 'Kelly', 'Drew', 'Indigo']
    analyzer.analyze_speeches(previous_discussion, alive_players)
    print("✅ 컨텍스트 구축 완료!")
    print()
    
    # Alex에 대한 공격 컨텍스트 확인
    alex_attacks = analyzer.get_attack_context_for_player('Alex')
    print("🎯 Alex에 대한 공격 컨텍스트:")
    print(f"   공격 횟수: {alex_attacks['attack_count']}")
    print(f"   주요 공격자: {alex_attacks['main_accusers']}")
    for attack in alex_attacks['attacks']:
        print(f"   - {attack['speaker']}: \"{attack['original_content']}\"")
    print()
    
    # 다양한 시나리오 테스트
    test_scenarios = [
        {
            'name': '🚨 위기 상황: 강한 의심을 받는 중 (컨텍스트 포함)',
            'sensor_data': {
                'my_name': 'Alex',
                'am_i_under_strong_suspicion': True,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': True,
                'is_my_team_in_critical_danger': False,
                'my_strongest_ally': 'Drew',
                'my_biggest_enemy': 'Kelly',
                'my_avg_reputation': -0.3,
                'am_i_isolated': False,
                'allies_count': 1,
                'enemies_count': 1
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo'],
            'current_discussion': "Kelly: Alex가 너무 의심스럽다. 어제부터 계속 이상한 발언만 하고 있어.\nIndigo: 나도 Alex가 좀 수상하긴 해.\nDrew: 그래도 확실한 증거가 있어야 하지 않을까?",
            'goal': 'survive',
            'use_contextual': True
        },
        {
            'name': '💡 정보 공개 상황: 중요한 정보 보유',
            'sensor_data': {
                'my_name': 'Kelly',
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': True,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': True,
                'my_strongest_ally': 'Indigo',
                'my_biggest_enemy': None,
                'my_avg_reputation': 0.5,
                'am_i_isolated': False,
                'allies_count': 2,
                'enemies_count': 0
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo'],
            'current_discussion': "Alex: 이제 투표를 해야 할 시간인 것 같은데.\nDrew: 누구를 의심해야 할지 모르겠어.\nIndigo: 정보가 부족해.",
            'goal': 'win_game',
            'use_contextual': False
        },
        {
            'name': '🏝️ 고립 상황: 관계상 외톨이',
            'sensor_data': {
                'my_name': 'Drew',
                'am_i_under_strong_suspicion': False,
                'do_i_have_critical_unrevealed_info': False,
                'is_majority_vote_target_clear': False,
                'is_my_team_in_critical_danger': False,
                'my_strongest_ally': None,
                'my_biggest_enemy': None,
                'my_avg_reputation': -0.6,
                'am_i_isolated': True,
                'allies_count': 0,
                'enemies_count': 2
            },
            'alive_players': ['Alex', 'Kelly', 'Drew', 'Indigo'],
            'current_discussion': "Alex: Drew는 지금까지 별로 기여한 게 없는 것 같은데.\nKelly: 맞아, 너무 조용해.\nIndigo: 의심스럽긴 해.",
            'goal': 'survive',
            'use_contextual': False
        }
    ]
    
    for i, scenario in enumerate(test_scenarios, 1):
        print(f"📋 시나리오 {i}: {scenario['name']}")
        print("-" * 60)
        
        print("🎯 센서 상태:")
        sensor_data = scenario['sensor_data']
        print(f"   이름: {sensor_data['my_name']}")
        print(f"   강한 의심: {sensor_data.get('am_i_under_strong_suspicion', False)}")
        print(f"   중요 정보: {sensor_data.get('do_i_have_critical_unrevealed_info', False)}")
        print(f"   팀 위기: {sensor_data.get('is_my_team_in_critical_danger', False)}")
        print(f"   고립 상태: {sensor_data.get('am_i_isolated', False)}")
        print(f"   가장 친한 사람: {sensor_data.get('my_strongest_ally', 'None')}")
        print(f"   가장 적대적인 사람: {sensor_data.get('my_biggest_enemy', 'None')}")
        print(f"   평균 평판: {sensor_data.get('my_avg_reputation', 0.0):.2f}")
        print()
        
        print("💬 현재 토론 상황:")
        for line in scenario['current_discussion'].split('\n'):
            print(f"   {line}")
        print()
        
        # LLM 패턴 선택 실행
        print("🤖 LLM 패턴 선택 중...")
        try:
            selection_result = analyzer.suggest_best_pattern_for_situation(
                sensor_data=sensor_data,
                alive_players=scenario['alive_players'],
                current_discussion=scenario['current_discussion'],
                my_goal=scenario['goal']
            )
            
            print("✅ 패턴 선택 완료!")
            print()
            
            print("🎯 LLM 선택 결과:")
            print(f"   선택된 패턴: {selection_result['selected_pattern']}({selection_result['selected_parameter']})")
            print(f"   선택 이유: {selection_result['reasoning']}")
            print(f"   신뢰도: {selection_result['confidence']:.2f}")
            print(f"   구조화된 출력: {selection_result['structured_output']}")
            print()
            
            # 실제 발언 생성 - 컨텍스트 고려 여부에 따라 다른 메서드 사용
            print("💬 실제 발언 생성 중...")
            if scenario.get('use_contextual', False):
                print("   🔍 컨텍스트 기반 발언 생성 사용")
                generated_speech = analyzer.generate_contextual_speech_from_pattern(
                    pattern_selection=selection_result,
                    current_situation=scenario['current_discussion'],
                    my_name=sensor_data['my_name'],
                    speech_style="strategic"
                )
            else:
                print("   📝 기본 발언 생성 사용")
                generated_speech = analyzer.generate_speech_from_pattern(
                    pattern_selection=selection_result,
                    current_situation=scenario['current_discussion'],
                    speech_style="strategic"
                )
            
            print("✅ 발언 생성 완료!")
            print()
            print(f"🗣️ 생성된 발언:")
            print(f'   {sensor_data["my_name"]}: "{generated_speech}"')
            print()
            
            print("=" * 60)
            print()
            
        except Exception as e:
            print(f"❌ 테스트 중 오류: {e}")
            import traceback
            traceback.print_exc()
            print()
    
    print("🎉 === LLM 패턴 선택 & 발언 생성 테스트 완료 ===")
    print()

if __name__ == "__main__":
    # 0. 통합 센서 시스템 테스트 (먼저 실행)
    from sensors import NewSensorSystem
    test_integrated_sensor_system()
    
    # 0.5. LLM 패턴 선택 테스트 (새로 추가)
    test_llm_pattern_selection()
    
    # 1. NPC 패턴 추천 테스트
    test_npc_pattern_suggestions()
    
    # 2. 발언 패턴 분석 테스트
    structured_outputs = test_speech_pattern_analyzer()
    
    # 3. 관계 추적기 테스트 (분석 결과 활용)
    test_relationship_tracker() 