# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/substitute_type_suggestion.py
"""SQL Server's substitute answers for core concepts it cannot format.

``binary`` / ``varbinary``, ``interval``, ``array``, ``enum``, ``jsonb``,
``timetz`` and ``uuid`` each name a class this server does store. The keys stay
disjoint from the formatted concepts because a type that is formatted needs no
substitute; the reasoning for every entry is carried on
:meth:`suggest_substitute_types`.
"""

from rhosocial.activerecord.backend.suggestion.definitions import (
    SubstituteTypeEntry,
    SubstituteTypeRequest,
    SubstituteTypeSuggestion,
    substitute_type_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_SUBSTITUTE_TYPE_REQUEST = SubstituteTypeRequest()

class SQLServerSubstituteTypeSuggestionMixin:
    """Concepts SQL Server cannot spell, and what it stores instead (D9)."""

    def suggest_substitute_types(
        self, request: SubstituteTypeRequest = _DEFAULT_SUBSTITUTE_TYPE_REQUEST
    ) -> SubstituteTypeSuggestion:
        """Concepts SQL Server cannot spell, and what it stores instead (D9).

        Returns a mapping ``{<generic name>: SubstituteTypeEntry}`` for every
        core type this dialect does **not** format.  Keys are disjoint from the
        framework-modelled types this dialect formats, and every entry is valued
        with a class this dialect really formats -- a suggestion the backend
        cannot produce would trade a clear "unsupported" for a worse one, one
        whose advice does not work.

        ``binary`` / ``varbinary``
            SQL Server's byte storage is ``VARBINARY``: ``VARBINARY(n)`` up to
            8000 bytes, ``VARBINARY(MAX)`` up to 2 GB, and the deprecated
            ``IMAGE``.  The framework models three byte concepts and only one of
            them has a T-SQL word of its own, so both the fixed- and
            variable-length concepts name the unbounded one -- which is what
            ``BlobType`` formats.  A length on such a column is a fact about the
            column, not about a type.

        ``interval``
            SQL Server has no interval type.  What it has is ``DATEDIFF``, which
            returns a **count of a datepart** and ``DATEADD``, which accepts one
            -- so a duration here is an integer count of a chosen unit, and the
            unit has to be decided by the caller because the type does not
            record it.  64 bits because ``DATEDIFF_BIG`` does.

        ``array``
            SQL Server has no array type, and the alternative it does support is
            JSON: an element type is reached through ``OPENJSON`` rather than a
            subscript, which is what the rest of this dialect already suggests.

        ``enum``
            SQL Server has no enum.  The value is stored as text and constrained
            by a ``CHECK``, so the nearest type this dialect formats is a string
            column.

        ``jsonb``
            ``jsonb`` is PostgreSQL's *binary* JSON type, and the distinction is
            the whole point of having it.  SQL Server has no such split: a JSON
            value is text in an ``NVARCHAR(MAX)`` column that ``OPENJSON`` parses
            on demand, so ``jsonb`` here is exactly ``json``.

        ``timetz``
            SQL Server has no time-with-offset type -- ``TIME`` carries no offset
            at all, and ``DATETIMEOFFSET`` is a *datetime*.  The time-of-day part
            is therefore what is stored, and an offset needs a column of its own.

        ``uuid``
            SQL Server **does** have the type, under another name:
            ``UNIQUEIDENTIFIER``, which is this backend's own class.  It is named
            here rather than formatted under the core ``uuid`` name because T-SQL
            writes ``UNIQUEIDENTIFIER`` and the dispatch key has to be a word
            this backend can produce.

        Note what is *not* here: ``xml`` and ``timestamptz``.  Both are
        formatted, because SQL Server has native types for them (``XML`` and
        ``DATETIMEOFFSET``) -- substituting text or a zoneless datetime for a
        concept the engine implements would be the wrong answer.
        """
        from rhosocial.activerecord.backend.expression.types import (
            BigIntType,
            BlobType,
            JsonType,
            TimeType,
            VarCharType,
        )
        from ..expression.types.types import SQLServerUniqueIdentifierType

        classes = {
            "binary": BlobType,
            "varbinary": BlobType,
            "interval": BigIntType,
            "array": JsonType,
            "enum": VarCharType,
            "jsonb": JsonType,
            "timetz": TimeType,
            "uuid": SQLServerUniqueIdentifierType,
        }
        mapping = {
            concept: SubstituteTypeEntry.for_concept(concept, substitute)
            for concept, substitute in classes.items()
        }
        reports = type_property_reports(request.requested, request.requested)
        return substitute_type_answer(mapping, request, reports)


__all__ = ["SQLServerSubstituteTypeSuggestionMixin"]
