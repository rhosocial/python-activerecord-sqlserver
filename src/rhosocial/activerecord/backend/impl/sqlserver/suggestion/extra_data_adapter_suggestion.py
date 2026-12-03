# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/extra_data_adapter_suggestion.py
"""SQL Server's extra adapter suggestions: none, stated as an empty answer.

The answer is deliberately empty: every adapter this backend ships is a neutral
or portable type, so there is no SQL Server-exclusive Python value type whose
adapter a caller would have to be told about separately.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ExtraDataAdapterSuggestion,
)


class SQLServerExtraDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_extra_data_adapters(self) -> ExtraDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return ExtraDataAdapterSuggestion(table={})


__all__ = ["SQLServerExtraDataAdapterSuggestionMixin"]
