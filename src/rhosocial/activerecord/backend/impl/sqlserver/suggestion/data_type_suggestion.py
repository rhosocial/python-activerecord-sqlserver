# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/data_type_suggestion.py
"""SQL Server's suggested data types, as a suggestion mixin.

The table lives in :mod:`data_type_suggestions`; this module holds only the
protocol method that reports it. Each call creates a fresh ``dict`` so the
frozen suggestion dataclass never shares a mutable table with the caller or a
later call.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    DataTypeEntry,
    DataTypeRequest,
    DataTypeSuggestion,
    data_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_TYPE_REQUEST = DataTypeRequest()

class SQLServerDataTypeSuggestionMixin:
    """SQL Server's answer to "what declaration does a bare field get here"."""

    def suggest_data_types(
        self, request: DataTypeRequest = _DEFAULT_DATA_TYPE_REQUEST
    ) -> DataTypeSuggestion:
        """The declaration each framework-modelled Python type is stored as."""
        from .data_type_suggestions import SQLSERVER_DATA_TYPE_SUGGESTIONS

        entries = {
            python_type: DataTypeEntry.valued(data_type)
            for python_type, data_type in SQLSERVER_DATA_TYPE_SUGGESTIONS.items()
            if data_type is not None
        }
        reports = type_property_reports(request.requested, request.requested)
        return data_type_answer(entries, request, DataTypeSuggestion, reports)


__all__ = ["SQLServerDataTypeSuggestionMixin"]
