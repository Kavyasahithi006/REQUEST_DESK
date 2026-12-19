from app.tools.models import ToolErrorCode


class ToolCallError(RuntimeError):
    def __init__(self, code: ToolErrorCode, message: str) -> None:
        super().__init__(message)
        self.code = code


class ToolTimeoutError(ToolCallError):
    def __init__(self, message: str = "Tool call timed out") -> None:
        super().__init__(ToolErrorCode.TIMEOUT, message)


class ToolTransientError(ToolCallError):
    def __init__(self, message: str = "Transient tool failure") -> None:
        super().__init__(ToolErrorCode.TRANSIENT, message)


class ToolPermanentError(ToolCallError):
    def __init__(self, message: str = "Permanent tool failure") -> None:
        super().__init__(ToolErrorCode.PERMANENT, message)
