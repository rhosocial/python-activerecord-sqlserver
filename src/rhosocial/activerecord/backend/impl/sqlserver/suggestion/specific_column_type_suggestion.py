# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_column_type_suggestion.py
"""SQL Server's extra column-class answers, as a suggestion mixin.

SQL Server carries no backend-owned extra column classes: every column class a
field can reach here is one of the framework's own, whose table lives in
:mod:`..mixins.column_type`. This module holds only the protocol method that
states the empty extra answer.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificColumnTypeRequest,
    SpecificColumnTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST = SpecificColumnTypeRequest()

class SQLServerSpecificColumnTypeSuggestionMixin:
    """The empty half of SQL Server's column-type answer."""

    def suggest_specific_column_types(
        self,
        request: SpecificColumnTypeRequest = _DEFAULT_SPECIFIC_COLUMN_TYPE_REQUEST,
    ) -> SpecificColumnTypeSuggestion:
        """No backend-owned specific column types."""
        reports = type_property_reports(request.requested, request.requested)
        return SpecificColumnTypeSuggestion.from_table({}, request, reports)


__all__ = ["SQLServerSpecificColumnTypeSuggestionMixin"]
