class JyOnlineError(Exception):
    """Base error for the standalone JianYing online search extension."""


class CookieRequiredError(JyOnlineError):
    """Raised when a request likely needs a user-supplied cookie."""


class ApiResponseError(JyOnlineError):
    """Raised when the remote API returns an unexpected response."""

