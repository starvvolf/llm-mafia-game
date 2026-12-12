"""
Player class for the LLM Mafia Game Competition.
"""

import re
import os
import json
import config
from i18n import t, prompt_path, role as role_name

# config 설정에 따라 적절한 클라이언트 import
if config.USE_LOCAL_OLLAMA:
    from ollama_client import get_llm_response
else:
    from openai_client import get_llm_response

from game_templates import (
    Role,
    GAME_RULES,
    CONFIRMATION_VOTE_EXPLANATIONS,
    PROMPT_TEMPLATES,
    CONFIRMATION_VOTE_TEMPLATES,
    THINKING_TAGS,
    ACTION_PATTERNS,
    VOTE_PATTERNS,
    CONFIRMATION_VOTE_PATTERNS,
)
from token_tracker import TokenTracker

# OurLLMNPC 클래스 import (로컬에서 동적으로 불러오기)
try:
    # 여러 가지 import 방법 시도
    try:
        from our_llm_npc import OurLLMNPC
    except ImportError:
        from src.our_llm_npc import OurLLMNPC
    except ImportError:
        import sys
        import os
        # 현재 파일의 디렉토리를 sys.path에 추가
        current_dir = os.path.dirname(os.path.abspath(__file__))
        if current_dir not in sys.path:
            sys.path.append(current_dir)
        from our_llm_npc import OurLLMNPC
    
    OUR_LLM_NPC_AVAILABLE = True
    print("OurLLMNPC module loaded")
except ImportError as e:
    OUR_LLM_NPC_AVAILABLE = False
    print(f"OurLLMNPC module failed to load: {e}")


