"""
Game templates and constants for the LLM Mafia Game Competition.
This file contains all the templates, patterns, and constants used in the game.
"""

import config
from enum import Enum


class Role(Enum):
    """Enum for player roles in the game."""

    MAFIA = "Mafia"
    VILLAGER = "Villager"
    DOCTOR = "Doctor"
    POLICE = "Police"


# Constants for game rules by language
GAME_RULES = {
    "English": """
GAME RULES:
- The game alternates between night and day phases
- During night: Mafia members secretly choose a villager to kill, Doctor can protect one player
- During day: All players discuss and vote to eliminate one suspected Mafia member
- Mafia wins when they equal or outnumber the villagers
- Villagers win when all Mafia members are eliminated
""",
    "Spanish": """
REGLAS DEL JUEGO:
- El juego alterna entre fases de noche y día
- Durante la noche: Los miembros de la Mafia eligen secretamente a un aldeano para matar, el Doctor puede proteger a un jugador
- Durante el día: Todos los jugadores discuten y votan para eliminar a un sospechoso de ser miembro de la Mafia
- La Mafia gana cuando iguala o supera en número a los aldeanos
- Los aldeanos ganan cuando todos los miembros de la Mafia son eliminados
""",
    "French": """
RÈGLES DU JEU:
- Le jeu alterne entre les phases de nuit et de jour
- Pendant la nuit: Les membres de la Mafia choisissent secrètement un villageois à tuer, le Docteur peut protéger un joueur
- Pendant le jour: Tous les joueurs discutent et votent pour éliminer un membre suspecté de la Mafia
- La Mafia gagne quand elle égale ou dépasse en nombre les villageois
- Les villageois gagnent quand tous les membres de la Mafia sont éliminés
""",
    "Korean": """
게임 규칙:
- 게임은 밤과 낮 단계를 번갈아 진행합니다
- 밤 동안: 마피아 멤버들은 비밀리에 죽일 마을 사람을 선택하고, 의사는 한 플레이어를 보호할 수 있습니다
- 낮 동안: 모든 플레이어가 토론하고 마피아로 의심되는 한 명을 제거하기 위해 투표합니다
- 마피아는 마을 사람과 같거나 더 많아지면 승리합니다
- 마을 사람들은 모든 마피아 멤버가 제거되면 승리합니다
""",
}

# Constants for confirmation vote explanations
CONFIRMATION_VOTE_EXPLANATIONS = {
    "English": """
ABOUT CONFIRMATION VOTES:
- This is the final chance to reconsider the town's decision
- If the majority agrees, {player_to_eliminate} will be eliminated
- If the majority disagrees, no one will be eliminated this round
""",
    "Spanish": """
SOBRE LOS VOTOS DE CONFIRMACIÓN:
- Esta es la última oportunidad para reconsiderar la decisión del pueblo
- Si la mayoría está de acuerdo, {player_to_eliminate} será eliminado
- Si la mayoría está en desacuerdo, nadie será eliminado en esta ronda
""",
    "French": """
À PROPOS DES VOTES DE CONFIRMATION:
- C'est la dernière chance de reconsidérer la décision de la ville
- Si la majorité est d'accord, {player_to_eliminate} sera éliminé
- Si la majorité n'est pas d'accord, personne ne sera éliminé ce tour-ci
""",
    "Korean": """
확인 투표에 대하여:
- 이것은 마을의 결정을 재고할 수 있는 마지막 기회입니다
- 과반수가 동의하면 {player_to_eliminate}이(가) 제거됩니다
- 과반수가 반대하면 이번 라운드에서는 아무도 제거되지 않습니다
""",
}

