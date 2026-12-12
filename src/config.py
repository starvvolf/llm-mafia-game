"""
Configuration settings for the LLM Mafia Game Competition.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv(override=True)  # .env 값이 실행 환경에 남은 옛 값보다 우선

# 실험 배치가 판마다 설정을 바꿀 때: MAFIA_OVERRIDES='{"USE_OUR_LLM_NPC":"false"}' 처럼 JSON으로 넘기면 .env보다 우선
import json as _json
try:
    os.environ.update({k: str(v) for k, v in _json.loads(os.getenv("MAFIA_OVERRIDES", "{}") or "{}").items()})
except ValueError:
    pass

# 로컬 모델 사용 설정
USE_LOCAL_OLLAMA = os.getenv("USE_LOCAL_OLLAMA", "false").lower() == "true"

# OpenRouter API settings (백업용)
# OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "your_openrouter_api_key_here")
# OPENROUTER_API_URL = "https://openrouter.ai/api/v1/chat/completions"

# OpenAI API settings (백업용)
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "your_openai_api_key_here")

# Firebase settings
FIREBASE_CREDENTIALS_PATH = (
    "firebase_credentials.json"  # Path to your Firebase credentials file
)

# Game settings

CLAUDE_3_5_SONNET = "anthropic/claude-3-5-sonnet-20241022"

# 로컬 Ollama 모델들 (추천)
LOCAL_MODELS = [
    "exaone3.5:2.4b",     # 2.4GB RAM - 매우 빠르고 한국어 특화
    "mistral:7b",         # 7GB RAM - 빠르고 효율적 (느림)
    "llama3.2:8b",        # 8GB RAM - 빠르고 균형잡힌 성능
    "deepseek-r1:8b",     # 최신 DeepSeek R1 8B - 추론 능력 뛰어남 (느림)
    "qwen2.5:7b",         # 7GB RAM - 코딩과 수학에 강함
    "llama3.1:8b",        # 8GB RAM - 최신 Llama 모델
]

# 고성능 모델들 (32GB RAM 권장)
HIGH_PERFORMANCE_MODELS = [
    "exaone3.5:2.4b",                  # 빠르고 한국어 특화된 2.4B 모델
    "mistral:7b",                      # 빠르고 효율적인 7B 모델
    "deepseek-r1:8b",                  # 최신 DeepSeek R1 8B
    "llama3.1:70b-instruct-q4_0",     # 양자화된 70B 모델
    "qwen2.5:14b",                     # 14B 모델
    "llama3.2:8b",                     # 8B 모델
]

# 사용할 모델 설정
if USE_LOCAL_OLLAMA:
    # 로컬 모델 사용 - EXAONE3.5:2.4B로 통일 (매우 빠른 속도 + 한국어)
    MODELS = [
        "exaone3.5:2.4b",
        "exaone3.5:2.4b", 
        "exaone3.5:2.4b",
        "exaone3.5:2.4b",
    ]
    
    FREE_MODELS = LOCAL_MODELS
else:
    # 클라우드 모델: .env의 OPENAI_MODEL로 바꿀 수 있음 (기본 gpt-4o-mini)
    _cloud_model = "openai/" + os.getenv("OPENAI_MODEL", "gpt-4o-mini").replace("openai/", "")
    MODELS = [_cloud_model] * 4
    FREE_MODELS = [_cloud_model] * 4

# Game configuration
NUM_GAMES = int(os.getenv("NUM_GAMES", 1))  # Number of games to simulate
PLAYERS_PER_GAME = int(
    os.getenv("PLAYERS_PER_GAME", 5)  # Number of players in each game, 기본값을 4에서 5로 변경
)  # Number of players in each game
MAFIA_COUNT = int(os.getenv("MAFIA_COUNT", 1))  # Number of Mafia players, 플레이어 수에 맞춰 조정 (예: 1)
DOCTOR_COUNT = int(os.getenv("DOCTOR_COUNT", 1))  # Number of Doctor players
POLICE_COUNT = int(os.getenv("POLICE_COUNT", 1))  # Number of Police players
# Villagers will be: PLAYERS_PER_GAME - MAFIA_COUNT - DOCTOR_COUNT - POLICE_COUNT

# Game type
GAME_TYPE = "Classic Mafia"  # Type of Mafia game to run

# Language setting
LANGUAGE = os.getenv(
    "GAME_LANGUAGE", "Korean"
)  # Language for game prompts and interactions (supported: English, Spanish, French, Korean)

# Maximum number of rounds before declaring a draw
MAX_ROUNDS = int(os.getenv("MAX_ROUNDS", 20))

# Number of discussion rounds per day phase
DISCUSSION_ROUNDS = int(os.getenv("DISCUSSION_ROUNDS", 3))

# Timeout for API calls (in seconds)
API_TIMEOUT = int(os.getenv("API_TIMEOUT", 60))

# Maximum output tokens for LLM responses
MAX_OUTPUT_TOKENS = int(os.getenv("MAX_OUTPUT_TOKENS", 400))

# Model-specific configurations
MODEL_CONFIGS = {
    # "deepseek/deepseek-r1": {
    #     "timeout": 90,  # Longer timeout for DeepSeek-R1
    # },
    # "deepseek/deepseek-r1:free": {
    #     "timeout": 90,
    # },
    # "deepseek/deepseek-r1-distill-llama-70b": {
    #     "timeout": 90,
    # },
    # "deepseek/deepseek-r1-distill-llama-70b:free": {
    #     "timeout": 90,
    # },
    # "deepseek/deepseek-chat": {
    #     "timeout": 60,
    # },
    "openai/gpt-4o": {
        "timeout": 60, # Default timeout, adjust if needed
    },
    "openai/gpt-4o-mini": {
        "timeout": 60, # Default timeout, adjust if needed
    }
}

# Random seed for reproducibility (set to None for random behavior)
RANDOM_SEED = os.getenv("RANDOM_SEED")
if RANDOM_SEED is not None:
    RANDOM_SEED = int(RANDOM_SEED)

UNIQUE_MODELS = os.getenv("UNIQUE_MODELS", "false") == "true" # 기본값을 true에서 false로 변경

# OurLLMNPC 설정
USE_OUR_LLM_NPC = os.getenv("USE_OUR_LLM_NPC", "false").lower() == "true"

# OurLLMNPC를 사용할 플레이어 인덱스 (0부터 시작, -1은 모든 플레이어)
# 예: [0, 2] = 첫 번째와 세 번째 플레이어만 OurLLMNPC 사용
# 예: [-1] = 모든 플레이어 OurLLMNPC 사용
OUR_LLM_NPC_PLAYERS = [int(x) for x in os.getenv("OUR_LLM_NPC_PLAYERS", "0").split(",") if x.strip()]

# 테스트용 설정: 첫 번째 플레이어만 OurLLMNPC 사용
if not OUR_LLM_NPC_PLAYERS:
    OUR_LLM_NPC_PLAYERS = [0]  # 기본값: 첫 번째 플레이어만

# 직접 만든 NPC 자리를 판마다 무작위로 (true면 OUR_LLM_NPC_PLAYERS 무시, 한 명)
OUR_LLM_NPC_RANDOM = os.getenv("OUR_LLM_NPC_RANDOM", "true").lower() == "true"
# 직접 만든 NPC가 맡을 역할을 고정 (예: Mafia). 비우면 무작위
OUR_LLM_NPC_ROLE = os.getenv("OUR_LLM_NPC_ROLE", "").strip()
