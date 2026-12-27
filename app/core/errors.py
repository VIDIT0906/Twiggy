class DomainError(Exception):
    """A rule violation that is safe to show to the user or the agent."""

    def __init__(self, code: str, message: str, status: int = 409, **details):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details

    def to_dict(self) -> dict:
        return {"error": self.code, "message": self.message, **self.details}