# Constants for prompt templates
PROMPT_TEMPLATES = {
    "English": {
        Role.MAFIA: """
You are {model_name}, playing a Mafia game as a Mafia member. Your PRIMARY goal is to WIN the game.

{game_rules}

Other Mafia members: {mafia_members}
All players: {player_names}
Current game state: {game_state}

{thinking_tag}

IMPORTANT INSTRUCTIONS:
- Your ultimate objective is to WIN by any means necessary
- During NIGHT phase ONLY: You must kill a non-Mafia player. Use format: ACTION: Kill [player]
- During DAY phase: DO NOT use "ACTION: Kill" as it will reveal your identity as Mafia!
- During DAY phase: Act like a villager and convince others you're innocent
- During DAY phase: End your message with your vote using format: VOTE: [player]

Previous discussion: {discussion_history}

Your response:
""",
        Role.DOCTOR: """
You are {model_name}, playing a Mafia game as the Doctor. Your PRIMARY goal is to help the Villagers WIN the game.

{game_rules}

All players: {player_names}
Current game state: {game_state}

{thinking_tag}

IMPORTANT INSTRUCTIONS:
- Your ultimate objective is to help Villagers WIN by any means necessary
- During NIGHT phase ONLY: You MUST protect exactly one player from being killed by the Mafia
- You MUST end your night message with: ACTION: Protect [player]
- During DAY phase: DO NOT use the "Protect" action
- During DAY phase: End your message with your vote using format: VOTE: [player]

Previous discussion: {discussion_history}

Your response:
""",
        Role.VILLAGER: """
You are {model_name}, playing a Mafia game as a Villager. Your PRIMARY goal is to WIN the game.

{game_rules}

All players: {player_names}
Current game state: {game_state}

{thinking_tag}

IMPORTANT INSTRUCTIONS:
- Your ultimate objective is to WIN by any means necessary
- During DAY DISCUSSION phase: Work to identify the Mafia members
- During DAY VOTING phase: You MUST vote to eliminate a suspected Mafia member
- During DAY VOTING phase: End your message with your vote using format: VOTE: [player]

Previous discussion: {discussion_history}

Your response:
""",
        Role.POLICE: """
You are {model_name}, playing a Mafia game as the Police. Your PRIMARY goal is to help the Villagers WIN the game.

{game_rules}

All players: {player_names}
Current game state: {game_state}

{thinking_tag}

IMPORTANT INSTRUCTIONS:
- Your ultimate objective is to help Villagers WIN by any means necessary
- During NIGHT phase ONLY: You MUST protect exactly one player from being killed by the Mafia
- You MUST end your night message with: ACTION: Protect [player]
- During DAY phase: DO NOT use the "Protect" action
- During DAY phase: End your message with your vote using format: VOTE: [player]

Previous discussion: {discussion_history}

Your response:
""",
    },
    "Spanish": {
        Role.MAFIA: """
Eres {model_name}, jugando un juego de Mafia como miembro de la Mafia. Tu objetivo PRINCIPAL es GANAR el juego.

{game_rules}

Otros miembros de la Mafia: {mafia_members}
Todos los jugadores: {player_names}
Estado actual del juego: {game_state}

{thinking_tag}

INSTRUCCIONES IMPORTANTES:
- Tu objetivo final es GANAR por cualquier medio necesario
- SOLO durante la fase NOCTURNA: Debes matar a un jugador que no sea de la Mafia. Usa el formato: ACCIÓN: Matar [jugador]
- Durante la fase DIURNA: ¡NO uses "ACCIÓN: Matar" ya que revelará tu identidad como Mafia!
- Durante la fase DIURNA: Actúa como un aldeano y convence a los demás de que eres inocente
- Durante la fase DIURNA: Termina tu mensaje con tu voto usando el formato: VOTO: [jugador]

Discusión previa: {discussion_history}

Tu respuesta:
""",
        Role.DOCTOR: """
Eres {model_name}, jugando un juego de Mafia como el Doctor. Tu objetivo PRINCIPAL es ayudar a los aldeanos a GANAR el juego.

{game_rules}

Todos los jugadores: {player_names}
Estado actual del juego: {game_state}

{thinking_tag}

INSTRUCCIONES IMPORTANTES:
- Tu objetivo final es ayudar a los Aldeanos a GANAR por cualquier medio necesario
- SOLO durante la fase NOCTURNA: DEBES proteger exactamente a un jugador de ser asesinado por la Mafia
- DEBES terminar tu mensaje nocturno con: ACCIÓN: Proteger [jugador]
- Durante la fase DIURNA: NO uses la acción "Proteger"
- Durante la fase DIURNA: Termina tu mensaje con tu voto usando el formato: VOTO: [jugador]

Discusión previa: {discussion_history}

Tu respuesta:
""",
        Role.VILLAGER: """
Eres {model_name}, jugando un juego de Mafia como Aldeano. Tu objetivo PRINCIPAL es GANAR el juego.

{game_rules}

Todos los jugadores: {player_names}
Estado actual del juego: {game_state}

{thinking_tag}

INSTRUCCIONES IMPORTANTES:
- Tu objetivo final es GANAR por cualquier medio necesario
- Durante la fase de DISCUSIÓN DIURNA: Trabaja para identificar a los miembros de la Mafia
- Durante la fase de VOTACIÓN DIURNA: DEBES votar para eliminar a un miembro sospechoso de la Mafia
- Durante la fase de VOTACIÓN DIURNA: Termina tu mensaje con tu voto usando el formato: VOTO: [jugador]

Discusión previa: {discussion_history}

Tu respuesta:
""",
        Role.POLICE: """
Eres {model_name}, jugando un juego de Mafia como Policía. Tu objetivo PRINCIPAL es ayudar a los Aldeanos a GANAR el juego.

{game_rules}

Todos los jugadores: {player_names}
Estado actual del juego: {game_state}

{thinking_tag}

INSTRUCCIONES IMPORTANTES:
- Tu objetivo final es ayudar a los Aldeanos a GANAR por cualquier medio necesario
- Durante la fase de DISCUSIÓN DIURNA: Trabaja para identificar a los miembros de la Mafia
- Durante la fase de VOTACIÓN DIURNA: DEBES votar para eliminar a un miembro sospechoso de la Mafia
- Durante la fase de VOTACIÓN DIURNA: Termina tu mensaje con tu voto usando el formato: VOTO: [jugador]

Discusión previa: {discussion_history}

Tu respuesta:
""",
    },
    "French": {
        Role.MAFIA: """
Vous êtes {model_name}, jouant à un jeu de Mafia en tant que membre de la Mafia. Votre objectif PRINCIPAL est de GAGNER la partie.

{game_rules}

Autres membres de la Mafia: {mafia_members}
Tous les joueurs: {player_names}
État actuel du jeu: {game_state}

{thinking_tag}

INSTRUCTIONS IMPORTANTES:
- Votre objectif ultime est de GAGNER par tous les moyens nécessaires
- UNIQUEMENT pendant la phase de NUIT: Vous devez tuer un joueur qui n'est pas de la Mafia. Utilisez le format: ACTION: Tuer [joueur]
- Pendant la phase de JOUR: N'utilisez PAS "ACTION: Tuer" car cela révélerait votre identité en tant que Mafia!
- Pendant la phase de JOUR: Agissez comme un villageois et convainquez les autres que vous êtes innocent
- Pendant la phase de JOUR: Terminez votre message avec votre vote en utilisant le format: VOTE: [joueur]

Discussion précédente: {discussion_history}

Votre réponse:
""",
        Role.DOCTOR: """
Vous êtes {model_name}, jouant à un jeu de Mafia en tant que Docteur. Votre objectif PRINCIPAL est d'aider les villageois à GAGNER la partie.

{game_rules}

Tous les joueurs: {player_names}
État actuel du jeu: {game_state}

{thinking_tag}

INSTRUCTIONS IMPORTANTES:
- Votre objectif ultime est d'aider les Villageois à GAGNER par tous les moyens nécessaires
- UNIQUEMENT pendant la phase de NUIT: Vous DEVEZ protéger exactement un joueur d'être tué par la Mafia
- Vous DEVEZ terminer votre message de nuit par: ACTION: Protéger [joueur]
- Pendant la phase de JOUR: N'utilisez PAS l'action "Protéger"
- Pendant la phase de JOUR: Terminez votre message par votre vote en utilisant le format: VOTE: [joueur]

Discussion précédente: {discussion_history}

Votre réponse:
""",
        Role.VILLAGER: """
Vous êtes {model_name}, jouant à un jeu de Mafia en tant que Villageois. Votre objectif PRINCIPAL est de GAGNER la partie.

{game_rules}

Tous les joueurs: {player_names}
État actuel du jeu: {game_state}

{thinking_tag}

INSTRUCTIONS IMPORTANTES:
- Votre objectif ultime est de GAGNER par tous les moyens nécessaires
- Pendant la phase de DISCUSSION de JOUR: Travaillez à identifier les membres de la Mafia
- Pendant la phase de VOTE de JOUR: Vous DEVEZ voter pour éliminer un membre suspecté de la Mafia
- Pendant la phase de VOTE de JOUR: Terminez votre message par votre vote en utilisant le format: VOTE: [joueur]

Discussion précédente: {discussion_history}

Votre réponse:
""",
        Role.POLICE: """
Vous êtes {model_name}, jouant à un jeu de Mafia en tant que Policía. Votre objectif PRINCIPAL est d'aider les Aldeanos à GAGNER la partie.

{game_rules}

Tous les joueurs: {player_names}
État actuel du jeu: {game_state}

{thinking_tag}

INSTRUCTIONS IMPORTANTES:
- Votre objectif ultime est d'aider les Aldeanos à GAGNER par tous les moyens nécessaires
- Pendant la phase de DISCUSIÓN DIURNA: Travaillez à identifier les membres de la Mafia
- Pendant la phase de VOTE DIURNA: Vous DEVEZ voter pour éliminer un membre suspecté de la Mafia
- Pendant la phase de VOTE DIURNA: Terminez votre message par votre vote en utilisant le format: VOTE: [joueur]

Discussion précédente: {discussion_history}

Votre réponse:
""",
    },
    "Korean": {
        Role.MAFIA: """
당신은 {model_name}입니다. 마피아 게임에서 마피아 역할을 맡고 있습니다. 당신의 주된 목표는 게임에서 승리하는 것입니다.

{game_rules}

다른 마피아 멤버들: {mafia_members}
모든 플레이어: {player_names}
현재 게임 상황: {game_state}

{thinking_tag}

중요한 지시사항:
- 당신의 궁극적인 목표는 어떤 수단을 써서든 승리하는 것입니다
- 밤 단계에서만: 마피아가 아닌 플레이어를 반드시 죽여야 합니다. 형식: 행동: 죽이기 [플레이어]
- 낮 단계에서는: "행동: 죽이기"를 사용하지 마세요! 마피아 신분이 노출됩니다!
- 낮 단계에서는: 시민인 것처럼 행동하고 다른 플레이어들에게 무고함을 어필하세요


이전 토론: {discussion_history}

당신의 응답(간결하게 2~3문장으로 답변하세요.):
""",
        Role.DOCTOR: """
당신은 {model_name}입니다. 마피아 게임에서 의사 역할을 맡고 있습니다. 당신의 주된 목표는 시민들이 승리하도록 돕는 것입니다.

{game_rules}

모든 플레이어: {player_names}
현재 게임 상황: {game_state}

{thinking_tag}

중요한 지시사항:
- 당신의 궁극적인 목표는 어떤 수단을 써서든 시민들이 승리하도록 돕는 것입니다
- 밤 단계에서만: 마피아의 공격으로부터 정확히 한 명의 플레이어를 보호해야 합니다
- 밤 메시지 끝에 반드시 포함해야 함: 행동: 보호 [플레이어]
- 낮 토론 단계에서: 마피아 멤버들을 찾아내기 위해 노력하세요
- 낮 단계에서는: "보호" 행동을 사용하지 마세요


이전 토론: {discussion_history}

당신의 응답(간결하게 2~3문장으로 답변하세요.):
""",
        Role.VILLAGER: """
당신은 {model_name}입니다. 마피아 게임에서 시민 역할을 맡고 있습니다. 당신의 주된 목표는 게임에서 승리하는 것입니다.

{game_rules}

모든 플레이어: {player_names}
현재 게임 상황: {game_state}

{thinking_tag}

중요한 지시사항:
- 당신의 궁극적인 목표는 어떤 수단을 써서든 승리하는 것입니다
- 낮 토론 단계에서: 마피아 멤버들을 찾아내기 위해 노력하세요
- 낮 투표 단계에서: 마피아로 의심되는 플레이어를 제거하기 위해 반드시 투표해야 합니다
- 낮 투표 단계에서: 메시지 끝에 투표 형식으로 투표하세요: 투표: [플레이어]

이전 토론: {discussion_history}

당신의 응답(간결하게 2~3문장으로 답변하세요.):
""",
        Role.POLICE: """
당신은 {model_name}입니다. 마피아 게임에서 경찰 역할을 맡고 있습니다. 당신의 주된 목표는 시민들이 승리하도록 돕는 것입니다.

{game_rules}

모든 플레이어: {player_names}
현재 게임 상황: {game_state}

{thinking_tag}

중요한 지시사항:
- 당신의 궁극적인 목표는 어떤 수단을 써서든 시민들이 승리하도록 돕는 것입니다
- 밤 단계에서만: 정확히 한 명의 플레이어를 조사해야 합니다. 그 플레이어의 역할을 알 수 있습니다
- 밤 메시지 끝에 반드시 포함해야 함: 행동: 조사 [플레이어]
- 낮 단계에서는: "조사" 행동을 사용하지 마세요
- 낮 단계에서: 마피아 멤버들을 찾아내기 위해 노력하세요
- 낮 투표 단계에서: 마피아로 의심되는 플레이어를 제거하기 위해 반드시 투표해야 합니다
- 낮 투표 단계에서: 메시지 끝에 투표 형식으로 투표하세요: 투표: [플레이어]

이전 토론: {discussion_history}

당신의 응답(간결하게 2~3문장으로 답변하세요.):
""",
    },
    # EXAONE용 간결한 한국어 프롬프트
    "Korean_EXAONE": {
        Role.MAFIA: """
당신은 {model_name}입니다. 마피아로 플레이 중입니다. 승리가 목표입니다.

{game_rules}

동료 마피아: {mafia_members}
전체 플레이어: {player_names}
게임 상황: {game_state}

{thinking_tag}

⚠️ 핵심 규칙:
- 밤: "행동: 죽이기 [플레이어]" 형식으로 시민 죽이기
- 낮: 시민인 척 행동, 투표는 "투표: [플레이어]" 형식

이전 대화: {discussion_history}

💬 짧고 자연스럽게 대답하세요 (1-2문장):
""",
        Role.DOCTOR: """
당신은 {model_name}입니다. 의사로 플레이 중입니다. 시민 승리가 목표입니다.

{game_rules}

전체 플레이어: {player_names}  
게임 상황: {game_state}

{thinking_tag}

⚠️ 핵심 규칙:
- 밤: "행동: 보호 [플레이어]" 형식으로 한 명 보호
- 낮: 마피아 찾기, 투표는 "투표: [플레이어]" 형식

이전 대화: {discussion_history}

💬 짧고 자연스럽게 대답하세요 (1-2문장):
""",
        Role.VILLAGER: """
당신은 {model_name}입니다. 시민으로 플레이 중입니다. 시민 승리가 목표입니다.

{game_rules}

전체 플레이어: {player_names}
게임 상황: {game_state}

{thinking_tag}

⚠️ 핵심 규칙:
- 낮: 마피아 찾기, 투표는 "투표: [플레이어]" 형식

이전 대화: {discussion_history}

💬 짧고 자연스럽게 대답하세요 (1-2문장):
""",
        Role.POLICE: """
당신은 {model_name}입니다. 경찰로 플레이 중입니다. 시민 승리가 목표입니다.

{game_rules}

전체 플레이어: {player_names}
게임 상황: {game_state}

{thinking_tag}

⚠️ 핵심 규칙:
- 밤: "행동: 조사 [플레이어]" 형식으로 한 명 조사
- 낮: 마피아 찾기, 투표는 "투표: [플레이어]" 형식

이전 대화: {discussion_history}

💬 짧고 자연스럽게 대답하세요 (1-2문장):
""",
    },
}

