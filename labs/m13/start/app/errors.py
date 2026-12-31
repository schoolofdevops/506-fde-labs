"""One error type for the whole app. The code is one of the names the project agreed on."""


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(f"{code}: {message}")  # the text any interface shows: the page, the REST routes, an MCP client
        self.status, self.code, self.message = status, code, message