class Player:
    """Represents an LLM player in the Mafia game."""

    def __init__(self, model_name, player_name, role, language=None, token_tracker=None, use_our_npc=False):
        """
        Initialize a player.

        Args:
            model_name (str): The name of the LLM model to use for this player (hidden from other players).
            player_name (str): The visible name of the player in the game.
            role (Role): The role of the player in the game.
            language (str, optional): The language for the player. Defaults to English.
            token_tracker (TokenTracker): 토큰 사용량을 추적하는 인스턴스.
            use_our_npc (bool): OurLLMNPC 사용 여부
        """
        self.model_name = model_name
        self.player_name = player_name
        self.role = role
        self.alive = True
        self.protected = False  # Whether the player is protected by the doctor
        self.language = language if language else "English"
        self.token_tracker = token_tracker  # 토큰 추적기 추가
        self.investigation_results = []  # Police가 조사한 결과를 저장
        
        # 디버깅: use_our_npc 매개변수 값 출력
        print(f"DEBUG: [{player_name}] Player init - use_our_npc: {use_our_npc}, OUR_LLM_NPC_AVAILABLE: {OUR_LLM_NPC_AVAILABLE}")
        
        # OurLLMNPC 초기화
        self.our_npc = None
        if use_our_npc and OUR_LLM_NPC_AVAILABLE:
            try:
                self.our_npc = OurLLMNPC(self)
                print(f"[{self.player_name}] OurLLMNPC ready")
            except Exception as e:
                print(f"[{self.player_name}] OurLLMNPC init failed: {e}")
        else:
            if use_our_npc and not OUR_LLM_NPC_AVAILABLE:
                print(f"[{self.player_name}] OurLLMNPC requested but module unavailable")
            elif not use_our_npc:
                print(f"[{self.player_name}] plain LLM player")

    def __str__(self):
        """Return a string representation of the player."""
        npc_info = " (OurLLMNPC)" if self.our_npc else " (기존LLM)"
        return f"{self.player_name} ({self.role.value}) [Model: {self.model_name}]{npc_info}"

    def _clean_target_name(self, target_name):
        """
        Clean and normalize target name for better matching.
        
        Args:
            target_name (str): Raw target name from LLM response
            
        Returns:
            str: Cleaned target name
        """
        # Remove common words and punctuation
        import string
        
        # Strip whitespace and punctuation
        cleaned = target_name.strip().strip(string.punctuation)
        
        # Remove common English words that might appear
        common_words = ['player', 'member', 'person', 'target', 'him', 'her', 'them']
        words = cleaned.split()
        filtered_words = [word for word in words if word.lower() not in common_words]
        
        if filtered_words:
            cleaned = ' '.join(filtered_words)
        
        # Remove any remaining brackets or quotes
        cleaned = re.sub(r'[\[\]()"\']', '', cleaned).strip()
        
        return cleaned

    def _find_target_player(self, target_name, all_players, exclude_mafia=False, allow_self=False):
        """
        Find a target player by name.

        Args:
            target_name (str): The name of the target player.
            all_players (list): List of all players in the game.
            exclude_mafia (bool, optional): Whether to exclude Mafia members from targets.

        Returns:
            Player or None: The target player if found, None otherwise.
        """
        original_target = target_name
        target_name = self._clean_target_name(target_name)
        # print(f"DEBUG: Looking for target player: '{original_target}' -> cleaned: '{target_name}'")
        
        # 자기 자신과 죽은 플레이어는 제외, 옵션에 따라 마피아도 제외
        available_players = [p for p in all_players if p.alive and (allow_self or p != self) and (not exclude_mafia or p.role != Role.MAFIA)]
        # print(f"DEBUG: Available players: {[p.player_name for p in available_players]}")
        
        # First try exact match (case insensitive)
        for player in available_players:
            if target_name.lower() == player.player_name.lower():
                # print(f"DEBUG: Found exact match: {player.player_name}")
                return player

        # Try exact match with cleaned player names too
        for player in available_players:
            cleaned_player_name = self._clean_target_name(player.player_name)
            if target_name.lower() == cleaned_player_name.lower():
                # print(f"DEBUG: Found exact match with cleaned names: {player.player_name}")
                return player
                
        # If no exact match, try partial match
        for player in available_players:
            player_name_lower = player.player_name.lower()
            target_lower = target_name.lower()
            
            if (target_lower in player_name_lower or 
                player_name_lower in target_lower or
                any(word in player_name_lower for word in target_lower.split() if len(word) > 2)):
                # print(f"DEBUG: Found partial match: {player.player_name} for target '{target_name}'")
                return player

        # Last resort: try matching by numbers if present
        target_numbers = re.findall(r'\d+', target_name)
        if target_numbers:
            for player in available_players:
                player_numbers = re.findall(r'\d+', player.player_name)
                if any(num in player_numbers for num in target_numbers):
                    # print(f"DEBUG: Found number-based match: {player.player_name} for target '{target_name}'")
                    return player

        # print(f"DEBUG: No player found for target: '{target_name}'")
        return None

    def generate_prompt(
        self, game_state, all_players, mafia_members=None, discussion_history=None
    ):
        """
        Generate a prompt for the player based on their role.

        Args:
            game_state (dict): The current state of the game.
            all_players (list): List of all players in the game.
            mafia_members (list, optional): List of mafia members (only for Mafia role).
            discussion_history (str, optional): History of previous discussions.
                Note: This should only contain day phase messages, night messages are filtered out.

        Returns:
            str: The prompt for the player.
        """
        if discussion_history is None:
            discussion_history = ""

        # 기록에서 자기 발언 표시 (자기 이름을 남처럼 읽지 않게)
        me = self.player_name
        discussion_history = ("\n" + discussion_history).replace(f"\n{me}:", f"\n{me}{t('me_mark', self.language)}:")[1:]

        # Get list of player names (using visible player names)
        player_names = [p.player_name for p in all_players if p.alive]

        # Make sure we're only using player_name (not model_name) for other players
        # This ensures players only know each other by their player names
        player_info = [{"name": p.player_name, "alive": p.alive} for p in all_players]

        # EXAONE 모델에 대해 특별한 간결한 프롬프트 사용
        if "exaone" in self.model_name.lower():
            language_key = "Korean_EXAONE"
        else:
            # Get the appropriate language, defaulting to English if not supported
            language_key = self.language if self.language in GAME_RULES else "English"

        # Get game rules for the player's language
        game_rules = GAME_RULES.get(self.language if self.language in GAME_RULES else "English", GAME_RULES["English"])

        if self.role == Role.MAFIA:
            # For Mafia members (using visible player names)
            if mafia_members is not None:
                mafia_names = [
                    p.player_name for p in mafia_members if p != self and p.alive
                ]
            else:
                mafia_names = []
            mafia_list = f"{', '.join(mafia_names) if mafia_names else 'None (you are the only Mafia left)'}"
            if language_key == "Korean_EXAONE" or self.language == "Korean":
                mafia_list = f"{', '.join(mafia_names) if mafia_names else '없음 (당신이 유일하게 남은 마피아입니다)'}"
            elif self.language == "Spanish":
                mafia_list = f"{', '.join(mafia_names) if mafia_names else 'Ninguno (eres el único miembro de la Mafia que queda)'}"
            elif self.language == "French":
                mafia_list = f"{', '.join(mafia_names) if mafia_names else 'Aucun (vous êtes le seul membre de la Mafia restant)'}"

            prompt = PROMPT_TEMPLATES[language_key][Role.MAFIA].format(
                model_name=self.player_name,  # Use player_name in prompts
                game_rules=game_rules,
                mafia_members=mafia_list,
                player_names=", ".join(player_names),
                game_state=game_state,
                thinking_tag=THINKING_TAGS.get(self.language if self.language in THINKING_TAGS else "English", THINKING_TAGS["English"]),
                discussion_history=discussion_history,
            )
        elif self.role == Role.DOCTOR:
            # For Doctor
            prompt = PROMPT_TEMPLATES[language_key][Role.DOCTOR].format(
                model_name=self.player_name,  # Use player_name in prompts
                game_rules=game_rules,
                player_names=", ".join(player_names),
                game_state=game_state,
                thinking_tag=THINKING_TAGS.get(self.language if self.language in THINKING_TAGS else "English", THINKING_TAGS["English"]),
                discussion_history=discussion_history,
            )
        elif self.role == Role.POLICE:
            # For Police - 조사 결과 정보 추가
            investigation_info = ""
            if self.investigation_results:
                if language_key == "Korean_EXAONE" or self.language == "Korean":
                    investigation_info = "\n\n이전 조사 결과:\n"
                    for result in self.investigation_results:
                        investigation_info += f"라운드 {result['round']}: {result['target']}님의 역할은 {result['role']}입니다.\n"
                else:
                    investigation_info = "\n\nPrevious Investigation Results:\n"
                    for result in self.investigation_results:
                        investigation_info += f"Round {result['round']}: {result['target']} is {result['role']}\n"
            
            prompt = PROMPT_TEMPLATES[language_key][Role.POLICE].format(
                model_name=self.player_name,  # Use player_name in prompts
                game_rules=game_rules,
                player_names=", ".join(player_names),
                game_state=game_state,
                thinking_tag=THINKING_TAGS.get(self.language if self.language in THINKING_TAGS else "English", THINKING_TAGS["English"]),
                discussion_history=discussion_history,
            ) + investigation_info
        else:  # Role.VILLAGER
            # For Villagers
            prompt = PROMPT_TEMPLATES[language_key][Role.VILLAGER].format(
                model_name=self.player_name,  # Use player_name in prompts
                game_rules=game_rules,
                player_names=", ".join(player_names),
                game_state=game_state,
                thinking_tag=THINKING_TAGS.get(self.language if self.language in THINKING_TAGS else "English", THINKING_TAGS["English"]),
                discussion_history=discussion_history,
            )

        if self.language in ("Korean", "English"):
            import prompt_rules  # prompts/rules_<ko|en>.json (판정 뒤 개선 제안으로 고칠 수 있음)
            done = ""
            if self.role == Role.POLICE and self.investigation_results:
                done = ", ".join(sorted({r['target'] for r in self.investigation_results}))
            prompt += prompt_rules.build(me, self.role.value, "Night" in str(game_state), done, lang=self.language)
            # 비교 실험: 모든 플레이어에게 똑같이 역할별 전략 (센서 없음)
            if os.getenv("STRATEGY_ALL", "false").lower() == "true":
                with open(prompt_path("strategy", "json", self.language), encoding="utf-8") as f:
                    strat = json.load(f).get(self.role.value, [])
                if strat:
                    prompt += "\n\n" + "\n".join(strat)
            # 비교 실험 C: 센서 없이 프롬프트로만 정치 전략 (직접 만든 NPC와 같은 내용, 계산된 이름 없음)
            if (self.role == Role.MAFIA and not self.our_npc
                    and os.getenv("MAFIA_POLITICS_PROMPT", "false").lower() == "true"):
                with open(prompt_path("mafia_politics", "txt", self.language), encoding="utf-8") as f:
                    prompt += "\n\n" + f.read().strip()
        return prompt

    def get_response(self, prompt, phase="unknown", round_number=0, game_state=None, all_players=None):
        """
        Get a response from the LLM model using OpenRouter API.

        Args:
            prompt (str): The prompt to send to the model.
            phase (str): 게임 단계 (night, day, etc.)
            round_number (int): 라운드 번호
            game_state (dict): 게임 상태 (OurLLMNPC 사용시 필요)
            all_players (list): 모든 플레이어 목록 (OurLLMNPC 사용시 필요)

        Returns:
            str: The response from the model with private thoughts removed.
        """
        # DEBUG: OurLLMNPC인 경우에만 프롬프트 전체 내용 출력
        if self.our_npc:
            print(f"\n{'='*80}")
            print(f"DEBUG: [{self.player_name}] OurLLMNPC prompt (round {round_number}, {phase})")
            print(f"{'='*80}")
            print(prompt)
            print(f"{'='*80}\n")
        
        # Handle OurLLMNPC override (최신 센서 통합 NPC)
        if self.our_npc:
            try:
                provider = getattr(self, 'history_provider', None)
                response = self.our_npc.get_response_override(
                    prompt=prompt,
                    phase=phase,
                    round_number=round_number,
                    game_state=game_state,
                    all_players=all_players,
                    discussion_history=provider() if provider else "",
                )
                
                # <think> 태그 제거 (다른 플레이어들에게 보이지 않도록)
                cleaned_response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL)
                cleaned_response = re.sub(r"\n\s*\n", "\n\n", cleaned_response)
                cleaned_response = cleaned_response.strip()
                
                return cleaned_response
                
            except Exception as e:
                print(f"[{self.player_name}] OurLLMNPC error, falling back to plain LLM: {e}")
                # 오류 발생시 기본 방식으로 fallback
        
        # 기본 LLM 응답 방식
        print(f"[{self.player_name}] plain LLM generating...")
        response = get_llm_response(self.model_name, prompt)

        # Remove any <think></think> tags and their contents before sharing with other players
        cleaned_response = re.sub(r"<think>.*?</think>", "", response, flags=re.DOTALL)

        # Clean up any extra whitespace that might have been created
        cleaned_response = re.sub(r"\n\s*\n", "\n\n", cleaned_response)
        cleaned_response = cleaned_response.strip()

        # 토큰 사용량 추적 (OurLLMNPC가 자체적으로 추적하지 않을 경우에만)
        if self.token_tracker and not self.our_npc:
            token_info = self.token_tracker.add_usage(
                player_name=self.player_name,
                input_text=prompt,
                output_text=response,
                language=self.language,
                phase=phase,
                round_number=round_number,
                model_name=self.model_name
            )
            print(f"{self.player_name} tokens - input: {token_info['input_tokens']}, output: {token_info['output_tokens']}, total: {token_info['total_tokens']} (phase: {phase}, round: {round_number})")

        print(f"[{self.player_name}] plain LLM done")
        return cleaned_response

    def _parse_night_action_raw(self, response, all_players):
        """
        Parse the night action from the player's response.

        Args:
            response (str): The response from the player (already cleaned of thinking tags).
            all_players (list): List of all players in the game.

        Returns:
            tuple: (action_type, target_player) or (None, None) if no valid action.
        """
        # print(f"DEBUG: Parsing night action for {self.player_name} ({self.role.value})")
        # print(f"DEBUG: Response: {response}")
        
        if self.role == Role.MAFIA:
            # Try patterns from multiple languages for better coverage
            all_patterns = []
            
            # Add patterns from the player's language first
            if self.language in ACTION_PATTERNS and Role.MAFIA in ACTION_PATTERNS[self.language]:
                all_patterns.extend(ACTION_PATTERNS[self.language][Role.MAFIA])
            
            # Add English patterns as fallback
            if self.language != "English" and "English" in ACTION_PATTERNS:
                all_patterns.extend(ACTION_PATTERNS["English"][Role.MAFIA])
            
            # print(f"DEBUG: Using {len(all_patterns)} MAFIA action patterns")
            
            for i, pattern in enumerate(all_patterns):
                # print(f"DEBUG: Trying pattern {i+1}: '{pattern}'")
                match = re.search(pattern, response, re.IGNORECASE)
                if match:
                    target_name = match.group(1).strip()
                    # print(f"DEBUG: Pattern {i+1} matched! Extracted target name: '{target_name}'")
                    # Find the target player, excluding Mafia members
                    target_player = self._find_target_player(
                        target_name, all_players, exclude_mafia=True
                    )
                    if target_player:
                        # print(f"DEBUG: Successfully matched target: {target_player.player_name}")
                        return "kill", target_player
                    else:
                        # print(f"DEBUG: Pattern matched but couldn't find valid target player")
                        pass
                        
            # print(f"DEBUG: No action pattern match found in response")
            return None, None

        elif self.role == Role.DOCTOR:
            # Try patterns from multiple languages for better coverage
            all_patterns = []
            
            # Add patterns from the player's language first
            if self.language in ACTION_PATTERNS and Role.DOCTOR in ACTION_PATTERNS[self.language]:
                all_patterns.extend(ACTION_PATTERNS[self.language][Role.DOCTOR])
            
            # Add English patterns as fallback
            if self.language != "English" and "English" in ACTION_PATTERNS:
                all_patterns.extend(ACTION_PATTERNS["English"][Role.DOCTOR])
            
            # print(f"DEBUG: Using {len(all_patterns)} DOCTOR action patterns")
            
            for i, pattern in enumerate(all_patterns):
                # print(f"DEBUG: Trying pattern {i+1}: '{pattern}'")
                match = re.search(pattern, response, re.IGNORECASE)
                if match:
                    target_name = match.group(1).strip()
                    # print(f"DEBUG: Pattern {i+1} matched! Extracted target name: '{target_name}'")
                    # Find the target player
                    target_player = self._find_target_player(target_name, all_players, allow_self=True)  # 의사는 자기 보호 가능
                    if target_player:
                        # print(f"DEBUG: Successfully matched target: {target_player.player_name}")
                        return "protect", target_player
                    else:
                        # print(f"DEBUG: Pattern matched but couldn't find valid target player")
                        pass
                        
            # print(f"DEBUG: No action pattern match found in response")
            return None, None

        elif self.role == Role.POLICE:
            # Try patterns from multiple languages for better coverage
            all_patterns = []
            
            # Add patterns from the player's language first
            if self.language in ACTION_PATTERNS and Role.POLICE in ACTION_PATTERNS[self.language]:
                all_patterns.extend(ACTION_PATTERNS[self.language][Role.POLICE])
            
            # Add English patterns as fallback
            if self.language != "English" and "English" in ACTION_PATTERNS:
                all_patterns.extend(ACTION_PATTERNS["English"][Role.POLICE])
            
            # print(f"DEBUG: Using {len(all_patterns)} POLICE action patterns")
            
            for i, pattern in enumerate(all_patterns):
                # print(f"DEBUG: Trying pattern {i+1}: '{pattern}'")
                match = re.search(pattern, response, re.IGNORECASE)
                if match:
                    target_name = match.group(1).strip()
                    # print(f"DEBUG: Pattern {i+1} matched! Extracted target name: '{target_name}'")
                    # Find the target player
                    target_player = self._find_target_player(target_name, all_players)
                    if target_player:
                        # print(f"DEBUG: Successfully matched target: {target_player.player_name}")
                        return "investigate", target_player
                    else:
                        # print(f"DEBUG: Pattern matched but couldn't find valid target player")
                        pass
                        
            # print(f"DEBUG: No action pattern match found in response")
            return None, None
        else:
            # Villagers don't have night actions
            return None, None

    def _parse_day_vote_raw(self, response, all_players):
        """
        Parse the day vote from the player's response.

        Args:
            response (str): The response from the player (already cleaned of thinking tags).
            all_players (list): List of all players in the game.

        Returns:
            Player or None: The player being voted for, or None if no valid vote.
        """
        # print(f"DEBUG: Parsing day vote for {self.player_name}")
        # print(f"DEBUG: Response: {response}")
        
        # Try patterns from multiple languages for better coverage
        all_patterns = []
        
        # Add patterns from the player's language first
        if self.language in VOTE_PATTERNS:
            all_patterns.extend(VOTE_PATTERNS[self.language])
        
        # Add English patterns as fallback
        if self.language != "English" and "English" in VOTE_PATTERNS:
            all_patterns.extend(VOTE_PATTERNS["English"])
        
        # print(f"DEBUG: Using {len(all_patterns)} VOTE_PATTERNS")
        
        try:
            for i, pattern in enumerate(all_patterns):
                # print(f"DEBUG: Trying vote pattern {i+1}: '{pattern}'")
                match = re.search(pattern, response, re.IGNORECASE)
                if match:
                    target_name = match.group(1).strip()
                    # print(f"DEBUG: Pattern {i+1} matched! Extracted vote target: '{target_name}'")
                    # Find the target player
                    target_player = self._find_target_player(target_name, all_players)
                    if target_player:
                        # print(f"DEBUG: Successfully matched vote target: {target_player.player_name}")
                        return target_player
                    else:
                        # print(f"DEBUG: Pattern matched but couldn't find valid target player")
                        pass
                        
            # print(f"DEBUG: No vote pattern match found in response")
                
        except re.error as e:
            # print(f"DEBUG: Regex error occurred: {e}")
            raise
            
        return None

    def get_confirmation_vote(self, game_state):
        """
        Get a confirmation vote from the player on whether to eliminate another player.

        Args:
            game_state (dict): The current state of the game, including who is up for elimination.

        Returns:
            str: "agree" or "disagree" indicating the player's vote
        """
        player_to_eliminate = game_state["confirmation_vote_for"]
        game_state_str = game_state["game_state"]

        # Get the appropriate language, defaulting to English if not supported
        language = (
            self.language
            if self.language in CONFIRMATION_VOTE_EXPLANATIONS
            else "English"
        )

        # Get confirmation vote explanation for the player's language
        confirmation_explanation = CONFIRMATION_VOTE_EXPLANATIONS[language].format(
            player_to_eliminate=player_to_eliminate
        )

        # Generate prompt based on language
        prompt = CONFIRMATION_VOTE_TEMPLATES[language].format(
            model_name=self.player_name,  # Use player_name in prompts
            player_to_eliminate=player_to_eliminate,
            confirmation_vote_explanation=confirmation_explanation,
            game_state=game_state_str,
            thinking_tag=THINKING_TAGS[language],
        )

        if language in ("Korean", "English"):
            me = self.player_name
            ctx = [t("confirm.you", language, name=me, role=role_name(self.role.value, language))]
            mates = [m for m in game_state.get("mafia_members", []) if m != me]
            if self.role == Role.MAFIA:
                ctx.append(t("confirm.mates", language, names=", ".join(mates) if mates else t("none", language)))
            if self.role == Role.POLICE and getattr(self, "investigation_results", None):
                ctx.append(t("confirm.my_results", language) + ", ".join(f"{r['target']}={r['role']}" for r in self.investigation_results))
            if player_to_eliminate == me:
                ctx.append(t("confirm.it_is_you", language))
            hist = (game_state.get("discussion_history") or "")[-3000:]
            hist = ("\n" + hist).replace(f"\n{me}:", f"\n{me}{t('me_mark', language)}:")[1:]
            import prompt_rules
            prompt = ("\n".join(ctx) + "\n\n" + t("confirm.history", language) + "\n" + hist + "\n\n" + prompt +
                      "\n\n" + prompt_rules.confirm_rules(lang=language))

        # 확인 투표는 structured output으로 결정을 받는다 (형식 문제 없음)
        if language in ("Korean", "English"):
            yes, no = t("confirm.yes", language), t("confirm.no", language)
            schema = {"type": "object", "additionalProperties": False, "required": ["reason", "decision"],
                      "properties": {"reason": {"type": "string"}, "decision": {"type": "string", "enum": [yes, no]}}}
            try:
                raw = get_llm_response(self.model_name, prompt, schema=schema, schema_name="confirm")
                data = json.loads(raw[raw.index("{"): raw.rindex("}") + 1])
                print(f"[{self.player_name}] {t('log.confirm', language)}: {data['decision']} — {data.get('reason', '')[:80]}")
                return "agree" if data["decision"] == yes else "disagree"
            except Exception:
                pass  # 실패하면 아래 글 방식으로

        response = self.get_response(prompt, phase="day", round_number=0)
        text = response or ""

        m = re.search(r"(?:최종|Final)\s*[:：]\s*(동의|찬성|반대|Agree|Disagree)", text, re.I)
        if m:
            return "disagree" if m.group(1).lower() in ("반대", "disagree") else "agree"
        # 한국어는 \b가 잘 안 먹으므로 부정 표현을 먼저 본다
        low = text.lower()
        for neg in ("반대", "동의 안", "동의하지", "동의 못", "disagree", "reject", "pas d'accord", "desacuerdo"):
            if neg in low:
                return "disagree"
        for pos in ("동의", "찬성", "agree", "confirm", "acuerdo", "d'accord"):
            if pos in low:
                return "agree"
        return "disagree"

    def _structured_pick(self, speech, candidates, kind):
        """글에서 대상을 못 읽었을 때, 방금 한 말에 맞는 대상을 JSON Schema(enum)로 한 번 더 받는다."""
        names = [p.player_name for p in candidates]
        if not names:
            return None
        schema = {"type": "object", "additionalProperties": False, "required": ["target"],
                  "properties": {"target": {"type": "string", "enum": names}}}
        word = t("act." + kind, self.language)
        prompt = t("pick.prompt", self.language, me=self.player_name, kind=word, speech=speech, names=", ".join(names))
        try:
            raw = get_llm_response(self.model_name, prompt, schema=schema, schema_name=kind)
            name = json.loads(raw[raw.index("{"): raw.rindex("}") + 1]).get("target")
        except Exception:
            return None
        pick = next((p for p in candidates if p.player_name == name), None)
        if pick:
            print(f"[{self.player_name}] {t('log.repick', self.language, kind=word)} → {name}")
        return pick

    def parse_night_action(self, response, all_players):
        """자기 자신을 대상으로 한 조사·살해는 무효 (의사 자기 보호는 허용)"""
        action, target = self._parse_night_action_raw(response, all_players)
        if not target:
            verb = {Role.MAFIA: ("kill", "kill"), Role.DOCTOR: ("protect", "protect"), Role.POLICE: ("investigate", "investigate")}.get(self.role)
            if verb:
                cands = [p for p in all_players if p.alive and (p is not self or self.role == Role.DOCTOR)
                         and not (self.role == Role.MAFIA and p.role == Role.MAFIA)]
                pick = self._structured_pick(response, cands, verb[1])
                if pick:
                    action, target = verb[0], pick
        if target is self and self.role != Role.DOCTOR:
            print(f"[{self.player_name}] action on self is invalid")
            return None, None
        return action, target

    def parse_day_vote(self, response, all_players):
        """자기 자신에게 한 투표는 무효"""
        target = self._parse_day_vote_raw(response, all_players)
        if not target:
            target = self._structured_pick(response, [p for p in all_players if p.alive and p is not self], "vote")
        if target is self:
            print(f"[{self.player_name}] vote for self is invalid")
            return None
        return target
