# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/specific_data_adapter_suggestion.py
"""SQL Server's extra adapter suggestions: none, stated as an empty answer.

The answer is deliberately empty: every adapter this backend ships is a neutral
or portable type, so there is no SQL Server-exclusive Python value type whose
adapter a caller would have to be told about separately.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SpecificDataAdapterRequest,
    SpecificDataAdapterSuggestion,
    data_adapter_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST = SpecificDataAdapterRequest()

class SQLServerSpecificDataAdapterSuggestionMixin:
    """No backend-owned extra adapter types."""

    def suggest_specific_data_adapters(
        self,
        request: SpecificDataAdapterRequest = _DEFAULT_SPECIFIC_DATA_ADAPTER_REQUEST,
    ) -> SpecificDataAdapterSuggestion:
        """No backend-owned extra adapter types."""
        reports = type_property_reports(request.requested, request.requested)
        return data_adapter_answer({}, request, SpecificDataAdapterSuggestion, reports)


__all__ = ["SQLServerSpecificDataAdapterSuggestionMixin"]
