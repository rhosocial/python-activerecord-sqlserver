# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_data_adapter_suggestion.py
"""SQL Server's extra adapter suggestions: none, stated as an empty answer.

The answer is deliberately empty: every adapter this backend ships is a neutral
or portable type, so there is no SQL Server-exclusive Python value type whose
adapter a caller would have to be told about separately.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataAdapterSuggestion,
)


class SQLServerSpecificDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_specific_data_adapters(self) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        return SpecificDataAdapterSuggestion(table={})


__all__ = ["SQLServerSpecificDataAdapterSuggestionMixin"]
