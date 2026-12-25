class GitGenError(Exception):
    """사용자에게 보여 줄 오류. 원인과 다음에 할 일을 함께 담는다."""

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.hint = hint