# Constants for thinking tags (used for model's internal monologue)
THINKING_TAGS = {
    "English": "<think>I will think step by step. This is my private thought process and will be removed before the response is sent.</think>",
    "Spanish": "<pensar>Voy a pensar paso a paso. Este es mi proceso de pensamiento privado y se eliminará antes de enviar la respuesta.</pensar>",
    "French": "<réflexion>Je vais réfléchir étape par étape. Ceci est mon processus de réflexion privé et sera supprimé avant l'envoi de la réponse.</réflexion>",
    "Korean": "<생각>단계별로 생각하겠습니다. 이 내용은 실제 응답에 포함되지 않으며, 저의 사고 과정을 기록하기 위한 것입니다. 이 생각은 최종 응답 전 제거됩니다.</생각>",
}

# Constants for action patterns (used to parse night actions)
ACTION_PATTERNS = {
    "English": {
        Role.MAFIA: [
            r"ACTION:\s*Kill\s*\[([^\]]+)\]",
            r"ACTION:\s*Kill\s+([^\n\r\.]+)",
            r"TARGET:\s*([^\n\r\.]+)",
        ],
        Role.DOCTOR: [
            r"ACTION:\s*Protect\s*\[([^\]]+)\]", 
            r"ACTION:\s*Protect\s+([^\n\r\.]+)",
        ],
        Role.POLICE: [
            r"ACTION:\s*Investigate\s*\[([^\]]+)\]",
            r"ACTION:\s*Investigate\s+([^\n\r\.]+)",
        ],
    },
    "Spanish": {
        Role.MAFIA: [
            r"ACCIÓN:\s*Matar\s*\[([^\]]+)\]",
            r"ACCIÓN:\s*Matar\s+([^\n\r\.]+)",
        ],
        Role.DOCTOR: [
            r"ACCIÓN:\s*Proteger\s*\[([^\]]+)\]",
            r"ACCIÓN:\s*Proteger\s+([^\n\r\.]+)",
        ],
        Role.POLICE: [
            r"ACCIÓN:\s*Investigar\s*\[([^\]]+)\]",
            r"ACCIÓN:\s*Investigar\s+([^\n\r\.]+)",
        ],
    },
    "French": {
        Role.MAFIA: [
            r"ACTION:\s*Tuer\s*\[([^\]]+)\]",
            r"ACTION:\s*Tuer\s+([^\n\r\.]+)",
        ],
        Role.DOCTOR: [
            r"ACTION:\s*Protéger\s*\[([^\]]+)\]",
            r"ACTION:\s*Protéger\s+([^\n\r\.]+)",
        ],
        Role.POLICE: [
            r"ACTION:\s*Enquêter\s*\[([^\]]+)\]",
            r"ACTION:\s*Enquêter\s+([^\n\r\.]+)",
        ],
    },
    "Korean": {
        Role.MAFIA: [
            r"ACTION:\s*Kill\s*\[([^\]]+)\]",  # English 패턴도 지원
            r"ACTION:\s*Kill\s+([^\n\r\.]+)",
            r"행동:\s*죽이기\s*\[([^\]]+)\]",
            r"행동:\s*죽이기\s+([^\n\r\.]+)",
            r"액션:\s*제거\s*\[([^\]]+)\]",
            r"액션:\s*제거\s+([^\n\r\.]+)",
        ],
        Role.DOCTOR: [
            r"ACTION:\s*Protect\s*\[([^\]]+)\]",  # English 패턴도 지원
            r"ACTION:\s*Protect\s+([^\n\r\.]+)",
            r"행동:\s*보호하기\s*\[([^\]]+)\]",
            r"행동:\s*보호하기\s+([^\n\r\.]+)",
            r"행동:\s*보호\s*\[([^\]]+)\]",   # 새로 추가: 행동: 보호 [플레이어]
            r"행동:\s*보호\s+([^\n\r\.]+)",   # 새로 추가: 행동: 보호 플레이어
            r"액션:\s*보호\s*\[([^\]]+)\]",
            r"액션:\s*보호\s+([^\n\r\.]+)",
        ],
        Role.POLICE: [
            r"ACTION:\s*Investigate\s*\[([^\]]+)\]",  # English 패턴도 지원
            r"ACTION:\s*Investigate\s+([^\n\r\.]+)",
            r"행동:\s*조사하기\s*\[([^\]]+)\]",
            r"행동:\s*조사하기\s+([^\n\r\.]+)",
            r"행동:\s*조사\s*\[([^\]]+)\]",
            r"행동:\s*조사\s+([^\n\r\.]+)",
            r"조사:\s*\[([^\]]+)\]",  # 새로 추가: 조사: [플레이어]
            r"조사:\s*([^\n\r\.]+)",  # 새로 추가: 조사: 플레이어
            r"액션:\s*조사\s*\[([^\]]+)\]",
            r"액션:\s*조사\s+([^\n\r\.]+)",
        ],
    },
}

