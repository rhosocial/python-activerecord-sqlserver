# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/index_type_suggestion.py
"""SQL Server's index-type catalogue.

SQL Server spells an index's storage organisation as a keyword in front of
``INDEX`` rather than as a ``USING`` clause: ``CREATE [UNIQUE] [CLUSTERED |
NONCLUSTERED | COLUMNSTORE] INDEX``. The names stay engine-open strings (they
are T-SQL words, not a framework vocabulary), but the catalogue is normalised
to upper case and de-duplicated by the shared value class.

The catalogue is not split by index *kind*: XML, spatial and full-text indexes
are separate statements with their own DDL, not access methods of
``CREATE INDEX``, so ``request.kind`` does not narrow this answer yet.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    IndexTypeRequest,
    IndexTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)

#: The storage organisations ``CREATE INDEX`` accepts on SQL Server.
SQLSERVER_INDEX_TYPES = ("CLUSTERED", "NONCLUSTERED", "COLUMNSTORE")



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_INDEX_TYPE_REQUEST = IndexTypeRequest()

class SQLServerIndexTypeSuggestionMixin:
    """SQL Server's answer to "which index access methods does this dialect offer"."""

    def suggest_index_types(
        self, request: IndexTypeRequest = _DEFAULT_INDEX_TYPE_REQUEST
    ) -> IndexTypeSuggestion:
        """List SQL Server's index organisations, or answer one preference.

        A preference the dialect lacks is refused under ``strict`` with the
        catalogue as alternatives; otherwise it is downgraded with an
        ``honoured=False`` report so the caller can see the default stood.
        """
        types = SQLSERVER_INDEX_TYPES
        reports = suggestion_property_reports(
            [property_.value for property_ in request.requested],
            ["types", "using_clause"],
        )
        if request.preferred is None:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                types,
                property_reports=reports,
            )
        preferred = request.preferred.upper()
        if preferred in types:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.VALUED,
                types,
                type=preferred,
                property_reports=reports,
            )
        reason = f"SQL Server has no {preferred} index type"
        if request.strict:
            return IndexTypeSuggestion(
                SuggestionAnswerStatus.REFUSED,
                SuggestionValueState.ABSENT,
                types,
                alternatives=types,
                reason=reason,
                property_reports=suggestion_property_reports(
                    [property_.value for property_ in request.requested],
                    [],
                    {
                        "types": reason,
                        "using_clause": (
                            "no index organisation can be rendered without a type"
                        ),
                    },
                ),
            )
        return IndexTypeSuggestion(
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.ABSENT,
            types,
            reason=f"{preferred} is unavailable; the dialect keeps its default",
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                [],
                {
                    "types": reason,
                    "using_clause": (
                        "no index organisation is rendered for the default"
                    ),
                },
            ),
        )


__all__ = ["SQLSERVER_INDEX_TYPES", "SQLServerIndexTypeSuggestionMixin"]
