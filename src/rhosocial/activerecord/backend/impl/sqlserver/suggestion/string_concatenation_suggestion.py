# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/string_concatenation_suggestion.py
"""SQL Server's string-concatenation spelling suggestion."""

from rhosocial.activerecord.backend.suggestion.definitions.string_concatenation import (
    StringConcatenationRequest,
    StringConcatenationSuggestion,
    concatenation_answer,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_STRING_CONCATENATION_REQUEST = StringConcatenationRequest()

class SQLServerStringConcatenationSuggestionMixin:
    """Answer core's ``StringConcatenationSuggestionSupport`` protocol.

    SQL Server reads ``||`` as logical OR, so ``CONCAT`` is the only spelling
    that always means concatenation. The spelling stays on
    :class:`~...mixins.protocol_support.SQLServerProtocolSupportMixin` as
    ``STRING_CONCATENATION``; this mixin only reports it.
    """

    def suggest_string_concatenation(
        self, request: StringConcatenationRequest = _DEFAULT_STRING_CONCATENATION_REQUEST
    ) -> StringConcatenationSuggestion:
        """Name the mechanism this dialect concatenates with.

        A caller asking for the operator is refused under ``strict`` (with
        ``CONCAT`` as the alternative) and downgraded with an ``honoured=False``
        report otherwise: ``||`` is logical OR here, never concatenation.
        """
        return concatenation_answer(
            self.STRING_CONCATENATION, request, type(self).__name__
        )


__all__ = ["SQLServerStringConcatenationSuggestionMixin"]
