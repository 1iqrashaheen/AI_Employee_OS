class DocIntError(Exception):
    """Raised for every expected failure. `status` is the HTTP status the API layers use."""

    def __init__(self, status: int, code: str, message: str):
        self.status, self.code, self.message = status, code, message
        super().__init__(message)
