#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
모순 감지 + LLM 판단 시스템 테스트 스크립트
"""

import sys
import os

# src 폴더를 Python 경로에 추가
sys.path.append(os.path.join(os.path.dirname(__file__), 'src'))

from sensors import InformationTracker

class MockPlayer:
    """테스트용 가짜 플레이어"""
    def __init__(self, name):
        self.name = name

def mock_llm_response(prompt: str) -> str:
    """가짜 LLM 응답 함수"""
    print("🤖 LLM 호출됨!")
    print(f"📝 프롬프트 (처음 200자): {prompt[:200]}...")
    
    # 간단한 가짜 응답 반환
    return """CREDIBILITY_ANALYSIS:
Alex: 70 - 경찰 주장이 먼저였고 일관성 있음
Bob: 30 - 나중에 주장해서 의심스러움

CONTRADICTION_SEVERITY: HIGH

LIKELY_LIAR: Bob

RECOMMENDED_ACTION: ATTACK_Bob

CONFIDENCE: 80

EXPLANATION: Alex가 먼저 경찰이라고 주장했고, Bob은 나중에 같은 역할을 주장해서 의심스럽습니다. 역할 충돌 상황에서는 먼저 주장한 사람이 더 신뢰할 만합니다.
"""

def test_role_collision_detection():
    """A케이스: 역할 충돌 감지 테스트"""
    print("\n🔬 === A케이스 테스트: 역할 충돌 감지 ===")
    
    # 테스트 환경 설정
    players = ["Alice", "Bob", "Charlie", "Dave"]
    tracker = InformationTracker("Alice", players)
    tracker.get_llm_response_func = mock_llm_response
    
    # 테스트 발언들
    test_speeches = [
        "Bob: REVEAL(ROLE) 저는 경찰입니다",
        "Charlie: REVEAL(ROLE) 저도 경찰입니다"  # 충돌!
    ]
    
    print("📢 테스트 발언들:")
    for speech in test_speeches:
        print(f"  - {speech}")
    
    # 발언 처리
    for speech in test_speeches:
        result = tracker._process_reveal_speech(speech)
        print(f"✅ 처리 결과: {result}")
    
    # 결과 확인
    print(f"\n📊 감지된 모순 수: {len(tracker.contradictions)}")
    print(f"📊 LLM 판단 수: {len(tracker.contradiction_judgments)}")
    
    if tracker.contradictions:
        print("🚨 감지된 모순들:")
        for i, contradiction in enumerate(tracker.contradictions):
            print(f"  {i+1}. {contradiction}")
    
    if tracker.contradiction_judgments:
        print("🤖 LLM 판단 결과들:")
        for i, judgment in enumerate(tracker.contradiction_judgments):
            print(f"  {i+1}. {judgment['judgment']['summary']}")

def test_investigation_vs_claim():
    """B케이스: 조사 vs 주장 모순 테스트"""
    print("\n🔬 === B케이스 테스트: 조사 vs 주장 모순 ===")
    
    # 테스트 환경 설정
    players = ["Alice", "Bob", "Charlie", "Dave"]
    tracker = InformationTracker("Alice", players)
    tracker.get_llm_response_func = mock_llm_response
    
    # 테스트 발언들
    test_speeches = [
        "Bob: REVEAL(INFO) Charlie를 조사했는데 마피아였어요",
        "Charlie: REVEAL(ROLE) 저는 의사입니다"  # 모순!
    ]
    
    print("📢 테스트 발언들:")
    for speech in test_speeches:
        print(f"  - {speech}")
    
    # 발언 처리
    for speech in test_speeches:
        result = tracker._process_reveal_speech(speech)
        print(f"✅ 처리 결과: {result}")
    
    # 결과 확인
    print(f"\n📊 감지된 모순 수: {len(tracker.contradictions)}")
    print(f"📊 조사 결과 수: {len(tracker.investigation_results)}")
    print(f"📊 LLM 판단 수: {len(tracker.contradiction_judgments)}")

def test_normal_case():
    """정상 케이스: 모순 없는 경우"""
    print("\n🔬 === 정상 케이스 테스트: 모순 없음 ===")
    
    # 테스트 환경 설정
    players = ["Alice", "Bob", "Charlie", "Dave"]
    tracker = InformationTracker("Alice", players)
    tracker.get_llm_response_func = mock_llm_response
    
    # 테스트 발언들 (모순 없음)
    test_speeches = [
        "Bob: REVEAL(ROLE) 저는 경찰입니다",
        "Charlie: REVEAL(ROLE) 저는 의사입니다",
        "Dave: REVEAL(ROLE) 저는 시민입니다"
    ]
    
    print("📢 테스트 발언들:")
    for speech in test_speeches:
        print(f"  - {speech}")
    
    # 발언 처리
    for speech in test_speeches:
        result = tracker._process_reveal_speech(speech)
        print(f"✅ 처리 결과: {result}")
    
    # 결과 확인
    print(f"\n📊 감지된 모순 수: {len(tracker.contradictions)}")
    print(f"📊 LLM 판단 수: {len(tracker.contradiction_judgments)}")
    
    if len(tracker.contradictions) == 0:
        print("✅ 정상: 모순이 감지되지 않았습니다")
    else:
        print("❌ 오류: 모순이 없어야 하는데 감지되었습니다")

def test_complex_scenario():
    """복합 시나리오: 여러 모순이 연속으로 발생"""
    print("\n🔬 === 복합 시나리오 테스트 ===")
    
    # 테스트 환경 설정
    players = ["Alice", "Bob", "Charlie", "Dave", "Eve"]
    tracker = InformationTracker("Alice", players)
    tracker.get_llm_response_func = mock_llm_response
    
    # 복잡한 시나리오
    test_speeches = [
        "Bob: REVEAL(ROLE) 저는 경찰입니다",
        "Bob: REVEAL(INFO) Charlie를 조사했는데 마피아였어요",
        "Charlie: REVEAL(ROLE) 저는 의사입니다",  # B케이스 모순
        "Dave: REVEAL(ROLE) 저도 경찰입니다",     # A케이스 모순  
        "Eve: REVEAL(ROLE) 저는 시민입니다"
    ]
    
    print("📢 복합 테스트 발언들:")
    for i, speech in enumerate(test_speeches, 1):
        print(f"  {i}. {speech}")
    
    # 발언 처리
    for i, speech in enumerate(test_speeches, 1):
        print(f"\n--- 턴 {i} 처리 ---")
        result = tracker._process_reveal_speech(speech)
        print(f"✅ 처리 결과: {result}")
    
    # 최종 결과
    print(f"\n🎯 === 최종 결과 ===")
    print(f"📊 총 발언 수: {len(test_speeches)}")
    print(f"📊 감지된 모순 수: {len(tracker.contradictions)}")
    print(f"📊 조사 결과 수: {len(tracker.investigation_results)}")
    print(f"📊 LLM 판단 수: {len(tracker.contradiction_judgments)}")
    
    # 상세 결과
    if tracker.contradictions:
        print("\n🚨 모든 모순들:")
        for i, contradiction in enumerate(tracker.contradictions, 1):
            print(f"  {i}. 유형: {contradiction['type']}")
            if 'description' in contradiction:
                print(f"     설명: {contradiction['description']}")

def main():
    """메인 테스트 실행"""
    print("🧪 모순 감지 + LLM 판단 시스템 테스트 시작!")
    print("=" * 60)
    
    try:
        # 각 테스트 실행
        test_role_collision_detection()
        test_investigation_vs_claim() 
        test_normal_case()
        test_complex_scenario()
        
        print("\n" + "=" * 60)
        print("✅ 모든 테스트 완료!")
        
    except Exception as e:
        print(f"\n❌ 테스트 실행 중 오류 발생: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    main() 