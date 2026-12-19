from app.config import Settings
from app.providers.base import ModelProvider, ModelResult


class MissingProviderKeyError(RuntimeError):
    pass


class AnthropicAdapter(ModelProvider):
    def __init__(self, api_key: str, model: str) -> None:
        try:
            import anthropic
        except ImportError as exc:
            raise RuntimeError("Install Anthropic support with: uv sync --extra anthropic") from exc
        self.model = model
        self.client = anthropic.Anthropic(api_key=api_key)

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
            timeout=timeout_seconds,
        )
        text = "".join(
            block.text for block in response.content
            if hasattr(block, "text")
        )
        usage = response.usage
        return ModelResult(
            text=text,
            provider="anthropic",
            model=self.model,
            input_tokens=getattr(usage, "input_tokens", 0),
            output_tokens=getattr(usage, "output_tokens", 0),
        )


class GeminiAdapter(ModelProvider):
    def __init__(self, api_key: str, model: str) -> None:
        try:
            from google import genai
        except ImportError as exc:
            raise RuntimeError("Install Gemini support with: uv sync --extra gemini") from exc
        self.model = model
        self.client = genai.Client(api_key=api_key)

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
                       config={
                "http_options": {"timeout": int(timeout_seconds * 1000)},
                "response_mime_type": "application/json",
            },
        )
        usage = getattr(response, "usage_metadata", None)
        return ModelResult(
            text=response.text or "",
            provider="gemini",
            model=self.model,
            input_tokens=getattr(usage, "prompt_token_count", 0),
            output_tokens=getattr(usage, "candidates_token_count", 0),
        )


class GroqAdapter(ModelProvider):
    def __init__(self, api_key: str, model: str) -> None:
        try:
            from groq import Groq
        except ImportError as exc:
            raise RuntimeError("Install Groq support with: uv sync --extra groq") from exc
        self.model = model
        self.client = Groq(api_key=api_key)

    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        response = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            timeout=timeout_seconds,
        )
        usage = response.usage
        return ModelResult(
            text=response.choices[0].message.content or "",
            provider="groq",
            model=self.model,
            input_tokens=getattr(usage, "prompt_tokens", 0),
            output_tokens=getattr(usage, "completion_tokens", 0),
        )


def create_provider(settings: Settings, provider_name: str) -> ModelProvider:
    if provider_name == "anthropic":
        if settings.anthropic_api_key is None:
            raise MissingProviderKeyError("ANTHROPIC_API_KEY is required for Anthropic")
        return AnthropicAdapter(
            settings.anthropic_api_key.get_secret_value(),
            settings.anthropic_model,
        )
    if provider_name == "gemini":
        if settings.google_api_key is None:
            raise MissingProviderKeyError("GOOGLE_API_KEY is required for Gemini")
        return GeminiAdapter(settings.google_api_key.get_secret_value(), settings.gemini_model)
    if provider_name == "groq":
        if settings.groq_api_key is None:
            raise MissingProviderKeyError("GROQ_API_KEY is required for Groq")
        return GroqAdapter(settings.groq_api_key.get_secret_value(), settings.groq_model)
    raise ValueError(f"Unsupported provider: {provider_name}")
