# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/function_suggestion.py
"""SQL Server's function-catalogue suggestion.

The version table and the support predicate stay on
:class:`~...mixins.function.SQLServerFunctionMixin`; this mixin reads them at
call time and reports which catalogue entries this dialect renders.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    FunctionEntry,
    FunctionRequest,
    FunctionSuggestion,
    TypeSuggestionProperty,
    function_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.state import (
    SuggestionAnswerStatus,
    SuggestionValueState,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_FUNCTION_REQUEST = FunctionRequest()

class SQLServerFunctionSuggestionMixin:
    """SQL Server function support detection, as a suggestion answer."""

    def suggest_functions(
        self, request: FunctionRequest = _DEFAULT_FUNCTION_REQUEST
    ) -> FunctionSuggestion:
        """Return the supported SQL function names this dialect renders.

        The result is the supported set, not a per-name flag table: only names
        whose version predicate answers ``True`` are included. It combines the
        core expression function factories with the SQL Server function
        factories in ``functions.__all__``. The version lookup stays on the
        function mixin, so the answer and the predicate cannot disagree.

        ``entries`` answers every name the request named: a name outside the
        supported set is an ``absent`` entry with a reason, so a version window
        is readable from the answer instead of being inferred from a missing
        string.
        """
        from rhosocial.activerecord.backend.expression.functions import (
            __all__ as core_functions,
        )
        from rhosocial.activerecord.backend.impl.sqlserver import (
            functions as sqlserver_functions,
        )

        supported = set()
        for func_name in core_functions:
            if self._is_sqlserver_function_supported(func_name):
                supported.add(func_name)

        for func_name in sqlserver_functions.__all__:
            if func_name not in supported and self._is_sqlserver_function_supported(func_name):
                supported.add(func_name)

        for func_name in self._SQLSERVER_FUNCTION_VERSIONS:
            if func_name not in supported and self._is_sqlserver_function_supported(func_name):
                supported.add(func_name)

        entries = {}
        missing = []
        for name in request.functions:
            if name in supported:
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.VALUED,
                )
            else:
                missing.append(name)
                entries[name] = FunctionEntry(
                    SuggestionAnswerStatus.SATISFIED,
                    SuggestionValueState.ABSENT,
                    reason="not available at this SQL Server version",
                )

        reasons = {}
        if missing:
            reasons[TypeSuggestionProperty.VERSION_WINDOW] = (
                f"{sorted(missing)!r} are not rendered at this SQL Server version"
            )
        honoured = tuple(
            property_
            for property_ in request.requested
            if property_.value not in {key.value for key in reasons}
        )
        reports = type_property_reports(request.requested, honoured, reasons)
        return function_answer(supported, entries, request, reports)


__all__ = ["SQLServerFunctionSuggestionMixin"]
