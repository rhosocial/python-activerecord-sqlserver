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
        """Return the SQL function catalogue this dialect renders.

        Combines the core expression function factories with the SQL Server
        function factories in ``functions.__all__``. The version lookup stays
        on the function mixin, so the answer and the predicate cannot disagree.
        """
        from rhosocial.activerecord.backend.expression.functions import (
            __all__ as core_functions,
        )
        from rhosocial.activerecord.backend.impl.sqlserver import (
            functions as sqlserver_functions,
        )

        result = {}
        for func_name in core_functions:
            result[func_name] = self._is_sqlserver_function_supported(func_name)

        for func_name in getattr(sqlserver_functions, "__all__", []):
            if func_name not in result:
                result[func_name] = self._is_sqlserver_function_supported(func_name)

        for func_name in self._SQLSERVER_FUNCTION_VERSIONS:
            if func_name not in result:
                result[func_name] = self._is_sqlserver_function_supported(func_name)

        return FunctionSuggestion(result)


__all__ = ["SQLServerFunctionSuggestionMixin"]
