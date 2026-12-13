# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/batch_limits_suggestion.py
"""SQL Server's static batch dimensions.

The engine's documented ceiling is 2100 parameters per statement; a request
that exceeds what the server counts is refused with error 8003, "The incoming
request has too many parameters. The server supports a maximum of 2100
parameters." That is the engine fact, but it is not the ceiling a caller of
this backend reaches: the ODBC driver that carries a parameterised statement
wraps it in a remote procedure call of its own, and that call reserves three
parameter slots. The framework therefore sends at most 2097 markers -- a probe
against SQL Server 2025 through ODBC Driver 18 accepted 2097 and refused 2098
with the same 8003 error; the legacy ``SQL Server`` driver behaves the same.

The suggestion answers the usable ceiling, not the documented engine limit: a
batch sized at 2100 would be sent and fail. The two numbers differ by exactly
the three slots the driver's RPC reserves.
"""

from ....suggestion import BatchLimitsSuggestion


class SQLServerBatchLimitsSuggestionMixin:
    """Answer the bound-parameter budget one T-SQL statement can carry."""

    def suggest_batch_limits(self) -> BatchLimitsSuggestion:
        """Report the parameter ceiling the framework can actually send.

        The engine says 2100, but the ODBC RPC reserves three of those slots
        for itself, leaving 2097 markers for the statement.
        """
        return BatchLimitsSuggestion(max_parameters=2097)


__all__ = ["SQLServerBatchLimitsSuggestionMixin"]
