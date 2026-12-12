"""
게임 결과 추적 및 통계 관리 시스템
"""

import json
import os
from datetime import datetime
from typing import Dict, List, Any
import config

class GameResultTracker:
    """게임 결과를 추적하고 통계를 제공하는 클래스"""
    
    def __init__(self, results_file="game_results.json"):
        """
        Args:
            results_file (str): 결과를 저장할 JSON 파일 경로
        """
        self.results_file = results_file
        self.results = self._load_results()
    
    def _load_results(self) -> List[Dict]:
        """저장된 게임 결과를 로드합니다."""
        if os.path.exists(self.results_file):
            try:
                with open(self.results_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except (json.JSONDecodeError, FileNotFoundError):
                print(f"⚠️ couldn't read the results file, starting a new one.")
                return []
        return []
    
    def _save_results(self):
        """결과를 파일에 저장합니다."""
        try:
            with open(self.results_file, 'w', encoding='utf-8') as f:
                json.dump(self.results, f, ensure_ascii=False, indent=2)
        except Exception as e:
            print(f"❌ failed to save results: {e}")
    
    def record_game_result(self, game_id: str, winner: str, players: List[Any], 
                          round_number: int, game_duration: float = None):
        """
        게임 결과를 기록합니다.
        
        Args:
            game_id (str): 게임 ID
            winner (str): 승자 ("Mafia" 또는 "Villagers")
            players (List): 플레이어 객체 리스트
            round_number (int): 총 라운드 수
            game_duration (float): 게임 시간 (초)
        """
        # 플레이어 정보 분석
        our_npc_players = []
        regular_players = []
        our_npc_roles = []
        regular_roles = []
        
        for player in players:
            player_info = {
                "name": player.player_name,
                "role": player.role.value,
                "alive": player.alive,
                "model": player.model_name
            }
            
            if player.our_npc:
                our_npc_players.append(player_info)
                our_npc_roles.append(player.role.value)
            else:
                regular_players.append(player_info)
                regular_roles.append(player.role.value)
        
        # OurLLMNPC 승리 여부 판단
        our_npc_won = self._determine_our_npc_victory(winner, our_npc_players)
        
        # 게임 결과 기록
        game_result = {
            "game_id": game_id,
            "timestamp": datetime.now().isoformat(),
            "winner": winner,
            "total_rounds": round_number,
            "game_duration": game_duration,
            "our_npc_won": our_npc_won,
            "our_npc_count": len(our_npc_players),
            "regular_count": len(regular_players),
            "our_npc_players": our_npc_players,
            "regular_players": regular_players,
            "our_npc_roles": our_npc_roles,
            "regular_roles": regular_roles,
            "settings": {
                "players_per_game": config.PLAYERS_PER_GAME,
                "mafia_count": config.MAFIA_COUNT,
                "doctor_count": config.DOCTOR_COUNT,
                "police_count": config.POLICE_COUNT,
                "discussion_rounds": config.DISCUSSION_ROUNDS,
                "language": config.LANGUAGE
            }
        }
        
        self.results.append(game_result)
        self._save_results()
        
        # 결과 출력
        self._print_game_result(game_result)
    
    def _determine_our_npc_victory(self, winner: str, our_npc_players: List[Dict]) -> bool:
        """
        OurLLMNPC가 승리했는지 판단합니다.
        
        Args:
            winner (str): 게임 승자
            our_npc_players (List[Dict]): OurLLMNPC 플레이어들
            
        Returns:
            bool: OurLLMNPC가 승리했으면 True
        """
        if not our_npc_players:
            return False
        
        # OurLLMNPC 플레이어의 역할 확인
        our_npc_roles = [p["role"] for p in our_npc_players]
        
        if winner == "Mafia":
            # 마피아가 이겼다면, OurLLMNPC 중에 마피아가 있는지 확인
            return "Mafia" in our_npc_roles
        elif winner == "Villagers":
            # 시민이 이겼다면, OurLLMNPC 중에 시민 역할이 있는지 확인
            citizen_roles = ["Villager", "Doctor", "Police"]
            return any(role in citizen_roles for role in our_npc_roles)
        
        return False
    
    def _print_game_result(self, result: Dict):
        """게임 결과를 출력합니다."""
        print("\n" + "="*60)
        print("🏆 Game result")
        print("="*60)
        print(f"🎮 Game ID: {result['game_id'][:8]}...")
        print(f"🏅 Winner: {result['winner']}")
        print(f"📊 Rounds: {result['total_rounds']}")
        
        if result['our_npc_won']:
            print(f"🤖 OurLLMNPC won ✅")
        else:
            print(f"🤖 OurLLMNPC lost ❌")
            
        print(f"🤖 OurLLMNPC players: {result['our_npc_count']}")
        for player in result['our_npc_players']:
            status = "💀" if not player['alive'] else "✅"
            print(f"   - {player['name']} ({player['role']}) {status}")
            
        print(f"👤 Other players: {result['regular_count']}")
        for player in result['regular_players']:
            status = "💀" if not player['alive'] else "✅"
            print(f"   - {player['name']} ({player['role']}) {status}")
        
        print("="*60)
    
    def get_statistics(self) -> Dict:
        """전체 통계를 반환합니다."""
        if not self.results:
            return {
                "total_games": 0,
                "our_npc_wins": 0,
                "our_npc_losses": 0,
                "our_npc_win_rate": 0.0
            }
        
        total_games = len(self.results)
        our_npc_wins = sum(1 for r in self.results if r.get('our_npc_won', False))
        our_npc_losses = total_games - our_npc_wins
        win_rate = (our_npc_wins / total_games * 100) if total_games > 0 else 0
        
        # 역할별 통계
        role_stats = {}
        winner_stats = {"Mafia": 0, "Villagers": 0}
        
        for result in self.results:
            # 승자 통계
            winner_stats[result['winner']] += 1
            
            # 역할별 승률 계산
            for player in result['our_npc_players']:
                role = player['role']
                if role not in role_stats:
                    role_stats[role] = {"games": 0, "wins": 0}
                role_stats[role]["games"] += 1
                if result['our_npc_won']:
                    role_stats[role]["wins"] += 1
        
        # 역할별 승률 계산
        for role in role_stats:
            games = role_stats[role]["games"]
            wins = role_stats[role]["wins"]
            role_stats[role]["win_rate"] = (wins / games * 100) if games > 0 else 0
        
        return {
            "total_games": total_games,
            "our_npc_wins": our_npc_wins,
            "our_npc_losses": our_npc_losses,
            "our_npc_win_rate": win_rate,
            "winner_stats": winner_stats,
            "role_stats": role_stats,
            "recent_games": self.results[-5:] if len(self.results) >= 5 else self.results
        }
    
    def print_statistics(self):
        """통계를 출력합니다."""
        stats = self.get_statistics()
        
        print("\n" + "="*70)
        print("📊 OurLLMNPC game stats")
        print("="*70)
        
        if stats["total_games"] == 0:
            print("No games recorded yet.")
            return
        
        print(f"🎮 Games: {stats['total_games']}")
        print(f"🤖 OurLLMNPC wins: {stats['our_npc_wins']}")
        print(f"❌ OurLLMNPC losses: {stats['our_npc_losses']}")
        print(f"📈 OurLLMNPC win rate: {stats['our_npc_win_rate']:.1f}%")
        
        print(f"\n🏅 Winners:")
        for winner, count in stats['winner_stats'].items():
            percentage = (count / stats['total_games'] * 100)
            print(f"   - {winner}: {count} ({percentage:.1f}%)")
        
        if stats['role_stats']:
            print(f"\n🎭 OurLLMNPC win rate by role:")
            for role, data in stats['role_stats'].items():
                print(f"   - {role}: {data['wins']}/{data['games']} ({data['win_rate']:.1f}%)")
        
        if stats['recent_games']:
            print(f"\n📋 Last {len(stats['recent_games'])} games:")
            for i, game in enumerate(reversed(stats['recent_games']), 1):
                result_icon = "🏆" if game.get('our_npc_won') else "💔"
                print(f"   {i}. {result_icon} {game['winner']} won (round {game['total_rounds']}) - {game['timestamp'][:16]}")
        
        print("="*70)
    
    def clear_results(self):
        """모든 결과를 삭제합니다."""
        self.results = []
        self._save_results()
        print("📊 All game results deleted.") 