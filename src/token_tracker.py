"""
토큰 사용량 추적 모듈
LLM API 호출의 입력/출력 토큰 수를 계산하고 추적합니다.
"""

import re
import csv
import json
from datetime import datetime
from typing import Dict, List, Tuple

# tiktoken import with fallback
try:
    import tiktoken
    TIKTOKEN_AVAILABLE = True
except ImportError:
    TIKTOKEN_AVAILABLE = False
    print("⚠️  install tiktoken for exact token counts: pip install tiktoken")

class TokenTracker:
    """토큰 사용량을 추적하는 클래스"""
    
    def __init__(self, use_tiktoken=True):
        self.player_usage = {}  # player_name -> {"input": int, "output": int, "total": int}
        self.total_usage = {"input": 0, "output": 0, "total": 0}
        self.detailed_logs = []  # 세부 로그 저장
        self.use_tiktoken = use_tiktoken and TIKTOKEN_AVAILABLE
        self._encoders = {}  # 모델별 인코더 캐시
        
        if self.use_tiktoken:
            print("✅ using tiktoken for token counts")
        else:
            print("📏 estimating tokens from character count")
    
    def _get_encoder_for_model(self, model_name: str):
        """모델에 맞는 tiktoken 인코더를 반환합니다."""
        if not self.use_tiktoken:
            return None
            
        # 모델명에서 실제 모델 이름 추출
        clean_model = model_name.replace("openai/", "").replace("anthropic/", "")
        
        # 이미 캐시된 인코더가 있으면 반환
        if clean_model in self._encoders:
            return self._encoders[clean_model]
        
        try:
            # 모델별 인코딩 방식 매핑
            model_encoding_map = {
                "gpt-3.5-turbo": "cl100k_base",
                "gpt-4": "cl100k_base", 
                "gpt-4o": "o200k_base",
                "gpt-4o-mini": "o200k_base",
                "gpt-4-turbo": "cl100k_base",
                "gpt-4.1-nano-2025-04-14": "o200k_base",  # 새로운 GPT 모델 추가
                "gpt-4.1-nano": "o200k_base",
                "gpt-4.1": "o200k_base",
                "gpt-4-nano": "o200k_base", 
                "text-davinci-003": "p50k_base",
            }
            
            # 정확한 모델명이 있으면 해당 인코딩 사용
            if clean_model in model_encoding_map:
                encoding_name = model_encoding_map[clean_model]
                encoder = tiktoken.get_encoding(encoding_name)
            else:
                # 모델명으로 직접 인코더 가져오기 시도
                try:
                    encoder = tiktoken.encoding_for_model(clean_model)
                except KeyError:
                    # 새로운 GPT 모델들의 패턴 매칭
                    if "gpt-4" in clean_model.lower():
                        encoder = tiktoken.get_encoding("o200k_base")
                        print(f"✅ {clean_model} treated as GPT-4 family, using o200k_base")
                    else:
                        # 기본값으로 cl100k_base 사용 (GPT-3.5/GPT-4 기본)
                        encoder = tiktoken.get_encoding("cl100k_base")
                        print(f"⚠️  {clean_model} unknown model, using cl100k_base")
            
            # 캐시에 저장
            self._encoders[clean_model] = encoder
            return encoder
            
        except Exception as e:
            print(f"❌ tiktoken encoder failed ({clean_model}): {e}")
            return None
        
    def estimate_tokens(self, text: str, language: str = "Korean", model_name: str = "gpt-3.5-turbo") -> int:
        """
        텍스트의 토큰 수를 추정합니다.
        
        Args:
            text (str): 분석할 텍스트
            language (str): 텍스트 언어 ("Korean", "English" 등)
            model_name (str): 사용할 모델 이름 (tiktoken용)
            
        Returns:
            int: 추정 토큰 수
        """
        if not text:
            return 0
            
        text = text.strip()
        
        # tiktoken을 사용한 정확한 계산
        if self.use_tiktoken:
            encoder = self._get_encoder_for_model(model_name)
            if encoder:
                try:
                    tokens = encoder.encode(text)
                    return len(tokens)
                except Exception as e:
                    print(f"⚠️  tiktoken count failed, using fallback: {e}")
        
        # Fallback: 기존 문자 수 기반 추정
        char_count = len(text)
        
        # 언어별 토큰 추정 비율
        if language == "Korean":
            # 한국어: 약 1.5-2 글자당 1 토큰
            estimated_tokens = int(char_count / 1.7)
        elif language == "English":
            # 영어: 약 4 글자당 1 토큰
            estimated_tokens = int(char_count / 4)
        else:
            # 기본값: 한국어 기준
            estimated_tokens = int(char_count / 1.7)
            
        # 최소 1 토큰
        return max(1, estimated_tokens)
        
    def add_usage(self, player_name: str, input_text: str, output_text: str, language: str = "Korean", phase: str = "", round_number: int = 0, model_name: str = "gpt-3.5-turbo"):
        """
        플레이어의 토큰 사용량을 추가합니다.
        
        Args:
            player_name (str): 플레이어 이름
            input_text (str): 입력 텍스트 (프롬프트)
            output_text (str): 출력 텍스트 (응답)
            language (str): 언어
            phase (str): 게임 단계 (night, day, etc.)
            round_number (int): 라운드 번호
            model_name (str): 사용된 모델 이름
        """
        input_tokens = self.estimate_tokens(input_text, language, model_name)
        output_tokens = self.estimate_tokens(output_text, language, model_name)
        total_tokens = input_tokens + output_tokens
        
        # 플레이어별 사용량 추가
        if player_name not in self.player_usage:
            self.player_usage[player_name] = {"input": 0, "output": 0, "total": 0}
            
        self.player_usage[player_name]["input"] += input_tokens
        self.player_usage[player_name]["output"] += output_tokens
        self.player_usage[player_name]["total"] += total_tokens
        
        # 전체 사용량 추가
        self.total_usage["input"] += input_tokens
        self.total_usage["output"] += output_tokens
        self.total_usage["total"] += total_tokens
        
        # 세부 로그 저장
        log_entry = {
            "timestamp": datetime.now().isoformat(),
            "player_name": player_name,
            "round_number": round_number,
            "phase": phase,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens,
            "input_chars": len(input_text),
            "output_chars": len(output_text),
            "language": language,
            "model_name": model_name,
            "tiktoken_used": self.use_tiktoken
        }
        self.detailed_logs.append(log_entry)
        
        return {
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "total_tokens": total_tokens
        }
        
    def get_player_usage(self, player_name: str) -> Dict[str, int]:
        """플레이어의 토큰 사용량을 반환합니다."""
        return self.player_usage.get(player_name, {"input": 0, "output": 0, "total": 0})
        
    def get_total_usage(self) -> Dict[str, int]:
        """전체 토큰 사용량을 반환합니다."""
        return self.total_usage.copy()
    
    def get_usage_by_phase(self) -> Dict[str, Dict[str, int]]:
        """단계별 토큰 사용량을 반환합니다."""
        phase_usage = {}
        for log in self.detailed_logs:
            phase = log.get("phase", "unknown")
            if phase not in phase_usage:
                phase_usage[phase] = {"input": 0, "output": 0, "total": 0}
            
            phase_usage[phase]["input"] += log["input_tokens"]
            phase_usage[phase]["output"] += log["output_tokens"]
            phase_usage[phase]["total"] += log["total_tokens"]
        
        return phase_usage
    
    def get_usage_by_round(self) -> Dict[int, Dict[str, int]]:
        """라운드별 토큰 사용량을 반환합니다."""
        round_usage = {}
        for log in self.detailed_logs:
            round_num = log.get("round_number", 0)
            if round_num not in round_usage:
                round_usage[round_num] = {"input": 0, "output": 0, "total": 0}
            
            round_usage[round_num]["input"] += log["input_tokens"]
            round_usage[round_num]["output"] += log["output_tokens"]
            round_usage[round_num]["total"] += log["total_tokens"]
        
        return round_usage
        
    def get_usage_summary(self) -> str:
        """토큰 사용량 요약을 문자열로 반환합니다."""
        summary = "📊 Token usage\n"
        summary += "=" * 50 + "\n"
        
        # 플레이어별 사용량
        for player_name, usage in self.player_usage.items():
            summary += f"🎭 {player_name}:\n"
            summary += f"  input: {usage['input']:,} tokens\n"
            summary += f"  output: {usage['output']:,} tokens\n"
            summary += f"  total: {usage['total']:,} tokens\n"
            summary += "-" * 30 + "\n"
        
        # 단계별 사용량
        phase_usage = self.get_usage_by_phase()
        if phase_usage:
            summary += "📈 By phase:\n"
            for phase, usage in phase_usage.items():
                summary += f"  {phase}: {usage['total']:,} tokens (input: {usage['input']:,}, output: {usage['output']:,})\n"
            summary += "-" * 30 + "\n"
        
        # 라운드별 사용량
        round_usage = self.get_usage_by_round()
        if len(round_usage) > 1:
            summary += "🔄 By round:\n"
            for round_num in sorted(round_usage.keys()):
                if round_num > 0:  # 0라운드 제외
                    usage = round_usage[round_num]
                    summary += f"  round {round_num}: {usage['total']:,} tokens (input: {usage['input']:,}, output: {usage['output']:,})\n"
            summary += "-" * 30 + "\n"
            
        # 전체 사용량
        summary += f"🎮 Whole game:\n"
        summary += f"  input: {self.total_usage['input']:,} tokens\n"
        summary += f"  output: {self.total_usage['output']:,} tokens\n"
        summary += f"  total: {self.total_usage['total']:,} tokens\n"
        summary += f"  API calls: {len(self.detailed_logs)}\n"
        summary += "=" * 50
        
        return summary
        
    def estimate_cost(self, model_name: str = "gpt-3.5-turbo") -> Dict[str, float]:
        """
        대략적인 비용을 추정합니다.
        
        Args:
            model_name (str): 모델 이름
            
        Returns:
            Dict[str, float]: 비용 정보
        """
        # GPT-3.5-turbo 기준 가격 (1000 토큰당 USD)
        prices = {
            "gpt-3.5-turbo": {"input": 0.0015, "output": 0.002},
            "gpt-4": {"input": 0.03, "output": 0.06},
            "gpt-4o": {"input": 0.005, "output": 0.015},
            "gpt-4o-mini": {"input": 0.00015, "output": 0.0006}
        }
        
        model_key = model_name.replace("openai/", "")
        if model_key not in prices:
            model_key = "gpt-3.5-turbo"  # 기본값
            
        price_info = prices[model_key]
        
        input_cost = (self.total_usage["input"] / 1000) * price_info["input"]
        output_cost = (self.total_usage["output"] / 1000) * price_info["output"]
        total_cost = input_cost + output_cost
        
        return {
            "input_cost": input_cost,
            "output_cost": output_cost,
            "total_cost": total_cost,
            "currency": "USD",
            "model": model_key
        }
        
    def get_cost_summary(self, model_name: str = "gpt-3.5-turbo") -> str:
        """비용 요약을 문자열로 반환합니다."""
        cost_info = self.estimate_cost(model_name)
        
        summary = f"💰 Estimated cost ({cost_info['model']})\n"
        summary += "=" * 40 + "\n"
        summary += f"input cost: ${cost_info['input_cost']:.4f}\n"
        summary += f"output cost: ${cost_info['output_cost']:.4f}\n"
        summary += f"total cost: ${cost_info['total_cost']:.4f}\n"
        summary += f"average per call: ${cost_info['total_cost']/max(1,len(self.detailed_logs)):.4f}\n"
        summary += "=" * 40
        
        return summary
    
    def export_to_csv(self, filename: str = None) -> str:
        """사용량 데이터를 CSV 파일로 내보냅니다."""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"token_usage_{timestamp}.csv"
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ["timestamp", "player_name", "round_number", "phase", 
                         "input_tokens", "output_tokens", "total_tokens", 
                         "input_chars", "output_chars", "language", "model_name", "tiktoken_used"]
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for log in self.detailed_logs:
                writer.writerow(log)
        
        return filename
    
    def export_summary_to_json(self, filename: str = None) -> str:
        """요약 데이터를 JSON 파일로 내보냅니다."""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"token_summary_{timestamp}.json"
        
        summary_data = {
            "total_usage": self.total_usage,
            "player_usage": self.player_usage,
            "phase_usage": self.get_usage_by_phase(),
            "round_usage": self.get_usage_by_round(),
            "api_calls": len(self.detailed_logs),
            "export_timestamp": datetime.now().isoformat()
        }
        
        with open(filename, 'w', encoding='utf-8') as jsonfile:
            json.dump(summary_data, jsonfile, indent=2, ensure_ascii=False)
        
        return filename
    
    def export_to_json(self, filename: str = None) -> str:
        """모든 사용량 데이터를 JSON 파일로 내보냅니다."""
        if filename is None:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"token_usage_{timestamp}.json"
        
        export_data = {
            "total_usage": self.total_usage,
            "player_usage": self.player_usage,
            "phase_usage": self.get_usage_by_phase(),
            "round_usage": self.get_usage_by_round(),
            "detailed_logs": self.detailed_logs,
            "api_calls": len(self.detailed_logs),
            "export_timestamp": datetime.now().isoformat()
        }
        
        with open(filename, 'w', encoding='utf-8') as jsonfile:
            json.dump(export_data, jsonfile, indent=2, ensure_ascii=False)
        
        return filename 