# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/function.py
from ..suggestion.function_suggestion import SQLServerFunctionSuggestionMixin


class SQLServerFunctionMixin(SQLServerFunctionSuggestionMixin):
    """SQL Server function support detection.

    The catalogue answer lives on
    :class:`~...suggestion.function_suggestion.SQLServerFunctionSuggestionMixin`;
    the version predicate it reads stays here.
    """

    def _is_sqlserver_function_supported(self, func_name: str) -> bool:
        """Check if a SQL Server-specific function is supported based on version."""
        version_range = self._SQLSERVER_FUNCTION_VERSIONS.get(func_name)
        if version_range is None:
            return True

        min_version = version_range[0]
        max_version = version_range[1]

        version = self.version_or_none
        if version is None:
            # A capability nobody has confirmed is not claimed.
            return False

        if min_version is not None and version < min_version:
            return False

        if max_version is not None and version > max_version:
            return False

        return True
