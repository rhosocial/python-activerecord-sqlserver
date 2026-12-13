# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/data_type_suggestion.py
"""SQL Server's suggested data types, as a suggestion mixin.

The table lives in :mod:`data_type_suggestions`; this module holds only the
protocol method that reports it. Each call builds a fresh ``dict`` so the
frozen suggestion dataclass never shares a mutable table with the caller or a
later call.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    DataTypeSuggestion,
)


class SQLServerDataTypeSuggestionMixin:
    """SQL Server's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(self) -> DataTypeSuggestion:
        """The declaration each framework-modelled Python type is stored as."""
        from .data_type_suggestions import SQLSERVER_DATA_TYPE_SUGGESTIONS

        return DataTypeSuggestion(table=dict(SQLSERVER_DATA_TYPE_SUGGESTIONS))


__all__ = ["SQLServerDataTypeSuggestionMixin"]
