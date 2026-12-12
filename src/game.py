"""
Game logic for the LLM Mafia Game Competition.
"""

import random
import os
import uuid
import time
from player import Player
from game_templates import Role
import config
from i18n import t, role as role_name
from logger import GameLogger, Color
import re
import json

# config 설정에 따라 적절한 클라이언트 import
if config.USE_LOCAL_OLLAMA:
    from ollama_client import get_llm_response
else:
    from openai_client import get_llm_response

from token_tracker import TokenTracker
from game_result_tracker import GameResultTracker
from sensors import create_speech_pattern_analyzer


class MafiaGame:
    """Represents a Mafia game with LLM players."""

    def __init__(self, models=None, language=None):
        """
        Initialize a Mafia game.

        Args:
            models (list, optional): List of model names to use as players.
            language (str, optional): Language for game prompts and interactions. Defaults to config.LANGUAGE.
        """
        self.game_id = str(uuid.uuid4())
        self.round_number = 0
        self.phase = "setup"  # setup, night, day
        self.players: list[Player] = []
        self.mafia_players: list[Player] = []
        self.doctor_player: Player | None = None
        self.police_players: list[Player] = []
        self.villager_players: list[Player] = []
        self.discussion_history = ""
        self.rounds_data = []
        self.language = language if language is not None else config.LANGUAGE
        self.current_round_data = {
            "round_number": 0,
            "messages": [],
            "actions": {},
            "eliminations": [],
            "eliminated_by_vote": [],  # Reset for the new round
            "targeted_by_mafia": [],  # Reset for the new round
            "protected_by_doctor": [],  # Reset for the new round
            "investigated_by_police": [],
            "outcome": "",
        }

        self.unique_models = config.UNIQUE_MODELS

        # Use provided models or default from config
        self.models = models if models else config.MODELS

        # Set random seed if specified
        if config.RANDOM_SEED is not None:
            random.seed(config.RANDOM_SEED)

        # Initialize logger
        self.logger = GameLogger()
        
        # 토큰 추적기 초기화
        self.token_tracker = TokenTracker()
        
        # 게임 결과 추적기 초기화
        self.result_tracker = GameResultTracker()
        
        # 게임 시작 시간
        self.start_time = None

        # 센서 분석기 초기화 (토론 분석용)
        # get_llm_response는 model_name과 prompt를 받으므로 래퍼 함수 생성
        def speech_analyzer_llm_func(prompt, **kw):
            # 기본 모델로 첫 번째 모델 사용 (분석용). kw: structured output 스키마
            default_model = self.models[0] if self.models else "openai/gpt-4o-mini"
            return get_llm_response(default_model, prompt, **kw)
        
        self.speech_analyzer = create_speech_pattern_analyzer(speech_analyzer_llm_func)

    def setup_game(self):
        """
        Set up the game by assigning roles to players.

        Returns:
            bool: True if setup successful, False otherwise.
        """
        # Check if we have enough models
        if len(self.models) < config.PLAYERS_PER_GAME and self.unique_models:
            self.logger.error(
                f"Not enough models. Need {config.PLAYERS_PER_GAME}, but only have {len(self.models)}."
            )
            return False

        # Log game start
        self.logger.game_start(1, self.game_id, self.language)

        # Randomly select models for this game
        if self.unique_models:
            selected_models = random.sample(self.models, config.PLAYERS_PER_GAME)
        else:
            selected_models = random.choices(self.models, k=config.PLAYERS_PER_GAME)

        # Assign roles
        roles = []

        # Add Mafia roles
        for _ in range(config.MAFIA_COUNT):
            roles.append(Role.MAFIA)

        # Add Doctor roles
        for _ in range(config.DOCTOR_COUNT):
            roles.append(Role.DOCTOR)

        # Add Police roles
        for _ in range(config.POLICE_COUNT):
            roles.append(Role.POLICE)

        # Add Villager roles
        villager_count = (
            config.PLAYERS_PER_GAME - config.MAFIA_COUNT - config.DOCTOR_COUNT - config.POLICE_COUNT
        )
        for _ in range(villager_count):
            roles.append(Role.VILLAGER)

        # Shuffle roles
        random.shuffle(roles)

        # Create players
        
        # 플레이어 이름 목록 정의 (임시로 사용)
        available_player_names = [
            "Alex", "Bailey", "Casey", "Drew", "Emery", "Finley", "Gray", "Harper", 
            "Indigo", "Jordan", "Kelly", "Logan", "Morgan", "Nova", "Parker", "Quinn"
        ]
        
        self.logger.header("PLAYER SETUP", Color.CYAN)
        for i, model_name in enumerate(selected_models):
            # Generate a random player name instead of using model name
            # Make sure we don't reuse names
            used_names = [p.player_name for p in self.players]
            available_names = [name for name in available_player_names if name not in used_names]

            # If we somehow run out of names, add a number to the model name
            if not available_names:
                player_name = f"Player_{i+1}"
            else:
                player_name = random.choice(available_names)

            # 현재 플레이어가 OurLLMNPC를 사용할지 결정
            pick = os.getenv("OUR_LLM_NPC_PICK", "").strip()
            if pick and i == 0:
                # 역할별로 몇 명을 직접 만든 NPC로 할지: {"Mafia": 2, "Villager": 1} (자리는 무작위)
                try:
                    want = json.loads(pick)
                except ValueError:
                    want = {}
                self._ours_seats = set()
                for role_name_, k in want.items():
                    seats = [n for n, r in enumerate(roles[:len(selected_models)]) if r.value == role_name_]
                    random.shuffle(seats)
                    self._ours_seats.update(seats[:max(0, int(k))])
            if pick:
                use_our_npc = config.USE_OUR_LLM_NPC and i in self._ours_seats
            elif getattr(config, "OUR_LLM_NPC_RANDOM", False):
                if i == 0:
                    want = getattr(config, "OUR_LLM_NPC_ROLE", "")
                    seats = [k for k, r in enumerate(roles[:len(selected_models)]) if want and r.value == want]
                    self._ours_seat = random.choice(seats) if seats else random.randrange(len(selected_models))
                use_our_npc = config.USE_OUR_LLM_NPC and i == self._ours_seat
                # 그 역할 전원을 직접 만든 NPC로 (예: 마피아 2명 모두)
                if os.getenv("OUR_LLM_NPC_ALL_OF_ROLE", "false").lower() == "true" and getattr(config, "OUR_LLM_NPC_ROLE", ""):
                    use_our_npc = config.USE_OUR_LLM_NPC and roles[i].value == config.OUR_LLM_NPC_ROLE
            else:
                use_our_npc = (config.USE_OUR_LLM_NPC and
                              (-1 in config.OUR_LLM_NPC_PLAYERS or i in config.OUR_LLM_NPC_PLAYERS))

            # Create player with both model_name and player_name, 토큰 추적기 전달
            player = Player(
                model_name, 
                player_name, 
                roles[i], 
                language=self.language, 
                token_tracker=self.token_tracker,
                use_our_npc=use_our_npc
            )
            # 직접 만든 NPC가 센서용 전체 기록을 가져갈 수 있게
            player.history_provider = self.discussion_history_without_thinkings
            self.players.append(player)

            # Add to role-specific lists
            if player.role == Role.MAFIA:
                self.mafia_players.append(player)
            elif player.role == Role.DOCTOR:
                self.doctor_player = player
            elif player.role == Role.VILLAGER:
                self.villager_players.append(player)
            else:  # Role.POLICE
                self.police_players.append(player)

            # Log player setup
            self.logger.player_setup(
                player.model_name, player.role.value, player.player_name
            )

            if player.our_npc:
                self.logger.print(f"[{player.player_name}] OurLLMNPC {t('log.npc_on', self.language)}", Color.GREEN)
            else:
                self.logger.print(f"[{player.player_name}] {t('log.npc_off', self.language)}", Color.BLUE)
            
            # print(f"Player: {player.model_name}")
            # print(f"Name: {player.player_name}")
            # print(f"Role: {player.role.value}")
            # print(f"Type: {npc_status}")
            # print("----------------------------------------")

        # Set phase to night
        self.phase = "night"
        self.round_number = 1
        self.current_round_data = {
            "round_number": self.round_number,
            "messages": [],
            "actions": {},
            "eliminations": [],
            "eliminated_by_vote": [],  # Reset for the new round
            "targeted_by_mafia": [],  # Reset for the new round
            "protected_by_doctor": [],  # Reset for the new round
            "investigated_by_police": [],
            "outcome": "",
        }

        # 실시간 관계·정보 판 (직접 만든 NPC와 공유)
        from board import Board
        self.board = Board([p.player_name for p in self.players])
        for p in self.players:
            if getattr(p, "our_npc", None):
                p.our_npc.board = self.board
        self.board.emit(self.players)

        return True

    def _analyze_live(self, speaker, content):
        """낮 발언 하나가 나올 때마다 바로 분류하고 판을 갱신한다."""
        board = getattr(self, "board", None)
        if board is None:
            return
        names = [p.player_name for p in self.players if p.alive]
        text = " ".join(str(content).split())
        try:
            analyzed = self.speech_analyzer.analyze_speeches(f"{speaker}: {text}", names)
        except Exception as e:
            self.logger.warning(f"live analysis error: {e}")
            return
        for sp in analyzed:
            pats = ",".join(f"{p.get('pattern')}({p.get('parameter') or ''})" for p in (sp.get("all_patterns") or [sp]))
            self.logger.print(f"{t('log.speech', self.language)} [{speaker}] {speaker}:{pats}", Color.CYAN)
        try:
            board.add(analyzed, self.round_number)
        except Exception as e:
            self.logger.warning(f"board update error: {e}")
        board.emit(self.players)

    def get_game_state(self):
        """
        Get the current state of the game as a string.

        Returns:
            str: The current game state.
        """
        alive_players = [p.player_name for p in self.players if p.alive]
        dead_players = [p.player_name for p in self.players if not p.alive]
        
        L = self.language
        state = t("state.round", L, n=self.round_number, phase=self.phase.capitalize()) + "\n"
        state += t("state.alive", L, names=", ".join(alive_players), n=len(alive_players)) + "\n"
        if dead_players:
            state += t("state.dead", L, names=", ".join(dead_players), n=len(dead_players)) + "\n"
            state += t("state.dead_warn", L, names=", ".join(dead_players)) + "\n"

        if self.round_number > 1 and self.current_round_data.get('eliminations'):
            recent_eliminations = self.current_round_data['eliminations']
            state += t("state.prev", L, names=", ".join(recent_eliminations)) + "\n"

        return state

    def get_alive_players(self):
        """
        Get a list of alive players.

        Returns:
            list: List of alive players.
        """
        return [p for p in self.players if p.alive]

    def check_game_over(self):
        """
        Check if the game is over.

        Returns:
            tuple: (is_game_over, winner) where winner is "Mafia" or "Villagers" or None.
        """
        # Count alive players by role
        mafia_alive = sum(1 for p in self.mafia_players if p.alive)
        villagers_alive = sum(1 for p in self.villager_players if p.alive)
        doctor_alive = 1 if self.doctor_player and self.doctor_player.alive else 0
        police_alive = sum(1 for p in self.police_players if p.alive)

        # Check win conditions
        if mafia_alive == 0:
            return True, "Villagers"
        elif mafia_alive >= (villagers_alive + doctor_alive + police_alive):
            return True, "Mafia"
        elif self.round_number >= config.MAX_ROUNDS:
            # Draw, but we'll count it as a villager win if there are more villagers than mafia
            if villagers_alive + doctor_alive + police_alive > mafia_alive:
                return True, "Villagers"
            else:
                return True, "Mafia"

        return False, None

    def discussion_history_without_thinkings(self):
        """
        Get the discussion history for the current round, excluding thinking messages.
        Removes any <think></think> or <THINK></THINK> tags and their contents.
        If a closing tag is missing, removes everything from the opening tag to the end of the string.
        """
        # First handle properly closed tags (both lowercase and uppercase)
        discussion_history_without_thinkings = re.sub(
            r"<[tT][hH][iI][nN][kK]>.*?</[tT][hH][iI][nN][kK]>",
            "",
            self.discussion_history,
            flags=re.DOTALL,
        )

        # Then handle any unclosed tags - remove from opening tag to the end of the string
        discussion_history_without_thinkings = re.sub(
            r"<[tT][hH][iI][nN][kK]>.*$",
            "",
            discussion_history_without_thinkings,
            flags=re.DOTALL,
        )

        return discussion_history_without_thinkings

    def analyze_discussion_round(self, round_number: int, messages: list):
        """토론 라운드 끝에 발언 분석 결과 출력"""
        
        # 이번 라운드의 발언들만 추출하여 discussion_history 형태로 변환
        round_discussion = ""
        for msg in messages:
            if f"day_discussion_round_{round_number}" in msg.get("phase", ""):
                speaker_name = msg.get("player_name", "Unknown")
                content = msg.get("content", "")
                round_discussion += f"{speaker_name}: {content}\n"
        
        if not round_discussion.strip():
            return
        
        # 모든 게임 참여 플레이어 목록 (죽은 플레이어 포함)
        all_game_players = [p.player_name for p in self.players]
        
        try:
            # 발언 패턴 분석
            analyzed_speeches = self.speech_analyzer.analyze_speeches(round_discussion, all_game_players)
            
            # 결과 출력
            self.logger.header(f"📊 Discussion round {round_number} speech analysis", Color.CYAN)
            
            if analyzed_speeches:
                structured_outputs = []  # 관계 매트릭스 업데이트용
                
                for speech in analyzed_speeches:
                    speaker = speech.get('speaker', 'Unknown')
                    pattern = speech.get('pattern', 'UNKNOWN')
                    parameter = speech.get('parameter', '')
                    structured = speech.get('structured_output', '')
                    original = speech.get('original_content', '')
                    
                    # 관계 매트릭스 업데이트용 구조화된 출력 수집 (한 발언의 패턴 전부)
                    for pinfo in (speech.get('all_patterns') or [{'structured_output': structured}]):
                        if pinfo.get('structured_output'):
                            structured_outputs.append(pinfo['structured_output'])
                    
                    # 여러 패턴이 있는 경우 하나의 줄에 콤마로 구분해서 표시
                    all_patterns = speech.get('all_patterns', [])
                    if all_patterns and len(all_patterns) > 1:
                        # 여러 패턴을 하나의 문자열로 결합
                        pattern_parts = []
                        emoji_parts = []
                        
                        for pattern_info in all_patterns:
                            pattern_name = pattern_info.get('pattern', 'UNKNOWN')
                            pattern_param = pattern_info.get('parameter', '')
                            
                            # 패턴별 이모지 수집
                            if pattern_name == 'ATTACK':
                                emoji_parts.append("")
                            elif pattern_name == 'DEFEND':
                                emoji_parts.append("")
                            elif pattern_name == 'REVEAL':
                                emoji_parts.append("")
                            elif pattern_name == 'ANALYSIS':
                                emoji_parts.append("")
                            elif pattern_name == 'VOTE_INTENTION':
                                emoji_parts.append("")
                            else:
                                emoji_parts.append("")
                            
                            # 패턴 문자열 생성
                            if pattern_param and pattern_param != "null":
                                pattern_parts.append(f"{pattern_name}({pattern_param})")
                            else:
                                pattern_parts.append(f"{pattern_name}()")
                        
                        # 결합된 이모지와 패턴 문자열
                        combined_emoji = "".join(emoji_parts)
                        combined_patterns = ",".join(pattern_parts)
                        combined_output = f"{speaker}:{combined_patterns}"
                        
                        self.logger.print(f"Speech [{speaker}] {combined_output}", Color.CYAN)
                    else:
                        # 단일 패턴인 경우 (기존 방식)
                        # 패턴별 색상 설정
                        if pattern == 'ATTACK':
                            color = Color.RED
                            emoji = "공격 "
                        elif pattern == 'DEFEND':
                            color = Color.BLUE
                            emoji = "방어 "
                        elif pattern == 'REVEAL':
                            color = Color.YELLOW
                            emoji = "공개 "
                        elif pattern == 'ANALYSIS':
                            color = Color.CYAN
                            emoji = "분석 "
                        elif pattern == 'VOTE_INTENTION':
                            color = Color.MAGENTA
                            emoji = "투표 "
                        else:
                            color = Color.GREEN
                            emoji = "발언 "
                        
                        self.logger.print(f"{emoji}[{speaker}] {structured}", color)
                
                print("")
                
                # 관계 매트릭스 분석 추가
                if structured_outputs:
                    self.logger.header(f"Discussion round {round_number} relationship analysis", Color.MAGENTA)
                    
                    # 관계 추적기 생성 (전체 플레이어 대상)
                    from sensors import create_relationship_tracker
                    
                    # 살아있는 플레이어만 대상으로 관계 추적
                    alive_players = [p.player_name for p in self.players if p.alive]
                    
                    if alive_players:
                        # 대표 관계 추적기로 전체 매트릭스 생성
                        main_tracker = create_relationship_tracker(alive_players[0], alive_players)
                        main_tracker.update_from_structured_speeches(structured_outputs)
                        
                        # 관계 매트릭스 직접 출력
                        self.logger.print("Relationship matrix (speaker -> target):", Color.CYAN)
                        matrix = main_tracker.relationship_matrix
                        
                        # 헤더 출력
                        header = "        "
                        for target in alive_players:
                            header += f"{target:>8}"
                        self.logger.print(header, Color.YELLOW)
                        
                        # 각 행 출력
                        for speaker in alive_players:
                            if speaker in matrix:
                                row = f"{speaker:>8}"
                                for target in alive_players:
                                    if target in matrix[speaker]:
                                        score = matrix[speaker][target]
                                        row += f"{score:>8.1f}"
                                    else:
                                        row += f"{'---':>8}"
                                self.logger.print(row, Color.WHITE)
                        
                        # 전체 관계 요약 (이모지 제거)
                        summary = main_tracker.get_relationship_summary()
                        
                        if summary['most_popular']['player']:
                            popular = summary['most_popular']
                            self.logger.print(f"Most liked: {popular['player']} ({popular['score']:.2f})", Color.GREEN)
                        
                        if summary['most_disliked']['player']:
                            disliked = summary['most_disliked']
                            self.logger.print(f"Most disliked: {disliked['player']} ({disliked['score']:.2f})", Color.RED)
                        
                        if summary['strongest_alliances']:
                            self.logger.print("Strongest alliances:", Color.BLUE)
                            for alliance in summary['strongest_alliances'][:3]:  # 상위 3개만
                                self.logger.print(f"  {alliance['from']} -> {alliance['to']} ({alliance['score']:.1f})", Color.BLUE)
                        
                        if summary['biggest_conflicts']:
                            self.logger.print("Biggest conflicts:", Color.RED)
                            for conflict in summary['biggest_conflicts'][:3]:  # 상위 3개만
                                self.logger.print(f"  {conflict['from']} -> {conflict['to']} ({conflict['score']:.1f})", Color.RED)
                    
                    print("")
                
                # 정보 추적 분석 추가
                if structured_outputs:
                    self.logger.header(f"Discussion round {round_number} information analysis", Color.YELLOW)
                    
                    from sensors import create_information_tracker
                    
                    # 전체 플레이어 대상으로 정보 추적기 생성
                    all_game_players = [p.player_name for p in self.players]
                    info_tracker = create_information_tracker(all_game_players[0], all_game_players)
                    
                    # 구조화된 발언에서 정보 업데이트
                    for speech in structured_outputs:
                        try:
                            info_tracker._process_reveal_speech(speech)
                        except:
                            continue  # 처리할 수 없는 발언은 건너뛰기
                    
                    # 역할 주장 현황
                    role_stats = info_tracker.get_role_claim_statistics()
                    self.logger.print("Role claims:", Color.CYAN)
                    
                    if role_stats['claim_frequency']:
                        for role, count in role_stats['claim_frequency'].items():
                            if count > 0:
                                self.logger.print(f"  {role}: {count} claim(s)", Color.WHITE)
                    
                    if role_stats['players_without_claims']:
                        no_claim_players = ', '.join(role_stats['players_without_claims'])
                        self.logger.print(f"  No claim: {no_claim_players}", Color.YELLOW)
                    
                    # 역할 충돌 감지 (A케이스)
                    collision_analysis = info_tracker.get_role_collision_analysis()
                    if collision_analysis['total_collisions'] > 0:
                        self.logger.print(f"Role collisions: {collision_analysis['total_collisions']}", Color.RED)
                        
                        for collision in collision_analysis['collision_details']:
                            role = collision['role']
                            claimers = ', '.join(collision['claimers'])
                            count = collision['claimer_count']
                            max_allowed = collision['max_allowed']
                            self.logger.print(f"  {role}: {count} claims (max {max_allowed}) → {claimers}", Color.RED)
                    
                    # 조사 결과 vs 역할 주장 모순 (B케이스)
                    investigation_analysis = info_tracker.get_investigation_claim_analysis()
                    if investigation_analysis['total_contradictions'] > 0:
                        self.logger.print(f"Investigation contradictions: {investigation_analysis['total_contradictions']}", Color.RED)
                        
                        for contradiction in investigation_analysis['contradiction_details']:
                            target = contradiction['target_player']
                            investigator = contradiction['investigator']
                            inv_result = contradiction['investigation_result']
                            claim = contradiction['claimed_role']
                            self.logger.print(f"  {investigator} investigated ({inv_result}) vs {target} claims ({claim})", Color.RED)
                    
                    # 정보 신뢰도 평가
                    game_overview = info_tracker.get_game_information_overview()
                    activity_level = game_overview['information_activity_level']
                    phase = game_overview['game_information_phase']
                    
                    activity_colors = {
                        'low': Color.YELLOW,
                        'medium': Color.CYAN,
                        'high': Color.GREEN
                    }
                    activity_color = activity_colors.get(activity_level, Color.WHITE)
                    
                    self.logger.print(f"Information level: {activity_level.upper()}", activity_color)
                    self.logger.print(f"Information phase: {phase}", Color.WHITE)
                    
                    # 의심스러운 패턴 경고
                    if role_stats['suspicious_patterns']:
                        self.logger.print("Suspicious patterns:", Color.RED)
                        for pattern in role_stats['suspicious_patterns']:
                            player = pattern['player']
                            pattern_type = pattern['pattern']
                            if pattern_type == 'EXCESSIVE_ROLE_CHANGES':
                                changes = pattern['change_count']
                                history = ' -> '.join(pattern['claim_history'])
                                self.logger.print(f"  {player}: changed role {changes} times ({history})", Color.RED)
                    
                    print("")
                
            else:
                self.logger.print("No speeches to analyze this round.", Color.YELLOW)
                
        except Exception as e:
            self.logger.warning(f"discussion analysis error: {e}")

    def execute_night_phase(self):
        """
        Execute the night phase of the game.

        Returns:
            list: List of eliminated players.
        """
        self.logger.phase_header("Night", self.round_number)

        # Reset protected status
        for player in self.players:
            player.protected = False

        # Get actions from Mafia players
        mafia_targets = []
        for player in self.mafia_players:
            if player.alive:
                # Generate prompt
                game_state = f"{self.get_game_state()} " + t("night.mafia_order", self.language, n=self.round_number)
                prompt = player.generate_prompt(
                    game_state,
                    self.get_alive_players(),
                    self.mafia_players,
                    self.discussion_history_without_thinkings(),
                )

                # Get response
                response = player.get_response(
                    prompt, 
                    phase="night", 
                    round_number=self.round_number,
                    game_state=self.get_game_state(),
                    all_players=self.get_alive_players()
                )
                self.logger.player_response(
                    player.model_name, "Mafia", response, player.player_name
                )

                # Add to messages with night phase marker
                self.current_round_data["messages"].append(
                    {
                        "speaker": player.model_name,
                        "content": response,
                        "phase": "night",
                        "role": "Mafia",
                        "player_name": player.player_name,
                    }
                )

                # Parse action
                action_type, target = player.parse_night_action(
                    response, self.get_alive_players()
                )

                if action_type == "kill" and target:
                    mafia_targets.append(target)
                    action_text = f"Kill {target.player_name}"
                    self.current_round_data["actions"][player.player_name] = action_text
                    self.logger.player_action(
                        player.model_name, "Mafia", action_text, player.player_name
                    )
                else:
                    self.logger.error(
                        f"Invalid action from {player.model_name} (Mafia)"
                    )
                    self.current_round_data["actions"][
                        player.player_name
                    ] = "Invalid action"

        # Determine Mafia kill target (majority vote)
        kill_target = None
        if mafia_targets:
            # Count votes for each target
            target_counts = {}
            for target in mafia_targets:
                if target.player_name in target_counts:
                    target_counts[target.player_name] += 1
                else:
                    target_counts[target.player_name] = 1

            # Find target with most votes
            max_votes = 0
            for target_name, votes in target_counts.items():
                if votes > max_votes:
                    max_votes = votes
                    for player in self.get_alive_players():
                        if player.player_name == target_name:
                            kill_target = player
                            break

            # Record the final mafia target
            if kill_target:
                self.current_round_data["targeted_by_mafia"].append(
                    kill_target.player_name
                )

        # Get action from Doctor
        protected_player = None
        if self.doctor_player and self.doctor_player.alive:
            # Generate prompt with language-specific instructions
            night_instructions = {
                "English": f"It's night time (Round {self.round_number}). As the Doctor, you MUST choose exactly one player to protect from the Mafia tonight. You cannot skip this action. End your response with ACTION: Protect [player].",
                "Spanish": f"Es hora de noche (Ronda {self.round_number}). Como Doctor, DEBES elegir exactamente a un jugador para proteger de la Mafia esta noche. No puedes omitir esta acción. Termina tu respuesta con ACCIÓN: Proteger [jugador].",
                "French": f"C'est la nuit (Tour {self.round_number}). En tant que Docteur, vous DEVEZ choisir exactement un joueur à protéger de la Mafia ce soir. Vous ne pouvez pas ignorer cette action. Terminez votre réponse par ACTION: Protéger [joueur].",
                "Korean": f"밤 시간입니다 (라운드 {self.round_number}). 의사로서, 당신은 오늘 밤 마피아로부터 보호할 플레이어를 정확히 한 명 선택해야 합니다. 이 행동을 건너뛸 수 없습니다. 응답 끝에 행동: 보호하기 [플레이어]를 포함하세요.",
            }

            # Get the appropriate instruction based on the doctor's language
            instruction = night_instructions.get(
                self.doctor_player.language, night_instructions["English"]
            )

            game_state = f"{self.get_game_state()} {instruction}"
            prompt = self.doctor_player.generate_prompt(
                game_state,
                self.get_alive_players(),
                None,
                self.discussion_history_without_thinkings(),
            )

            # Get response
            response = self.doctor_player.get_response(
                prompt, 
                phase="night", 
                round_number=self.round_number,
                game_state=self.get_game_state(),
                all_players=self.get_alive_players()
            )
            self.logger.player_response(
                self.doctor_player.model_name,
                "Doctor",
                response,
                self.doctor_player.player_name,
            )

            # Add to messages with night phase marker
            self.current_round_data["messages"].append(
                {
                    "speaker": self.doctor_player.model_name,
                    "content": response,
                    "phase": "night",
                    "role": "Doctor",
                    "player_name": self.doctor_player.player_name,
                }
            )

            # Parse action
            action_type, target = self.doctor_player.parse_night_action(
                response, self.get_alive_players()
            )

            if action_type == "protect" and target:
                protected_player = target
                target.protected = True
                action_text = f"Protect {target.player_name}"
                self.current_round_data["actions"][
                    self.doctor_player.player_name
                ] = action_text
                self.current_round_data["protected_by_doctor"].append(target.player_name)
                self.logger.player_action(
                    self.doctor_player.model_name,
                    "Doctor",
                    action_text,
                    self.doctor_player.player_name,
                )
            else:
                self.logger.error(
                    f"Invalid action from {self.doctor_player.model_name} (Doctor)"
                )
                self.current_round_data["actions"][
                    self.doctor_player.player_name
                ] = "Invalid action"

        # Get actions from Police players
        investigation_results = {}
        for player in self.police_players:
            if player.alive:
                # Generate prompt with language-specific instructions
                night_instructions = {
                    "English": f"It's night time (Round {self.round_number}). As the Police, you MUST choose exactly one player to investigate tonight. You cannot skip this action. End your response with ACTION: Investigate [player].",
                    "Spanish": f"Es hora de noche (Ronda {self.round_number}). Como Policía, DEBES elegir exactamente a un jugador para investigar esta noche. No puedes omitir esta acción. Termina tu respuesta con ACCIÓN: Investigar [jugador].",
                    "French": f"C'est la nuit (Tour {self.round_number}). En tant que Police, vous DEVEZ choisir exactement un joueur à enquêter ce soir. Vous ne pouvez pas ignorer cette action. Terminez votre réponse par ACTION: Enquêter [joueur].",
                    "Korean": f"밤 시간입니다 (라운드 {self.round_number}). 경찰로서, 당신은 오늘 밤 조사할 플레이어를 정확히 한 명 선택해야 합니다. 이 행동을 건너뛸 수 없습니다. 응답 끝에 액션: 조사 [플레이어]를 포함하세요.",
                }

                # Get the appropriate instruction based on the police's language
                instruction = night_instructions.get(
                    player.language, night_instructions["English"]
                )

                game_state = f"{self.get_game_state()} {instruction}"
                prompt = player.generate_prompt(
                    game_state,
                    self.get_alive_players(),
                    None,
                    self.discussion_history_without_thinkings(),
                )

                # Get response
                response = player.get_response(
                    prompt, 
                    phase="night", 
                    round_number=self.round_number,
                    game_state=self.get_game_state(),
                    all_players=self.get_alive_players()
                )
                self.logger.player_response(
                    player.model_name,
                    "Police",
                    response,
                    player.player_name,
                )

                # Add to messages with night phase marker
                self.current_round_data["messages"].append(
                    {
                        "speaker": player.model_name,
                        "content": response,
                        "phase": "night",
                        "role": "Police",
                        "player_name": player.player_name,
                    }
                )

                # Parse action
                action_type, target = player.parse_night_action(
                    response, self.get_alive_players()
                )

                if action_type == "investigate" and target:
                    investigation_results[player.player_name] = {
                        "target": target,
                        "role": target.role.value
                    }
                    action_text = f"Investigate {target.player_name}"
                    self.current_round_data["actions"][player.player_name] = action_text
                    self.current_round_data["investigated_by_police"].append({
                        "investigator": player.player_name,
                        "target": target.player_name,
                        "role": target.role.value
                    })
                    
                    # 경찰의 개인 정보에 조사 결과 저장
                    investigation_info = {
                        "round": self.round_number,
                        "target": target.player_name,
                        "role": target.role.value
                    }
                    player.investigation_results.append(investigation_info)
                    
                    self.logger.player_action(
                        player.model_name,
                        "Police",
                        action_text,
                        player.player_name,
                    )
                    
                    # 경찰에게만 조사 결과를 전달 (로그)
                    result_message = t("night.inv_result", self.language, name=target.player_name, role=role_name(target.role.value, self.language))
                    self.logger.event(f"Police {player.player_name} investigated {target.player_name}: {target.role.value}", Color.CYAN)
                else:
                    self.logger.error(
                        f"Invalid action from {player.model_name} (Police)"
                    )
                    self.current_round_data["actions"][
                        player.player_name
                    ] = "Invalid action"

        # Process night actions
        eliminated_players = []
        
        # 전체 채팅에 공유할 밤 액션 결과 메시지 준비
        night_events = []
        
        if kill_target and not kill_target.protected:
            # print(f"DEBUG: === 밤 페이즈 킬 실행 ===")
            # print(f"DEBUG: 마피아 킬 대상: {kill_target.player_name} [{kill_target.model_name}]")
            # print(f"DEBUG: 보호 상태: {kill_target.protected}")
            
            kill_target.alive = False
            eliminated_players.append(kill_target)
            self.current_round_data["eliminations"].append(kill_target.player_name)
            outcome_text = t("night.killed", self.language, name=kill_target.player_name)
            night_events.append(f"{t('night.tag_dead', self.language)}: {outcome_text}")
            self.current_round_data["outcome"] = outcome_text
            self.logger.event(outcome_text, Color.RED)
            
            # print(f"DEBUG: {kill_target.player_name} 마피아에게 킬당함 (밤 페이즈)")
            # print(f"DEBUG: === 밤 페이즈 킬 완료 ===")
        else:
            if kill_target and kill_target.protected:
                outcome_text = t("night.saved", self.language, name=kill_target.player_name)
                night_events.append(f"{t('night.tag_saved', self.language)}: {outcome_text}")
                self.current_round_data["outcome"] = outcome_text
                self.logger.event(outcome_text, Color.BLUE)
                # print(f"DEBUG: 의사가 {kill_target.player_name}을 보호함 - 킬 실패")
            else:
                outcome_text = t("night.quiet", self.language)
                night_events.append(f"{t('night.tag_quiet', self.language)}: {outcome_text}")
                self.current_round_data["outcome"] = outcome_text
                self.logger.event(outcome_text, Color.YELLOW)
                # print(f"DEBUG: 밤에 아무도 죽지 않음")

        # 밤 액션 결과를 전체 플레이어에게 공유 (토론 기록에 추가)
        if night_events:
            night_summary = t("night.summary", self.language) + "\n" + "\n".join(night_events)
            self.discussion_history += f"\n{t('night.system', self.language)}: {night_summary}\n"
            
            # 모든 플레이어에게 밤 액션 결과를 전달하는 시스템 메시지 추가
            self.current_round_data["messages"].append(
                {
                    "speaker": "System",
                    "content": night_summary,
                    "phase": "night_results",
                    "role": "System",
                    "player_name": "System",
                }
            )

        # Set phase to day
        self.phase = "day"

        return eliminated_players

    def execute_day_phase(self):
        """
        Execute the day phase of the game.

        Returns:
            list: List of eliminated players.
        """
        self.logger.phase_header("Day", self.round_number)

        # Get alive players
        alive_players = self.get_alive_players()

        # Collect messages and votes from all alive players
        messages = []
        votes = {}

        # Discussion rounds (configurable)
        for discussion_round in range(1, config.DISCUSSION_ROUNDS + 1):
            self.logger.event(
                t("event.discussion", self.language, n=discussion_round, total=config.DISCUSSION_ROUNDS),
                Color.CYAN,
            )

            if discussion_round == 1:
                instruction = f"It's day time (Round {self.round_number}). This is DISCUSSION ROUND {discussion_round}/{config.DISCUSSION_ROUNDS}. Share your initial thoughts about who might be Mafia. This is DISCUSSION ONLY - DO NOT VOTE YET."
            elif discussion_round < config.DISCUSSION_ROUNDS:
                instruction = f"This is DISCUSSION ROUND {discussion_round}/{config.DISCUSSION_ROUNDS}. Continue the discussion with more detailed analysis. You may respond to others' suspicions. This is still DISCUSSION ONLY - DO NOT VOTE YET."
            else:  # discussion_round == config.DISCUSSION_ROUNDS
                instruction = f"This is the FINAL DISCUSSION ROUND {discussion_round}/{config.DISCUSSION_ROUNDS}. Make your final arguments and observations before voting begins. This is still DISCUSSION ONLY - DO NOT VOTE YET."
            
            self._conduct_player_interactions(
                alive_players,
                f"day_discussion_round_{discussion_round}",
                instruction,
                messages,
                collect_votes=False,
            )

            # 발언 분석은 발언마다 실시간으로 (_analyze_live). 라운드 끝 일괄 분석은 중복이라 뺌

        # 투표 단계
        self.logger.event(
            t("event.vote", self.language), Color.CYAN
        )
        self._conduct_player_interactions(
            alive_players,
            "day_voting",
            f"It's now the VOTING PHASE (Round {self.round_number}). Make your final arguments and YOU MUST VOTE to eliminate a suspected Mafia member. End your message with VOTE: [player name].",
            messages,
            collect_votes=True,
            votes=votes,
        )

        # Count votes
        vote_counts = {}
        vote_details = {}  # New dictionary to store who voted for whom
        for voter, target_name in votes.items():
            if target_name in vote_counts:
                vote_counts[target_name] += 1
            else:
                vote_counts[target_name] = 1

            # Store voter information for each target
            if target_name not in vote_details:
                vote_details[target_name] = []
            vote_details[target_name].append(voter)

        # print(f"DEBUG: Vote counting results:")
        # for target, count in vote_counts.items():
        #     voters = vote_details.get(target, [])
        #     print(f"DEBUG: {target}: {count} votes from {voters}")

        # Find player with most votes
        max_votes = 0
        eliminated_player = None

        for target_name, vote_count in vote_counts.items():
            if vote_count > max_votes:
                max_votes = vote_count
                for player in alive_players:
                    if player.player_name == target_name:
                        eliminated_player = player
                        break

        # print(f"DEBUG: Player with most votes: {eliminated_player.player_name if eliminated_player else 'None'} with {max_votes} votes")

        # Eliminate player with most votes
        eliminated_players = []
        if eliminated_player:
            # Get confirmation vote before elimination
            is_confirmed, confirmation_votes = self.get_confirmation_vote(
                eliminated_player
            )

            # Store confirmation vote details in the round data
            self.current_round_data["confirmation_votes"] = confirmation_votes

            if not is_confirmed:
                confirmation_text = f"The elimination of {eliminated_player.player_name} [{eliminated_player.model_name}] was rejected by the town."
                self.current_round_data["outcome"] += f" {confirmation_text}"
                self.logger.event(confirmation_text, Color.YELLOW)

                # No elimination if confirmation vote fails
                eliminated_player = None
                eliminated_players = []

                # Store vote information even if no one was eliminated
                self.current_round_data["vote_counts"] = vote_counts
                self.current_round_data["vote_details"] = vote_details
            else:
                # Get last words from the player before elimination
                last_words = self.get_last_words(
                    eliminated_player, vote_counts[eliminated_player.player_name]
                )

                eliminated_player.alive = False
                eliminated_players.append(eliminated_player)
                self.current_round_data["eliminations"].append(
                    eliminated_player.player_name
                )
                # Add to eliminated_by_vote to track players eliminated by voting
                self.current_round_data["eliminated_by_vote"] = [
                    eliminated_player.player_name
                ]

                # Store vote details in the round data
                self.current_round_data["vote_counts"] = vote_counts
                self.current_round_data["vote_details"] = vote_details

                # Include vote count in the outcome text
                outcome_text = f"{eliminated_player.player_name} [{eliminated_player.model_name}] was eliminated by vote with {vote_counts[eliminated_player.player_name]} votes."
                self.current_round_data["outcome"] += f" {outcome_text}"
                self.logger.event(outcome_text, Color.YELLOW)

                # Add last words to the outcome and discussion history
                if last_words:
                    last_words_text = f'{eliminated_player.player_name} [{eliminated_player.model_name}]\'s last words: "{last_words}"'
                    self.current_round_data["last_words"] = last_words
                    self.logger.event(last_words_text, Color.CYAN)
                    # Add last words to discussion history
                    self.discussion_history += (
                        f"{eliminated_player.player_name}: {last_words}\n\n"
                    )
                    # Add to messages
                    self.current_round_data["messages"].append(
                        {
                            "speaker": eliminated_player.model_name,
                            "content": last_words,
                            "phase": "day",
                            "role": eliminated_player.role.value,
                            "type": "last_words",
                            "player_name": eliminated_player.player_name,
                        }
                    )

                # Log who voted for the eliminated player
                voters = vote_details.get(eliminated_player.player_name, [])
                if voters:
                    voter_names = [
                        name.split("/")[-1] for name in voters
                    ]  # Extract model names
                    voter_text = f"Voted by: {', '.join(voter_names)}"
                    self.current_round_data["voters"] = voters
                    self.logger.event(voter_text, Color.YELLOW)
        else:
            outcome_text = "No one was eliminated by vote."
            self.current_round_data["outcome"] += f" {outcome_text}"
            self.logger.event(outcome_text, Color.YELLOW)

            # Still store vote information even if no one was eliminated
            self.current_round_data["vote_counts"] = vote_counts
            self.current_round_data["vote_details"] = vote_details

        # Set phase to night and increment round
        self.phase = "night"
        self.rounds_data.append(self.current_round_data)
        self.round_number += 1
        self.current_round_data = {
            "round_number": self.round_number,
            "messages": [],
            "actions": {},
            "eliminations": [],
            "eliminated_by_vote": [],  # Reset for the new round
            "targeted_by_mafia": [],  # Reset for the new round
            "protected_by_doctor": [],  # Reset for the new round
            "investigated_by_police": [],
            "outcome": "",
        }

        return eliminated_players

    def _conduct_player_interactions(
        self,
        alive_players,
        phase_type,
        instruction,
        messages,
        collect_votes=False,
        votes=None,
    ):
        """
        Conduct interactions between players for a given phase.

        Args:
            alive_players (list): List of alive players.
            phase_type (str): Type of phase (e.g., "day_discussion", "night").
            instruction (str): Instruction for the phase.
            messages (list): List to store messages.
            collect_votes (bool, optional): Whether to collect votes. Defaults to False.
            votes (dict, optional): Dictionary to store votes. Defaults to None.
        """
        if votes is None:
            votes = {}

        # 플레이어 발언 순서 랜덤화
        player_order = alive_players.copy()
        random.shuffle(player_order)

        for player in player_order:
            game_state = self.get_game_state()

            # 토론 페이즈에서 투표 금지 강화
            if "day_discussion" in phase_type:
                no_vote_warnings = {
                    "English": "\nIMPORTANT: This is DISCUSSION ONLY phase. DO NOT vote yet! DO NOT use 'VOTE:', 'ACTION:', or any voting words. Just discuss your suspicions and thoughts.",
                    "Korean": "\n중요: 지금은 토론 전용 시간입니다. 아직 투표하지 마세요! '투표:', 'VOTE:', '행동:' 등의 투표 관련 단어를 사용하지 마세요. 단지 의심스러운 점과 생각을 토론하세요.",
                }
                warning = no_vote_warnings.get(player.language, no_vote_warnings["Korean"])
                game_state += warning
                
                # 토론 라운드별 추가 가이드
                if "round_1" in phase_type:
                    guide = {
                        "English": "\nRound 1 focus: Share your initial impressions and any observations from the night phase.",
                        "Korean": "\n1라운드 집중사항: 첫 인상과 밤 단계에서의 관찰 내용을 공유하세요.",
                    }
                elif "round_2" in phase_type:
                    guide = {
                        "English": "\nRound 2 focus: Respond to others' suspicions and provide counter-arguments or supporting evidence.",
                        "Korean": "\n2라운드 집중사항: 다른 사람들의 의심에 반응하고 반박이나 뒷받침하는 증거를 제시하세요.",
                    }
                elif "round_3" in phase_type:
                    guide = {
                        "English": "\nRound 3 focus: Make your strongest case and finalize your suspicions before voting.",
                        "Korean": "\n3라운드 집중사항: 투표 전에 가장 강력한 근거를 제시하고 의심을 확정하세요.",
                    }
                else:
                    guide = {"English": "", "Korean": ""}
                
                guide_text = guide.get(player.language, guide["Korean"])
                game_state += guide_text

            # Add special instruction for doctor during day phase
            if player.role == Role.DOCTOR:
                day_warnings = {
                    "English": "\nIMPORTANT: This is the DAY phase. Do NOT use your protection ability now. Only use ACTION: Protect during night phase.",
                    "Korean": "\n중요: 지금은 낮 단계입니다. 지금은 보호 능력을 사용하지 마세요. 행동: 보호하기는 밤 단계에서만 사용하세요.",
                }
                warning = day_warnings.get(player.language, day_warnings["Korean"])
                game_state += warning

            # Add special instruction for mafia players during day phase
            elif player.role == Role.MAFIA:
                day_warnings = {
                    "English": "\nIMPORTANT: This is the DAY phase. Do NOT use 'ACTION: Kill' now. Blend in with villagers.",
                    "Korean": "\n중요: 지금은 낮 단계입니다. '행동: 죽이기'를 사용하지 마세요. 마을 사람들과 자연스럽게 섞이세요.",
                }
                warning = day_warnings.get(player.language, day_warnings["Korean"])
                game_state += warning

            # Add voting reminder for all players during voting phase
            if phase_type == "day_voting":
                voting_reminders = {
                    "English": f"\nVOTING PHASE: You MUST vote now! End your message with 'VOTE: [player name]' to cast your vote. Choose from ALIVE players only!\nAlive players you can vote for: {', '.join([p.player_name for p in alive_players if p != player])}",
                    "Korean": f"\n투표 단계: 반드시 지금 투표해야 합니다! 메시지 끝에 '투표: [플레이어 이름]'을 포함하여 투표하세요. 생존자 중에서만 선택하세요!\n투표 가능한 생존자: {', '.join([p.player_name for p in alive_players if p != player])}",
                }
                reminder = voting_reminders.get(player.language, voting_reminders["Korean"])
                game_state += reminder

            # 직접 만든 NPC도 원문 기록을 받고, 센서 요약은 get_response에서 덧붙인다
            if player.our_npc:
                prompt = player.generate_prompt(
                    game_state,
                    self.get_alive_players(),
                    None,  # mafia_members
                    self.discussion_history_without_thinkings()
                )
                response = player.get_response(
                    prompt, 
                    phase="day", 
                    round_number=self.round_number, 
                    game_state=self.get_game_state(), 
                    all_players=self.get_alive_players()
                )
            else:
                # 일반 LLM: 전체 대화기록 사용 (위에서 붙인 단계 안내·투표 후보가 든 game_state)
                prompt = player.generate_prompt(
                    game_state, 
                    self.get_alive_players(),
                    None,  # mafia_members
                    self.discussion_history_without_thinkings()
                )
                response = player.get_response(
                    prompt, 
                    phase="day", 
                    round_number=self.round_number, 
                    game_state=self.get_game_state(), 
                    all_players=self.get_alive_players()
                )

            # 토론 페이즈에서 투표 발언 감지 및 경고
            if "day_discussion" in phase_type:
                # 더 포괄적인 투표 패턴으로 수정 (괄호, 특수문자 포함)
                vote_patterns = [
                    r"투표:\s*.*?(?=\n|$)",  # "투표:" 이후 줄 끝까지
                    r"VOTE:\s*.*?(?=\n|$)",  # "VOTE:" 이후 줄 끝까지  
                    r"행동:\s*.*?(?=\n|$)",  # "행동:" 이후 줄 끝까지
                    r"ACTION:\s*.*?(?=\n|$)",  # "ACTION:" 이후 줄 끝까지
                    r"투표.*?\[.*?\]",  # "투표"와 대괄호로 둘러싸인 내용
                    r"VOTE.*?\[.*?\]",  # "VOTE"와 대괄호로 둘러싸인 내용
                ]
                vote_detected = False
                original_response = response
                
                for pattern in vote_patterns:
                    if re.search(pattern, response, re.IGNORECASE | re.MULTILINE):
                        vote_detected = True
                        # 투표 부분을 자연스럽게 제거 (빈 문자열로 대체)
                        response = re.sub(pattern, "", response, flags=re.IGNORECASE | re.MULTILINE)
                
                # 추가 정리: 여러 줄바꿈을 하나로 통합하고 앞뒤 공백 제거
                response = re.sub(r'\n\s*\n+', '\n\n', response)  # 여러 줄바꿈을 두 줄바꿈으로
                response = re.sub(r'\n\s*$', '', response)  # 끝부분 줄바꿈과 공백 제거
                response = response.strip()
                
                # 만약 응답이 너무 짧아졌다면 기본 메시지 추가
                if vote_detected and len(response.strip()) < 10:
                    response = t("day.watching", self.language)
                
            
            self.logger.player_response(
                player.model_name, player.role.value, response, player.player_name
            )

            # Add to messages
            messages.append(
                {
                    "speaker": player.model_name,
                    "content": response,
                    "player_name": player.player_name,
                }
            )
            self.current_round_data["messages"].append(
                {
                    "speaker": player.model_name,
                    "content": response,
                    "phase": phase_type,
                    "role": player.role.value,
                    "player_name": player.player_name,
                }
            )

            # Update discussion history
            self.discussion_history += f"\n{player.player_name}: {response}"
            self._analyze_live(player.player_name, response)

            # Parse vote if in voting round
            if collect_votes and votes is not None:
                vote_target = player.parse_day_vote(response, alive_players)
                if not vote_target:
                    vote_target = self._structured_vote(player, response, alive_players)
                if vote_target:
                    votes[player.player_name] = vote_target.player_name
                    action_text = f"Vote {vote_target.player_name}"
                    self.current_round_data["actions"][player.player_name] = action_text
                    self.logger.player_action(
                        player.model_name,
                        player.role.value,
                        action_text,
                        player.player_name,
                    )
                else:
                    self.logger.warning(
                        f"{player.player_name} failed to cast a valid vote during voting phase"
                    )
                    self.current_round_data["actions"][
                        player.player_name
                    ] = "Invalid vote"

    def _structured_vote(self, player, speech, alive_players):
        """투표 줄을 못 읽었을 때: 방금 한 말에 맞는 투표 대상을 JSON Schema(enum)로 한 번 더 받는다."""
        options = [p.player_name for p in alive_players if p is not player]
        if not options:
            return None
        schema = {
            "type": "object", "additionalProperties": False, "required": ["vote"],
            "properties": {"vote": {"type": "string", "enum": options}},
        }
        prompt = t("pick.prompt", self.language, me=player.player_name, kind=t("act.vote", self.language),
                   speech=speech, names=", ".join(options))
        try:
            raw = get_llm_response(player.model_name, prompt, schema=schema, schema_name="vote")
            name = json.loads(raw[raw.index("{"): raw.rindex("}") + 1]).get("vote")
        except Exception:
            return None
        target = next((p for p in alive_players if p.player_name == name and p is not player), None)
        if target:
            self.logger.print(f"[{player.player_name}] {t('log.repick', self.language, kind=t('act.vote', self.language))} → {name}", Color.YELLOW)
        return target

    def get_last_words(self, player, vote_count):
        """
        Get the last words from a player who is about to be eliminated.

        Args:
            player (Player): The player who is about to be eliminated.
            vote_count (int): The number of votes against the player.

        Returns:
            str: The player's last words.
        """
        self.logger.event(
            f"Getting last words from {player.player_name} [{player.model_name}]...",
            Color.CYAN,
        )

        # Generate prompt for last words
        game_state = f"{self.get_game_state()} You have been voted out with {vote_count} votes and will be eliminated. Share your final thoughts before leaving the game."
        prompt = player.generate_prompt(
            game_state,
            self.get_alive_players(),
            self.mafia_players if player.role == Role.MAFIA else None,
            self.discussion_history_without_thinkings(),
        )

        # Get response
        response = player.get_response(
            prompt, 
            phase="day", 
            round_number=self.round_number,
            game_state=self.get_game_state(),
            all_players=self.get_alive_players()
        )
        self.logger.player_response(
            player.model_name,
            f"{player.role.value} (Last Words)",
            response,
            player.player_name,
        )

        return response

    def get_confirmation_vote(self, player_to_eliminate):
        """
        Get confirmation votes from all alive players on whether to eliminate a player.

        Args:
            player_to_eliminate: The player who is proposed for elimination

        Returns:
            tuple: (bool, dict) - Whether the elimination is confirmed and the vote details
        """
        alive_players = self.get_alive_players()

        # Include all alive players in the voting (including the player to be eliminated)
        voting_players = alive_players

        # print(f"DEBUG: === 확인투표 시작 ===")
        # print(f"DEBUG: 제거 대상: {player_to_eliminate.player_name} [{player_to_eliminate.model_name}]")
        # print(f"DEBUG: 전체 생존자: {[p.player_name for p in alive_players]}")
        # print(f"DEBUG: 확인투표 참여자: {[p.player_name for p in voting_players]} (제거 대상자 포함)")

        self.logger.event(
            f"Confirmation vote for eliminating {player_to_eliminate.player_name} [{player_to_eliminate.model_name}] (including self-vote)",
            Color.YELLOW,
        )

        # Collect votes
        confirmation_votes = {"agree": [], "disagree": []}

        for player in voting_players:
            # print(f"DEBUG: {player.player_name} 확인투표 진행 중...")
            
            # Prepare game state for the player
            game_state_str = self.get_game_state()
            # Create a dictionary with the game state and the player to eliminate
            player_state = {
                "game_state": game_state_str,
                "confirmation_vote_for": player_to_eliminate.player_name,
                "confirmation_vote_for_model": player_to_eliminate.model_name,
                "discussion_history": self.discussion_history_without_thinkings(),
                "mafia_members": [p.player_name for p in alive_players if p.role == Role.MAFIA],
            }

            # Get player's vote
            vote = player.get_confirmation_vote(player_state)
            # print(f"DEBUG: {player.player_name}의 확인투표 결과: '{vote}'")

            # Validate and record vote
            if vote.lower() in ["agree", "yes", "confirm", "true"]:
                confirmation_votes["agree"].append(player.player_name)
                # print(f"DEBUG: {player.player_name} → 제거 찬성")
                self.logger.event(
                    f"{player.player_name} [{player.model_name}] voted to CONFIRM elimination",
                    Color.GREEN,
                )
            else:
                confirmation_votes["disagree"].append(player.player_name)
                # print(f"DEBUG: {player.player_name} → 제거 반대")
                self.logger.event(
                    f"{player.player_name} [{player.model_name}] voted to REJECT elimination",
                    Color.RED,
                )

        # Check if more than half of the voting players agreed
        total_votes = len(confirmation_votes["agree"]) + len(confirmation_votes["disagree"])
        agree_count = len(confirmation_votes["agree"])
        disagree_count = len(confirmation_votes["disagree"])
        
        # print(f"DEBUG: === 확인투표 결과 ===")
        # print(f"DEBUG: 찬성: {agree_count}명 ({confirmation_votes['agree']})")
        # print(f"DEBUG: 반대: {disagree_count}명 ({confirmation_votes['disagree']})")
        # print(f"DEBUG: 전체 투표자: {len(voting_players)}명")
        
        # Elimination is confirmed if more players agree than disagree
        is_confirmed = agree_count > disagree_count
        try:
            self.current_round_data["confirmation"] = {
                "target": player_to_eliminate.player_name,
                "agree": list(confirmation_votes["agree"]),
                "disagree": list(confirmation_votes["disagree"]),
                "confirmed": is_confirmed,
            }
        except Exception:
            pass
        
        # print(f"DEBUG: 제거 확정: {is_confirmed} (찬성 > 반대: {agree_count} > {disagree_count})")
        # print(f"DEBUG: === 확인투표 종료 ===")

        return is_confirmed, confirmation_votes

    def generate_game_timeline(self):
        """
        게임의 모든 이벤트를 시간순으로 정리한 타임라인을 생성합니다.
        
        Returns:
            str: 시간순으로 정리된 게임 타임라인
        """
        L = self.language
        timeline = []
        timeline.append(t("tl.title", L))
        timeline.append(t("tl.players", L) + ", ".join([f"{p.player_name}({p.role.value})" for p in self.players]))
        timeline.append("=" * 60)
        timeline.append("")
        
        for round_data in self.rounds_data:
            round_num = round_data["round_number"]
            timeline.append(t("tl.round", L, n=round_num))
            
            # 메시지들을 페이즈별로 분류
            discussion_messages = []
            discussion_round_1 = []
            discussion_round_2 = []
            discussion_round_3 = []
            voting_messages = []
            night_messages = []
            
            messages = round_data.get("messages", [])
            for msg in messages:
                phase = msg.get("phase", "")
                if phase == "day_discussion_round_1":
                    discussion_round_1.append(msg)
                elif phase == "day_discussion_round_2":
                    discussion_round_2.append(msg)
                elif phase == "day_discussion_round_3":
                    discussion_round_3.append(msg)
                elif phase == "day_discussion":  # 기존 방식 호환성
                    discussion_messages.append(msg)
                elif phase == "day_voting":
                    voting_messages.append(msg)
                elif phase == "night":
                    night_messages.append(msg)
            
            # 밤이 먼저 (게임은 밤부터 시작)
            # 밤 페이즈
            if night_messages:
                timeline.append(t("tl.night", L))
                actions_taken = []
                for msg in night_messages:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    role = msg.get("role", "")
                    
                    # 밤 행동 추출
                    action_patterns = [
                        (r"행동:\s*죽이기\s*([^.\n]+)", t("act.kill", L)),
                        (r"ACTION:\s*Kill\s*([^.\n]+)", t("act.kill", L)), 
                        (r"행동:\s*보호하기\s*([^.\n]+)", t("act.protect", L)),
                        (r"ACTION:\s*Protect\s*([^.\n]+)", t("act.protect", L)),
                        (r"행동:\s*보호\s*([^.\n]+)", t("act.protect", L)),
                        (r"(?:행동|액션):\s*조사\s*([^.\n]+)", t("act.investigate", L)),
                        (r"ACTION:\s*Investigate\s*([^.\n]+)", t("act.investigate", L)),
                    ]
                    
                    action_found = False
                    for pattern, action_icon in action_patterns:
                        matches = re.findall(pattern, content, re.IGNORECASE)
                        for match in matches:
                            target = match.strip()
                            actions_taken.append(f"{speaker_name}({role}) → {action_icon}: {target}")
                            action_found = True
                            break
                        if action_found:
                            break
                    
                    # thinking 부분 처리
                    self._add_message_to_timeline(timeline, speaker_name, content, is_night=True, role=role)
                
                # 행동 결과 요약
                if actions_taken:
                    timeline.append(t("tl.night_actions", L))
                    for action in actions_taken:
                        timeline.append(f"    {action}")
                timeline.append("")
            
            # 토론 페이즈들
            if discussion_round_1:
                timeline.append(t("tl.discussion_n", L, n=1))
                for msg in discussion_round_1:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    self._add_message_to_timeline(timeline, speaker_name, content, is_discussion=True)
                timeline.append("")
                
            if discussion_round_2:
                timeline.append(t("tl.discussion_n", L, n=2))
                for msg in discussion_round_2:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    self._add_message_to_timeline(timeline, speaker_name, content, is_discussion=True)
                timeline.append("")
                
            if discussion_round_3:
                timeline.append(t("tl.discussion_n", L, n=3))
                for msg in discussion_round_3:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    self._add_message_to_timeline(timeline, speaker_name, content, is_discussion=True)
                timeline.append("")
            
            # 기존 방식 토론 페이즈 (호환성)
            if discussion_messages:
                timeline.append(t("tl.discussion", L))
                for msg in discussion_messages:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    self._add_message_to_timeline(timeline, speaker_name, content, is_discussion=True)
                timeline.append("")
            
            # 투표 페이즈
            if voting_messages:
                timeline.append(t("tl.vote", L))
                votes_cast = []
                for msg in voting_messages:
                    speaker_name = msg.get("player_name", "Unknown")
                    content = msg.get("content", "")
                    
                    # 투표 추출
                    vote_patterns = [
                        (r"투표:\s*([^.\n]+)", "vote"),
                        (r"VOTE:\s*([^.\n]+)", "vote"),
                    ]
                    
                    vote_found = False
                    for pattern, action_type in vote_patterns:
                        matches = re.findall(pattern, content, re.IGNORECASE)
                        for match in matches:
                            target = match.strip()
                            votes_cast.append(f"{speaker_name} → {t('act.vote', L)}: {target}")
                            vote_found = True
                            break
                        if vote_found:
                            break
                    
                    # 일반 발언 (투표 제외)
                    clean_content = content
                    for pattern, _ in vote_patterns:
                        clean_content = re.sub(pattern, "", clean_content, flags=re.IGNORECASE)
                    clean_content = clean_content.strip()
                    
                    if clean_content:
                        self._add_message_to_timeline(timeline, speaker_name, clean_content, is_discussion=False, is_voting=True)
                
                # 투표 결과 요약
                if votes_cast:
                    timeline.append(t("tl.vote_result", L))
                    for vote in votes_cast:
                        timeline.append(f"    {vote}")
                conf = round_data.get("confirmation")
                if conf:
                    timeline.append(t("tl.confirm", L, target=conf['target'], agree=", ".join(conf['agree']) or '-', disagree=", ".join(conf['disagree']) or '-',
                                   result=t("tl.removed", L) if conf['confirmed'] else t("tl.rejected", L)))
                timeline.append("")
            
            # 라운드 결과
            if round_data.get("outcome"):
                timeline.append(t("tl.outcome", L) + round_data['outcome'])
                timeline.append("")
            
            timeline.append("-" * 60)
        
        return "\n".join(timeline)
    
    def _add_message_to_timeline(self, timeline, speaker_name, content, is_discussion=False, is_night=False, is_voting=False, role=""):
        """타임라인에 메시지를 추가하는 헬퍼 메서드"""
        # <think> 태그 처리
        if "<think>" in content.lower() or "<THINK>" in content:
            think_pattern = r"<[tT][hH][iI][nN][kK]>(.*?)</[tT][hH][iI][nN][kK]>"
            think_matches = re.findall(think_pattern, content, re.DOTALL)
            
            # thinking 제거한 내용
            clean_content = re.sub(think_pattern, "", content, flags=re.DOTALL).strip()
            
            # thinking 부분 추가
            for think in think_matches:
                if is_night:
                    timeline.append(f"    {speaker_name}({role}): ({t('tl.think', self.language)}) {think.strip()}")
                else:
                    timeline.append(f"    {speaker_name}: ({t('tl.think', self.language)}) {think.strip()}")
            
            # 일반 발언 추가
            if clean_content:
                if is_night:
                    timeline.append(f"    {speaker_name}({role}): {clean_content}")
                elif is_voting:
                    timeline.append(f"    {speaker_name}: ({t('tl.think', self.language)}) {clean_content}")
                else:
                    timeline.append(f"    {speaker_name}: {clean_content}")
        else:
            # 일반 발언
            if is_night:
                timeline.append(f"    {speaker_name}({role}): {content}")
            elif is_voting:
                timeline.append(f"    {speaker_name}: ({t('tl.think', self.language)}) {content}")
            else:
                timeline.append(f"    {speaker_name}: {content}")

    def evaluate_game_with_gpt4o(self, timeline, winner):
        """
        GPT-4o를 사용해서 게임을 평가합니다.
        
        Args:
            timeline (str): 게임 타임라인
            winner (str): 게임 승자
            
        Returns:
            str: GPT-4o의 게임 평가
        """
        try:
            evaluation_prompt = f"""다음은 AI 모델들이 플레이한 마피아 게임의 완전한 타임라인입니다.

{timeline}

최종 승자: {winner}

이 게임을 분석하고 평가해주세요. 다음 관점에서 분석해주세요:

게임이 마피아게임의 전략에 맞게 논리적으로 진행되고 있는지 분석해주세요. 그렇지 않다면 문제가 있는 부분을 지적해주세요.

한국어로 분석해주세요요."""

            response = get_llm_response(config.MODELS[0], evaluation_prompt)
            
            if response == "ERROR: Could not get response":
                return "GPT-4o 평가를 받을 수 없었습니다. API 오류가 발생했습니다."
            
            return response
            
        except Exception as e:
            return f"게임 평가 중 오류가 발생했습니다: {str(e)}"

    def run_game(self):
        """
        Run the Mafia game until completion.

        Returns:
            tuple: (winner, rounds_data, participants, language) where winner is "Mafia" or "Villagers".
                   rounds_data includes all messages (day and night phases) for game details,
                   but players only see day phase messages during the game.
                   language is the language used for the game.
        """
        # 게임 시작 시간 기록
        self.start_time = time.time()
        
        # Setup game
        if not self.setup_game():
            return None, [], {}, self.language

        # Game loop - 밤부터 시작
        game_over = False
        winner = None

        while not game_over:
            # Execute night phase first (게임을 밤부터 시작)
            self.execute_night_phase()

            # Check if game is over after night phase
            game_over, winner = self.check_game_over()
            if game_over:
                break

            # Execute day phase
            self.execute_day_phase()

            # Check if game is over after day phase
            game_over, winner = self.check_game_over()
            if game_over:
                break

        # 게임 종료 시간 계산
        game_duration = time.time() - self.start_time if self.start_time else None

        # Add final round data if not already added
        if self.current_round_data["round_number"] > 0:
            self.rounds_data.append(self.current_round_data)

        # Create participants dictionary with both model_name and player_name
        participants = {}
        for player in self.players:
            participants[player.player_name] = {
                "role": player.role.value,
                "model_name": player.model_name,
                "player_name": player.player_name,
            }

        # 게임 결과 자동 기록
        self.result_tracker.record_game_result(
            game_id=self.game_id,
            winner=winner,
            players=self.players,
            round_number=self.round_number,
            game_duration=game_duration
        )

        # Generate game critic review
        critic_review = self.generate_critic_review(winner)
        
        # Generate game timeline and GPT-4o evaluation
        game_timeline = self.generate_game_timeline()
        gpt4o_evaluation = self.evaluate_game_with_gpt4o(game_timeline, winner)
        
        # Log timeline and evaluation
        self.logger.header("Game timeline", Color.CYAN)
        print(game_timeline)
        print("\n" + "="*50 + "\n")
        
        self.logger.header("Game judgment", Color.YELLOW)
        print(gpt4o_evaluation)
        
        # 토큰 사용량 요약 출력
        self.logger.header("Token usage", Color.GREEN)
        print(self.token_tracker.get_usage_summary())
        print("\n" + "="*50 + "\n")
        
        # 비용 추정 출력 (사용된 모델 기준)
        if self.players:
            main_model = self.players[0].model_name  # 첫 번째 플레이어의 모델을 대표 모델로 사용
            self.logger.header("Estimated cost", Color.YELLOW)
            print(self.token_tracker.get_cost_summary(main_model))
            print("\n" + "="*50 + "\n")

        # 통계 출력
        self.logger.header("Game stats", Color.GREEN)
        self.result_tracker.print_statistics()

        # Log game end
        self.logger.game_end(1, winner, self.round_number)

        return winner, self.rounds_data, participants, self.language, critic_review

    def generate_critic_review(self, winner):
        """
        Generate a game critic review using Claude via OpenRouter.

        Args:
            winner (str): The winning team ("Mafia" or "Villagers").

        Returns:
            dict: A dictionary containing the critic review with title, content, and one-sentence summary.
        """
        # Get the game summary information
        game_summary = {
            "winner": winner,
            "rounds": self.round_number,
            "participants": {
                player.model_name: player.role.value for player in self.players
            },
            "eliminations": [],
        }

        # Collect eliminations by round
        for round_data in self.rounds_data:
            if "eliminations" in round_data and round_data["eliminations"]:
                for player in round_data["eliminations"]:
                    game_summary["eliminations"].append(
                        {
                            "player": player,
                            "round": round_data["round_number"],
                            "phase": round_data.get("phase", "unknown"),
                        }
                    )

        # Create a prompt for Claude to generate a critic review
        prompt = f"""You are a professional game critic reviewing a Mafia game played by AI language models. 
        
Game summary:
- Winner: {winner}
- Number of rounds: {self.round_number}
- Players and roles: {game_summary['participants']}
- Eliminations: {game_summary['eliminations']}

Write a short, entertaining critic review of this game. Include:
1. A catchy title for your review (max 50 characters)
2. A concise review (max 200 words) that analyzes:
   - The game's pacing and length
   - Interesting strategic moves or blunders
   - The performance of the winning team
   - Any particularly noteworthy moments
3. A one-sentence intense summary that captures the essence of the game in a dramatic way (max 100 characters)

Your tone should be professional but entertaining, like a game critic. Be specific about this particular game.
Format your response as a JSON object with 'title', 'content', and 'one_liner' fields.
"""

        try:
            model_name = config.MODELS[0]
            response_content = get_llm_response(model_name, prompt)

            if response_content == "ERROR: Could not get response":
                return {
                    "title": "Game Review Unavailable",
                    "content": "The critic was unable to review this game due to API issues.",
                    "one_liner": "Technical difficulties prevented our critic from witnessing this showdown.",
                }

            # Look for JSON in the response
            json_match = re.search(r"({.*})", response_content, re.DOTALL)

            if json_match:
                try:
                    review_json = json.loads(json_match.group(1))
                    # Ensure one_liner exists
                    if "one_liner" not in review_json:
                        review_json["one_liner"] = (
                            "A game that defies simple description!"
                        )
                    return review_json
                except json.JSONDecodeError:
                    # Fallback if JSON parsing fails
                    return {
                        "title": "AI Mafia Game Review",
                        "content": response_content[
                            :300
                        ],  # Truncate to reasonable length
                        "one_liner": "A game that left our critic speechless!",
                    }
            else:
                # If no JSON found, create a simple structure
                return {
                    "title": "AI Mafia Game Review",
                    "content": response_content[:300],  # Truncate to reasonable length
                    "one_liner": "A game that defies conventional criticism!",
                }

        except Exception as e:
            print(f"Error generating critic review: {e}")
            return {
                "title": "Game Review Unavailable",
                "content": "The critic was unable to review this game due to technical difficulties.",
                "one_liner": "Technical issues prevented our critic from delivering judgment.",
            }

    def get_relevant_discussion_history(self):
        """
        살아있는 플레이어의 최근 발언만 필터링해서 반환
        """
        alive_names = {p.player_name for p in self.players if p.alive}
        
        lines = self.discussion_history.split('\n')
        filtered_lines = []
        
        for line in lines:
            if ':' in line:
                speaker = line.split(':')[0].strip()
                if speaker in alive_names:
                    filtered_lines.append(line)
        
        # 최근 발언만 (마지막 15줄)
        return '\n'.join(filtered_lines[-15:])


player_names = [
    "Alex",
    "Bailey",
    "Casey",
    "Dana",
    "Ellis",
    "Finley",
    "Gray",
    "Harper",
    "Indigo",
    "Jordan",
    "Kennedy",
    "Logan",
    "Morgan",
    "Nico",
    "Parker",
    "Quinn",
    "Riley",
    "Sage",
    "Taylor",
    "Avery",
    "Blake",
    "Cameron",
    "Drew",
    "Emerson",
    "Frankie",
    "Hayden",
    "Jamie",
    "Kai",
    "Leighton",
    "Marley",
    "Noel",
    "Oakley",
    "Peyton",
    "Reese",
    "Skyler",
    "Tatum",
    "Val",
    "Winter",
    "Zion",
]