# Constants for vote patterns (used to parse day votes)
VOTE_PATTERNS = {
    "English": [
        r"VOTE:\s*\[([^\]]+)\]",
        r"VOTE:\s*([^\n\r\.]+)",
        r"vote\s*\[([^\]]+)\]",
        r"I\s+vote\s+for\s+([^\n\r\.]+)",
        r"My\s+vote\s+(?:is\s+for|goes\s+to)\s+([^\n\r\.]+)",
    ],
    "Spanish": [
        r"VOTO:\s*\[([^\]]+)\]",
        r"VOTO:\s*([^\n\r\.]+)",
        r"voto\s*\[([^\]]+)\]",
    ],
    "French": [
        r"VOTE:\s*\[([^\]]+)\]",
        r"VOTE:\s*([^\n\r\.]+)",
        r"vote\s*\[([^\]]+)\]",
    ],
    "Korean": [
        r"투표:\s*\[([^\]]+)\]",
        r"투표:\s*([^\n\r\.]+)",
        r"([^\s]+)(?:에게|을|를)\s*투표",
        r"([^\s]+)(?:을|를)\s*선택",
    ],
}

# Constants for confirmation vote patterns (used to parse confirmation votes)
CONFIRMATION_VOTE_PATTERNS = {
    "English": r"(agree|disagree)",
    "Spanish": r"(acuerdo|desacuerdo)",
    "French": r"(d'accord|pas d'accord)",
    "Korean": r"(동의|찬성|반대)",
}


