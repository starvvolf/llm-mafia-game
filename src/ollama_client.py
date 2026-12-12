"""
Ollama API client for the LLM Mafia Game Competition.
This module handles all interactions with the local Ollama API.
"""

import json
import requests
import config
import time
from logger import GameLogger

# Create a logger instance for model-specific issues
model_logger = GameLogger(log_to_file=True)

# Ollama API settings
OLLAMA_API_URL = "http://localhost:11434/api/chat"

def get_llm_response(model_name, prompt):
    """
    Get a response from an LLM model using local Ollama API.

    Args:
        model_name (str): The name of the LLM model to use (e.g., "llama3.2:8b").
        prompt (str): The prompt to send to the model.

    Returns:
        str: The response from the model.
    """
    # Get model-specific configuration if available
    model_config_params = config.MODEL_CONFIGS.get(model_name, {})
    timeout = model_config_params.get("timeout", config.API_TIMEOUT)

    # Remove any provider prefix (e.g., "ollama/")
    if "/" in model_name:
        api_model_name = model_name.split("/", 1)[1]
    else:
        api_model_name = model_name

    try:
        # Prepare the request data for Ollama
        data = {
            "model": api_model_name,
            "messages": [{"role": "user", "content": prompt}],
            "stream": False,
            "options": {
                "num_predict": config.MAX_OUTPUT_TOKENS,
                "temperature": 0.7,
            }
        }

        # Make the request to Ollama
        response = requests.post(
            OLLAMA_API_URL,
            json=data,
            timeout=timeout,
            headers={"Content-Type": "application/json"}
        )

        if response.status_code == 200:
            response_data = response.json()
            return response_data.get("message", {}).get("content", "")
        else:
            error_message = f"Ollama API returned status {response.status_code}: {response.text}"
            print(f"Error getting response from {model_name}: {error_message}")
            model_logger.log_model_issue(
                model_name=api_model_name, 
                issue_type="API_ERROR", 
                details=error_message
            )
            return "ERROR: Could not get response"

    except requests.exceptions.ConnectionError:
        error_message = "Could not connect to Ollama. Make sure Ollama is running with 'ollama serve'"
        print(f"Error getting response from {model_name}: {error_message}")
        model_logger.log_model_issue(
            model_name=api_model_name, 
            issue_type="CONNECTION_ERROR", 
            details=error_message
        )
        return "ERROR: Could not get response"
    
    except Exception as e:
        error_message = f"{type(e).__name__} - {e}"
        full_error_details = f"Error getting response from {model_name} (API model: {api_model_name}): {error_message}"
        print(full_error_details)
        model_logger.log_model_issue(
            model_name=api_model_name, 
            issue_type="API_ERROR", 
            details=error_message
        )
        return "ERROR: Could not get response"

def check_ollama_status():
    """
    Check if Ollama is running and accessible.
    
    Returns:
        bool: True if Ollama is running, False otherwise.
    """
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=5)
        return response.status_code == 200
    except:
        return False

def list_available_models():
    """
    Get a list of available models from Ollama.
    
    Returns:
        list: List of available model names.
    """
    try:
        response = requests.get("http://localhost:11434/api/tags", timeout=10)
        if response.status_code == 200:
            data = response.json()
            return [model["name"] for model in data.get("models", [])]
        else:
            return []
    except:
        return [] 