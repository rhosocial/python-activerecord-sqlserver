# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/string_concatenation_suggestion.py
"""SQL Server's string-concatenation spelling suggestion."""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ConcatenationFunctionSuggestion,
)


class SQLServerStringConcatenationSuggestionMixin:
    """Answer core's ``StringConcatenationSuggestionSupport`` protocol.

    SQL Server reads ``||`` as logical OR, so ``CONCAT`` is the only spelling
    that always means concatenation. The spelling stays on
    :class:`~...mixins.protocol_support.SQLServerProtocolSupportMixin` as
    ``STRING_CONCATENATION``; this mixin only reports it.
    """

    def suggest_concatenation_function(self) -> ConcatenationFunctionSuggestion:
        """Core reads the concatenation spelling from this suggestion protocol."""
        return ConcatenationFunctionSuggestion(function=self.STRING_CONCATENATION)


__all__ = ["SQLServerStringConcatenationSuggestionMixin"]
