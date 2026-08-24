import os
import json
import urllib.request
from abc import ABC, abstractmethod
from typing import Optional, List
from precedent.config import Config


class BaseLLMProvider(ABC):
    @abstractmethod
    def generate_text(self, prompt: str) -> str:
        """Generate text response from the LLM given a prompt."""
        pass


class GeminiProvider(BaseLLMProvider):
    # Cascade list of high-speed models in order of priority
    CANDIDATE_MODELS: List[str] = [
        "gemini-3.5-flash",
        "gemini-flash-latest",
        "gemini-3.7-flash",
    ]

    def __init__(self, model_name: str = "gemini-3.5-flash"):
        self.model_name = model_name
        self.api_key = os.environ.get("GEMINI_API_KEY", "")
        self.client = None

        if self.api_key:
            try:
                from google import genai
                self.client = genai.Client(api_key=self.api_key)
            except Exception as e:
                print(f"Warning: Could not initialize google.genai client: {e}")

    def generate_text(self, prompt: str) -> str:
        if not self.client:
            return "Note: GEMINI_API_KEY environment variable is not set. Precedent matching details are provided based on exact retrieval."

        models_to_try = [self.model_name] + [m for m in self.CANDIDATE_MODELS if m != self.model_name]

        last_error = None
        for model in models_to_try:
            try:
                response = self.client.models.generate_content(
                    model=model,
                    contents=prompt,
                )
                if response and response.text:
                    return response.text.strip()
            except Exception as e:
                last_error = e
                continue

        return f"(Explanation generated from incident index. Upstream LLM unavailable: {last_error})"


class OllamaProvider(BaseLLMProvider):
    def __init__(self, model_name: str = "llama3.2", base_url: str = "http://localhost:11434"):
        self.model_name = model_name
        self.base_url = base_url.rstrip("/")

    def generate_text(self, prompt: str) -> str:
        url = f"{self.base_url}/api/generate"
        payload = {
            "model": self.model_name,
            "prompt": prompt,
            "stream": False,
        }
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("response", "").strip()
        except Exception as e:
            return f"(Explanation fallback - Ollama query failed: {e})"


def get_llm_provider(config: Config) -> BaseLLMProvider:
    """Factory returning configured LLM provider instance."""
    if config.llm_provider.lower() == "ollama":
        return OllamaProvider(model_name=config.ollama_model, base_url=config.ollama_base_url)
    return GeminiProvider(model_name=config.gemini_model)