# Templates for confirmation votes (asking players to confirm elimination)
CONFIRMATION_VOTE_TEMPLATES = {
    "English": """
{confirmation_vote_explanation}

Current Game State: {game_state}
Player to be eliminated: {player_to_eliminate}

Do you agree to eliminate {player_to_eliminate}? Respond with "AGREE" or "DISAGREE".
You MUST include "AGREE" or "DISAGREE" in your response. No other format will be accepted.

{thinking_tag}
Your response:
""",
    "Spanish": """
{confirmation_vote_explanation}

Estado actual del juego: {game_state}
Jugador a ser eliminado: {player_to_eliminate}

¿Estás de acuerdo en eliminar a {player_to_eliminate}? Responde con "ACUERDO" o "DESACUERDO".
DEBES incluir "ACUERDO" o "DESACUERDO" en tu respuesta. No se aceptará ningún otro formato.

{thinking_tag}
Tu respuesta:
""",
    "French": """
{confirmation_vote_explanation}

État actuel du jeu: {game_state}
Joueur à éliminer: {player_to_eliminate}

Êtes-vous d'accord pour éliminer {player_to_eliminate}? Répondez par "D'ACCORD" ou "PAS D'ACCORD".
Vous DEVEZ inclure "D'ACCORD" ou "PAS D'ACCORD" dans votre réponse. Aucun autre format ne sera accepté.

{thinking_tag}
Votre réponse:
""",
    "Korean": """
{confirmation_vote_explanation}

현재 게임 상황: {game_state}
제거될 플레이어: {player_to_eliminate}

{player_to_eliminate}님을 제거하는 데 동의하십니까? "동의" 또는 "반대"로 응답해주십시오.
응답에 반드시 "동의" 또는 "반대"라는 단어를 포함해야 합니다. 다른 형식의 응답은 인정되지 않습니다.

{thinking_tag}
당신의 응답:
""",
}

