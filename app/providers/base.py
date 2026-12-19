from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelResult:
    text: str
    provider: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0


class ModelProvider(ABC):
    @abstractmethod
    def generate(self, prompt: str, timeout_seconds: float) -> ModelResult:
        raise NotImplementedError
