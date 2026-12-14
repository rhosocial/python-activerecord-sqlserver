# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/column_type_suggestion.py
"""SQL Server's answer to "which column class does this Python type mean here".

This module owns the **column** half of the ColumnTypeSuggestionSupport
protocol (the storage half is :meth:`SQLServerDialect.suggest_data_types`), and
it answers a different question from that one. A column class says what a value
can *do*; how it is stored is the DDL layer's separate decision, and neither
reads the other. The answer table itself stays in
:mod:`..mixins.column_type` next to the prose that explains every entry.

Every call returns a fresh table: the values are the classes in that table,
and a caller mutating the answer cannot corrupt what the next lookup reads.
Every framework-committed key is answered with a class, so no entry of this
table is a refusal.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    ColumnTypeEntry,
    ColumnTypeRequest,
    ColumnTypeSuggestion,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)

from .specific_column_type_suggestion import SQLServerSpecificColumnTypeSuggestionMixin

__all__ = ["SQLServerColumnTypeSuggestionMixin"]



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_COLUMN_TYPE_REQUEST = ColumnTypeRequest()

class SQLServerColumnTypeSuggestionMixin(SQLServerSpecificColumnTypeSuggestionMixin):
    """SQL Server's full, framework-committed column-type table.

    Composed into :class:`~...dialect.SQLServerDialect`, so its
    :meth:`suggest_column_types` is the one a model layer reaches. Core
    declares only the suggestion protocol and supplies no table of its own:
    an entry a dialect does not answer fails at resolution time, by name,
    rather than being filled in with a guess about a server core has never
    seen.

    The table is a class attribute because it does not vary by version: the
    measured 2019 / 2022 / 2025 sweep gives the same answer on all three. The
    empty extra table is answered by
    :class:`~...suggestion.specific_column_type_suggestion.SQLServerSpecificColumnTypeSuggestionMixin`,
    which this class inherits so the old composed mixin keeps both methods.
    """

    def suggest_column_types(
        self, request: ColumnTypeRequest = _DEFAULT_COLUMN_TYPE_REQUEST
    ) -> ColumnTypeSuggestion:
        """The column class each common Python type means on SQL Server.

        A fresh copy per call, so a caller mutating the answer cannot corrupt
        what the next lookup reads. Every framework-committed entry is answered
        with a class: SQL Server's storage substitutions (JSON documents in
        ``NVARCHAR(MAX)``, spans as counts, no native array) still carry the
        operations, so this table has no last-resort ``None``. Every
        framework-committed entry, including ``AwareDatetime`` and
        ``IPAddress``, is answered here.
        """
        from ..mixins.column_type import SQLSERVER_COLUMN_TYPES

        entries = {
            python_type: ColumnTypeEntry.valued(column_class)
            for python_type, column_class in SQLSERVER_COLUMN_TYPES.items()
        }
        reports = type_property_reports(request.requested, request.requested)
        return ColumnTypeSuggestion.from_table(entries, request, reports)
