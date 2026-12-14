# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_data_type_suggestion.py
"""SQL Server's extra data-type answers, as a suggestion mixin.

SQL Server carries no backend-owned specific data types: the DDL layer answers
only the framework's modelled Python types. This module holds just the protocol
method that states the empty half of the answer.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataTypeRequest,
    SpecificDataTypeSuggestion,
    data_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_TYPE_REQUEST = SpecificDataTypeRequest()

class SQLServerSpecificDataTypeSuggestionMixin:
    """Storage declarations for SQL Server's own value classes: none."""

    def suggest_specific_data_types(
        self, request: SpecificDataTypeRequest = _DEFAULT_SPECIFIC_DATA_TYPE_REQUEST
    ) -> SpecificDataTypeSuggestion:
        """No backend-owned specific data types."""
        reports = type_property_reports(request.requested, request.requested)
        return data_type_answer({}, request, SpecificDataTypeSuggestion, reports)


__all__ = ["SQLServerSpecificDataTypeSuggestionMixin"]
