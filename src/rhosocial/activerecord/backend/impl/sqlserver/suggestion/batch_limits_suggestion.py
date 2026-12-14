# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/batch_limits_suggestion.py
"""SQL Server's static batch dimensions.

The engine's documented ceiling is 2100 parameters per statement; a request
that exceeds what the server counts is refused with error 8003, "The incoming
request has too many parameters. The server supports a maximum of 2100
parameters." That is the engine fact, but it is not the ceiling a caller of
this backend reaches: the ODBC driver that carries a parameterised statement
wraps it in a remote procedure call of its own, and that call reserves three
parameter slots. The framework therefore sends at most 2097 markers -- a probe
against SQL Server 2025 through ODBC Driver 18 accepted 2097 and refused 2098
with the same 8003 error; the legacy ``SQL Server`` driver behaves the same.

The suggestion answers the usable ceiling, not the documented engine limit: a
batch sized at 2100 would be sent and fail. The two numbers differ by exactly
the three slots the driver's RPC reserves.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    BatchLimitProperty,
    BatchLimitStrategy,
    BatchLimitsRequest,
    BatchLimitsSuggestion,
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.property import (
    suggestion_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_BATCH_LIMITS_REQUEST = BatchLimitsRequest()

class SQLServerBatchLimitsSuggestionMixin:
    """Answer the bound-parameter budget one T-SQL statement can carry."""

    #: The engine's documented ceiling minus the ODBC RPC's three slots.
    MAX_PARAMETERS = 2097

    def suggest_batch_limits(
        self, request: BatchLimitsRequest = _DEFAULT_BATCH_LIMITS_REQUEST
    ) -> BatchLimitsSuggestion:
        """Report the parameter ceiling the framework can actually send.

        The engine says 2100, but the ODBC RPC reserves three of those slots
        for itself, leaving 2097 markers for the statement. A planned
        statement over that budget is refused here -- with the shrink
        strategy as its alternative -- rather than raising later at
        execution.
        """
        max_parameters = self.MAX_PARAMETERS
        exceeds = (
            request.row_count is not None
            and request.parameters_per_row > 0
            and request.row_count * request.parameters_per_row > max_parameters
        )
        if exceeds:
            reason = (
                f"{request.row_count} rows at {request.parameters_per_row} "
                f"parameters each exceed the {max_parameters} markers one "
                "T-SQL statement can carry through the ODBC driver"
            )
            return BatchLimitsSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(BatchLimitStrategy.SMALLER_BATCH,),
                reason=reason,
                property_reports=suggestion_property_reports(
                    [property_.value for property_ in request.requested],
                    [],
                    {property_.value: reason for property_ in request.requested},
                ),
            )

        rows_per_statement = None
        if request.parameters_per_row > 0:
            rows_per_statement = max_parameters // request.parameters_per_row
            if request.row_count is not None:
                rows_per_statement = min(rows_per_statement, request.row_count)
        elif request.row_count is not None:
            rows_per_statement = request.row_count

        honoured = []
        reasons = {}
        for property_ in request.requested:
            if property_ is BatchLimitProperty.MAX_PARAMETERS:
                honoured.append(property_.value)
            elif property_ is BatchLimitProperty.ROWS_PER_STATEMENT:
                if rows_per_statement is not None:
                    honoured.append(property_.value)
                else:
                    reasons[property_.value] = "no planned row count was given"
            elif property_ is BatchLimitProperty.MAX_ROWS:
                reasons[property_.value] = (
                    "SQL Server states no separate row limit; the parameter "
                    "budget is the limit"
                )
            elif property_ is BatchLimitProperty.MAX_SQL_LENGTH:
                reasons[property_.value] = (
                    "SQL Server states no static SQL-text length"
                )
            else:  # DEFAULT_ROWS
                reasons[property_.value] = "SQL Server suggests no default batch size"
        return BatchLimitsSuggestion(
            max_parameters=max_parameters,
            rows_per_statement=rows_per_statement,
            property_reports=suggestion_property_reports(
                [property_.value for property_ in request.requested], honoured, reasons
            ),
        )


__all__ = ["SQLServerBatchLimitsSuggestionMixin"]