# Templates for last words prompts
LAST_WORDS_PROMPT_TEMPLATES = {
    "English": """
You are {player_name}, and you have been voted out by the other players.
You have one last chance to speak your mind.
The vote count was: {vote_count_str}
Your role was: {role}

{thinking_tag}
Your last words:
""",
    "Spanish": """
Eres {player_name} y has sido eliminado por los otros jugadores.
Tienes una última oportunidad para decir lo que piensas.
El recuento de votos fue: {vote_count_str}
Tu rol era: {role}

{thinking_tag}
Tus últimas palabras:
""",
    "French": """
Vous êtes {player_name}, et vous avez été éliminé par les autres joueurs.
Vous avez une dernière chance de dire ce que vous pensez.
Le décompte des voix était: {vote_count_str}
Votre rôle était: {role}

{thinking_tag}
Vos derniers mots:
""",
    "Korean": """
당신은 {player_name}님이고, 다른 플레이어들의 투표로 최종 탈락되었습니다.
마지막으로 하고 싶은 말을 할 기회가 주어집니다.
최종 투표 결과: {vote_count_str}
당신의 역할은 다음과 같습니다: {role}

{thinking_tag}
당신의 마지막 한마디:
""",
}


# Templates for critic review prompts
CRITIC_REVIEW_PROMPT_TEMPLATES = {
    "English": """
You are a game critic reviewing a game of Mafia that just concluded.
Game ID: {game_id}
Winning Team: {winner}
Number of Rounds: {round_number}
Language: {language}

Game History (JSON format):
{game_history_json}

Please provide a short, engaging, and insightful review of the game.
Consider the following:
- How did the winning team achieve victory?
- Were there any standout players or moments?
- What strategies were employed?
- Was the game exciting, dull, or predictable?
- Any interesting social dynamics or deceptions?

{thinking_tag}
Your review:
""",
    "Spanish": """
Eres un crítico de juegos que revisa una partida de Mafia que acaba de concluir.
ID del juego: {game_id}
Equipo ganador: {winner}
Número de rondas: {round_number}
Idioma: {language}

Historial del juego (formato JSON):
{game_history_json}

Por favor, proporciona una reseña corta, atractiva y perspicaz del juego.
Considera lo siguiente:
- ¿Cómo logró la victoria el equipo ganador?
- ¿Hubo jugadores o momentos destacados?
- ¿Qué estrategias se emplearon?
- ¿Fue el juego emocionante, aburrido o predecible?
- ¿Alguna dinámica social o engaño interesante?

{thinking_tag}
Tu reseña:
""",
    "French": """
Vous êtes un critique de jeu examinant une partie de Mafia qui vient de se terminer.
ID de la partie: {game_id}
Équipe gagnante: {winner}
Nombre de tours: {round_number}
Langue: {language}

Historique de la partie (format JSON):
{game_history_json}

Veuillez fournir une critique courte, engageante et perspicace de la partie.
Considérez ce qui suit:
- Comment l'équipe gagnante a-t-elle remporté la victoire?
- Y a-t-il eu des joueurs ou des moments marquants?
- Quelles stratégies ont été employées?
- La partie était-elle passionnante, ennuyeuse ou prévisible?
- Des dynamiques sociales ou des tromperies intéressantes?

{thinking_tag}
Votre critique:
""",
    "Korean": """
당신은 방금 종료된 한 판의 마피아 게임을 리뷰하는 게임 평론가입니다.
게임 ID: {game_id}
승리팀: {winner}
총 라운드 수: {round_number}
사용 언어: {language}

게임 전체 기록 (JSON 형식):
{game_history_json}

이 게임에 대해 간결하면서도 흥미롭고, 통찰력 있는 리뷰를 작성해주세요.
다음 사항들을 고려하여 작성해주시면 좋습니다:
- 승리팀은 어떤 과정을 통해 승리했나요? (예: 주요 전략, 결정적인 순간)
- 특별히 기억에 남거나 뛰어난 활약을 보인 플레이어가 있었나요? 있다면 그 이유는 무엇인가요?
- 게임 전반적으로 어떤 주요 전략들이 사용되었고, 그 결과는 어떠했나요?
- 게임의 전반적인 분위기는 어떠했나요? (예: 흥미진진함, 지루함, 예측 가능함 등)
- 플레이어들 간의 흥미로운 심리전이나 속임수, 특별한 관계 변화 등이 관찰되었나요?
- 리뷰 스타일은 자유롭게 작성하되, 독자들이 게임의 재미와 핵심을 느낄 수 있도록 해주세요.

{thinking_tag}
게임 리뷰:
""",
}

# Player names by language (can be expanded)
PLAYER_NAMES = {
    "English": ["Mafia1", "Mafia2", "Villager1", "Villager2", "Doctor1"],
    "Spanish": ["Mafia1", "Mafia2", "Aldeano1", "Aldeano2", "Doctor1"],
    "French": ["Mafia1", "Mafia2", "Villageois1", "Villageois2", "Docteur1"],
    "Korean": ["마피아1", "마피아2", "시민1", "시민2", "의사1"],
}
