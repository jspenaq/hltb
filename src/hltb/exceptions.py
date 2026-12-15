class HLTBError(Exception):
    """
    Base exception for all errors raised by the hltb library.

    This allows users to catch any error originating from this library
    with a single `except HLTBError:` block.
    """

    pass


class APIScrapingError(HLTBError):
    """
    Raised when there is an error during the process of scraping
    the HowLongToBeat website for necessary information, such as the API key.

    This typically occurs if the website's frontend structure has changed,
    breaking the scraping logic.
    """


class GameNotFoundError(HLTBError):
    """
    Raised when a specific game cannot be found.

    This is most commonly triggered by `search_by_id` when the server
    returns a 404 Not Found status.
    """

    pass


# You could also add more specific exceptions if needed, for example:

# class RateLimitError(HLTBError):
#     """
#     Raised when HowLongToBeat returns a status code indicating
#     that the client is being rate-limited (e.g., 429 Too Many Requests).
#     """
#     pass

# class AuthenticationError(HLTBError):
#     """
#     Raised for authentication-related errors, should you ever
#     implement features that require a user account.
#     """
#     pass
