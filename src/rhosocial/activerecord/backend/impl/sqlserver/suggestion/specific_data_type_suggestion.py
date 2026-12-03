# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_data_type_suggestion.py
"""SQL Server's extra data-type answers, as a suggestion mixin.

SQL Server carries no backend-owned specific data types: the DDL layer answers
only the framework's modelled Python types. This module holds just the protocol
method that states the empty half of the answer.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataTypeSuggestion,
)


class SQLServerSpecificDataTypeSuggestionMixin:
    """Storage declarations for SQL Server's own value classes: none."""

    def suggest_specific_data_types(self) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types."""
        return SpecificDataTypeSuggestion(table={})


__all__ = ["SQLServerSpecificDataTypeSuggestionMixin"]
