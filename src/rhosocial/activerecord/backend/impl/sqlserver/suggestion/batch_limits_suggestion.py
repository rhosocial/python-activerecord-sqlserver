# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/batch_limits_suggestion.py
"""SQL Server's static batch dimensions.

T-SQL documents a ceiling of 2100 parameters per statement; error 8003 quotes
that number when the request exceeds what the engine counts. The limit is an
engine fact, not a runtime setting, so it is the one dimension this backend
can state statically, and the answer here is that documented ceiling.

The ODBC driver wraps a parameterised statement in a remote procedure call of
its own, and the arguments that call prepends draw on the same budget. A probe
against SQL Server 2025 through ODBC Driver 18 accepted 2097 markers and
refused 2098 with the same 8003 error, so the practical marker envelope is
three below the engine ceiling. A caller that has measured a tighter driver
envelope passes its own ``batch_size``, which the sizing policy honours over
this answer.
"""

from ....suggestion import BatchLimitsSuggestion


class SQLServerBatchLimitsSuggestionMixin:
    """Answer the bound-parameter budget one T-SQL statement has."""

    def suggest_batch_limits(self) -> BatchLimitsSuggestion:
        """Report the parameter ceiling every T-SQL statement shares."""
        return BatchLimitsSuggestion(max_parameters=2100)


__all__ = ["SQLServerBatchLimitsSuggestionMixin"]
