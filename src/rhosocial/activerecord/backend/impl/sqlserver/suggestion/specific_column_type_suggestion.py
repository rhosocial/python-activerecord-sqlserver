# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_column_type_suggestion.py
"""SQL Server's extra column-class answers, as a suggestion mixin.

SQL Server carries no backend-owned extra column classes: every column class a
field can reach here is one of the framework's own, whose table lives in
:mod:`..mixins.column_type`. This module holds only the protocol method that
states the empty extra answer.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificColumnTypeSuggestion,
)


class SQLServerSpecificColumnTypeSuggestionMixin:
    """The empty half of SQL Server's column-type answer."""

    def suggest_specific_column_types(self) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        return SpecificColumnTypeSuggestion(table={})


__all__ = ["SQLServerSpecificColumnTypeSuggestionMixin"]
