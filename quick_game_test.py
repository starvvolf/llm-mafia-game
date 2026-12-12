#!/usr/bin/env python3
"""
Firebase 의존성 없이 OurLLMNPC와 기존 LLM의 차이를 확인할 수 있는 빠른 게임 테스트
"""

import sys
import os

# src 디렉토리를 sys.path에 추가
current_dir = os.path.dirname(os.path.abspath(__file__))
src_dir = os.path.join(current_dir, 'src')
if src_dir not in sys.path:
    sys.path.append(src_dir)

from game import MafiaGame
from logger import GameLogger
from token_tracker import TokenTracker

def quick_game_test():
    """빠른 게임 테스트 - 몇 라운드만 실행"""
    print("🚀 OurLLMNPC vs 기존LLM 빠른 게임 테스트 시작\n")
    
    try:
        # 게임 설정
        logger = GameLogger()
        token_tracker = TokenTracker()
        
        game = MafiaGame(language="Korean")
        game.logger = logger
        game.token_tracker = token_tracker
        
        # 게임 설정
        if not game.setup_game():
            print("❌ 게임 설정 실패")
            return False
        
        print("\n" + "="*80)
        print("🎮 게임 시작! 각 플레이어의 응답 방식을 확인해보세요")
        print("="*80)
        
        # 첫 번째 밤 페이즈 실행
        print("\n🌙 밤 페이즈 1 시작...")
        game.execute_night_phase()
        
        # 게임 종료 체크
        game_over, winner = game.check_game_over()
        if game_over:
            print(f"\n🏆 게임 종료! 승자: {winner}")
            print("\n📊 게임 결과가 자동으로 기록되었습니다!")
            print("   - 통계를 보려면: python show_statistics.py")
            return True
        
        # 첫 번째 낮 페이즈 실행 (토론 2라운드 + 투표)
        print("\n☀️ 낮 페이즈 1 시작...")
        print("📝 토론은 2라운드로 설정되어 있습니다.")
        
        game.execute_day_phase()
        
        # 게임 종료 체크
        game_over, winner = game.check_game_over()
        if game_over:
            print(f"\n🏆 게임 종료! 승자: {winner}")
            print("\n📊 게임 결과가 자동으로 기록되었습니다!")
            print("   - 통계를 보려면: python show_statistics.py")
            return True
        
        print("\n✅ 첫 번째 라운드 완료!")
        print("\n📊 각 플레이어가 어떤 방식으로 응답했는지 확인하세요:")
        print("   🤖 = OurLLMNPC (고급 전략 AI)")  
        print("   👤 = 기존 LLM (일반 프롬프트)")
        print("\n📈 게임 결과 추적:")
        print("   - 게임이 끝나면 자동으로 승패가 기록됩니다")
        print("   - 통계 조회: python show_statistics.py")
        print("   - 통계 삭제: python show_statistics.py --clear")
        
        return True
        
    except Exception as e:
        print(f"❌ 게임 테스트 오류: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = quick_game_test()
    if success:
        print("\n🎉 빠른 게임 테스트 완료!")
        print("\n📋 다음 명령어들을 사용해보세요:")
        print("   - 전체 게임 실행: python quick_game_test.py")
        print("   - 통계 조회: python show_statistics.py") 
        print("   - 통계 삭제: python show_statistics.py --clear")
    else:
        print("\n❌ 테스트 실패") 