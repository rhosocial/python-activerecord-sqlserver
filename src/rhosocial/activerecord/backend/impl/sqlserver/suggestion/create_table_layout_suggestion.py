# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/create_table_layout_suggestion.py
"""SQLServerCreateTableLayoutSuggestionMixin -- SQL Server's CREATE TABLE layout.

SQL Server formats neither inline indexes nor inline comments in ``CREATE TABLE``;
the core capability probes therefore stay at their ``False`` defaults here, and
the layout is always "split". The two flags are read from the dialect instead of
being hardcoded so the answer cannot drift from the switches that gate formatting.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    CreateTableLayoutProperty,
    CreateTableLayoutRequest,
    CreateTableLayoutStrategy,
    CreateTableLayoutSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_CREATE_TABLE_LAYOUT_REQUEST = CreateTableLayoutRequest()

class SQLServerCreateTableLayoutSuggestionMixin:
    """Report the CREATE TABLE layout SQL Server formats: no inlining."""

    def suggest_create_table_layout(
        self, request: CreateTableLayoutRequest = _DEFAULT_CREATE_TABLE_LAYOUT_REQUEST
    ) -> CreateTableLayoutSuggestion:
        """Answer the layout from the dialect's inline-index/comment probes."""
        inline_index = self.supports_inline_index()
        inline_comment = self.supports_table_comment()
        single = inline_index and inline_comment
        honoured = []
        reasons = {}
        if not request.has_indexes or inline_index:
            honoured.append(CreateTableLayoutProperty.INLINE_INDEX.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_INDEX.value] = (
                "SQL Server cannot inline indexes into CREATE TABLE"
            )
        if not request.has_comments or inline_comment:
            honoured.append(CreateTableLayoutProperty.INLINE_COMMENT.value)
        else:
            reasons[CreateTableLayoutProperty.INLINE_COMMENT.value] = (
                "SQL Server cannot inline table comments into CREATE TABLE"
            )
        return CreateTableLayoutSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=(
                CreateTableLayoutStrategy.SINGLE
                if single
                else CreateTableLayoutStrategy.SPLIT
            ),
            inline_index=inline_index,
            inline_comment=inline_comment,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested],
                honoured,
                reasons,
            ),
        )


__all__ = ["SQLServerCreateTableLayoutSuggestionMixin"]
