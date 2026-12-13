# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/function_suggestion.py
"""SQL Server's function-catalogue suggestion.

The version table and the support predicate stay on
:class:`~...mixins.function.SQLServerFunctionMixin`; this mixin reads them at
call time and reports which catalogue entries this dialect renders.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    FunctionSuggestion,
)


class SQLServerFunctionSuggestionMixin:
    """SQL Server function support detection, as a suggestion answer."""

    def suggest_functions(self) -> FunctionSuggestion:
        """Return the supported SQL function names this dialect renders.

        The result is the supported set, not a per-name flag table: only names
        whose version predicate answers ``True`` are included. It combines the
        core expression function factories with the SQL Server function
        factories in ``functions.__all__``. The version lookup stays on the
        function mixin, so the answer and the predicate cannot disagree.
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

        for func_name in getattr(sqlserver_functions, "__all__", []):
            if func_name not in supported and self._is_sqlserver_function_supported(func_name):
                supported.add(func_name)

        for func_name in self._SQLSERVER_FUNCTION_VERSIONS:
            if func_name not in supported and self._is_sqlserver_function_supported(func_name):
                supported.add(func_name)

        return FunctionSuggestion(frozenset(supported), state="actions")


__all__ = ["SQLServerFunctionSuggestionMixin"]
