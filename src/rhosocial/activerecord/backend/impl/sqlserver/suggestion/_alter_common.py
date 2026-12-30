# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/_alter_common.py
"""Shared helpers for SQL Server's per-operation ALTER suggestion mixins.

Each ALTER intent is its own protocol, request and value; the helpers here only
assemble the answer every operation shares -- the property reports, the failure
policy the dialect's transactional-DDL promise allows, and the refusal shape --
plus the declaration comparison the column operations read.

A refusal is ``refused`` + ``absent``: it carries no steps, names a typed
alternative or fallback and explains itself.  A satisfying answer either carries
an executable step per change (``valued``) or reports that no statement is
needed (``absent``).
"""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from enum import Enum
from typing import Any, Tuple

from ....expression.bases import BaseExpression
from ....expression.objects import SchemaObject, Table
from ....expression.statements import ColumnDefinition
from ....expression.types import DataType
from ....suggestion import (
    ChangePointFallback,
    SuggestionAnswerStatus,
    SuggestionValueState,
    chain_advisories,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)

__all__ = ["SQLServerAlterSuggestionBase"]


class SQLServerAlterSuggestionBase:
    """Create SQL Server's answers for the per-operation ALTER protocols."""

    # -- answer assembly --------------------------------------------------- #

    def _reports(self, request: Any, honoured: Tuple[str, ...] = (), reasons=None):
        """One report per requested property, in request order."""
        requested = tuple(str(item) for item in request.requested)
        return suggestion_property_reports(requested, honoured, reasons)

    def _table(self, request: Any, value_class: type):
        """``(table, None)`` for a real reference, ``(None, refusal)`` otherwise."""
        table = request.table
        if isinstance(table, Table):
            return table, None
        return None, self._refused(
            request,
            value_class,
            "ALTER TABLE needs an expression Table reference",
            fallbacks=(ChangePointFallback.SUPPLY_DECLARATION,),
        )

    def _valued(
        self,
        request: Any,
        value_class: type,
        steps,
        *,
        honoured=None,
        reasons=None,
        requires_data: bool = False,
        rebuild: Any = None,
    ):
        """A satisfying answer whose ordered plan is the statement chain.

        ``honoured`` narrows the reported properties when a default property
        (a column position, say) is not something the chain can honour; every
        requested property still gets a report.
        """
        steps = tuple(steps)
        transactional = dialect_transactional_ddl(self)
        count = len(steps) or 1
        if honoured is None:
            honoured = tuple(str(item) for item in request.requested)
        return value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            failure_policy=failure_policy(transactional, count),
            advisories=chain_advisories(transactional, count),
            property_reports=self._reports(request, tuple(honoured), reasons),
            requires_data=requires_data,
            rebuild=rebuild,
        )

    def _no_action(self, request: Any, value_class: type, reason: str = ""):
        """A satisfying answer with nothing to execute."""
        return value_class(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.ABSENT,
            reason=reason,
            property_reports=self._reports(request, tuple(str(item) for item in request.requested)),
        )

    def _refused(
        self,
        request: Any,
        value_class: type,
        reason: str,
        *,
        alternatives=(),
        fallbacks=(),
    ):
        """An absent refusal that names a typed route and explains itself."""
        if not alternatives and not fallbacks:
            fallbacks = (ChangePointFallback.MIGRATION,)
        return value_class(
            status=SuggestionAnswerStatus.REFUSED,
            state=SuggestionValueState.ABSENT,
            alternatives=tuple(alternatives),
            fallbacks=tuple(fallbacks),
            reason=reason,
            property_reports=self._reports(
                request, (), {str(item): reason for item in request.requested}
            ),
        )

    # -- column declaration comparison ------------------------------------- #

    @staticmethod
    def _freeze(value: Any) -> Any:
        """A comparable form of a declaration value, without formatting SQL.

        Declarations are fresh objects on every comparison, so identity says
        nothing and the default ``repr`` embeds an address.  The comparable form
        is the expression tree's own declared parameters (``get_params``),
        recursing through lists, dicts and enums; a value that is not an
        expression falls back to its instance state so a dataclass attribute
        still compares by content.
        """
        if value is None or isinstance(value, (str, int, float, bool, bytes)):
            return value
        if isinstance(value, Enum):
            return ("enum", type(value).__name__, value.name)
        if isinstance(value, tuple):
            return tuple(SQLServerAlterSuggestionBase._freeze(item) for item in value)
        if isinstance(value, (list, set, frozenset)):
            return tuple(
                sorted(
                    (SQLServerAlterSuggestionBase._freeze(item) for item in value),
                    key=repr,
                )
            )
        if isinstance(value, dict):
            return tuple(
                sorted(
                    (str(key), SQLServerAlterSuggestionBase._freeze(item))
                    for key, item in value.items()
                )
            )
        if isinstance(value, (SchemaObject, DataType)):
            try:
                return (
                    "identity",
                    type(value).__name__,
                    SQLServerAlterSuggestionBase._freeze(value.identity()),
                )
            except Exception:  # pragma: no cover - partial identity node
                pass
        if isinstance(value, BaseExpression):
            try:
                return (
                    "params",
                    type(value).__name__,
                    SQLServerAlterSuggestionBase._freeze(value.get_params()),
                )
            except Exception:  # pragma: no cover - undeclared param
                pass
        if is_dataclass(value) and not isinstance(value, type):
            state = asdict(value)
            if state:
                return (
                    type(value).__name__,
                    tuple(
                        sorted(
                            (str(key), SQLServerAlterSuggestionBase._freeze(item))
                            for key, item in state.items()
                        )
                    ),
                )
        return ("repr", repr(value))

    @staticmethod
    def _nullability(declaration: ColumnDefinition) -> str:
        """The column's nullability spelling: ``"NULL"`` or ``"NOT NULL"``."""
        for constraint in declaration.constraints or ():
            branch = constraint.branch
            name = type(branch).__name__
            if name == "ColumnNullableConstraint":
                return "NULL"
            if name == "ColumnNotNullConstraint":
                return "NOT NULL"
        return "NULL"

    @staticmethod
    def _remainder(declaration: ColumnDefinition) -> tuple:
        """The declaration facts neither type nor nullability covers.

        ``comment`` is excluded because a column comment has its own change
        shape and its own extended-property statement.  The primary-key branch
        is excluded for the same reason: it is dropped and added through the
        primary-key operations.  Everything else -- default, check, unique,
        foreign key, generated expression, identity/storage attributes -- must
        be unchanged, because ``ALTER COLUMN`` cannot respell any of them in
        place.
        """
        from ..expression.column_types.column import SQLServerColumnDefinition

        constraints = tuple(
            SQLServerAlterSuggestionBase._freeze(constraint)
            for constraint in declaration.constraints or ()
            if type(constraint.branch).__name__
            not in (
                "ColumnNotNullConstraint",
                "ColumnNullableConstraint",
                "ColumnPrimaryKeyConstraint",
            )
        )
        sqlserver = declaration if isinstance(declaration, SQLServerColumnDefinition) else None
        return (
            constraints,
            SQLServerAlterSuggestionBase._freeze(declaration.generated_expression),
            tuple(
                SQLServerAlterSuggestionBase._freeze(attribute)
                for attribute in declaration.attributes or ()
            ),
            SQLServerAlterSuggestionBase._freeze(
                sqlserver.sparse if sqlserver is not None else None
            ),
            SQLServerAlterSuggestionBase._freeze(
                sqlserver.rowguidcol if sqlserver is not None else None
            ),
        )

    @staticmethod
    def _default_value(declaration: ColumnDefinition) -> Any:
        """The default value a declaration states, or a local no-default marker."""
        for constraint in declaration.constraints or ():
            branch = constraint.branch
            if type(branch).__name__ == "ColumnDefaultConstraint":
                return branch.value
        return _NO_DEFAULT

    @classmethod
    def _alter_facts(cls, old: Any, new: Any):
        """Classify one ``ALTER COLUMN`` change.

        Returns ``(refusal_reason, type_changed, nullability_changed, nullable)``.
        A refusal reason is set when the change carries a fact this backend
        cannot respell in place; the caller then refuses the request instead of
        emitting a partial chain.
        """
        if not isinstance(old, ColumnDefinition) or not isinstance(new, ColumnDefinition):
            return (
                "the ALTER column change does not carry a column declaration on both sides",
                False,
                False,
                True,
            )
        nullable = cls._nullability(new) == "NULL"
        if cls._remainder(old) != cls._remainder(new):
            if cls._default_value(old) != cls._default_value(new):
                return (
                    "the column default changed: SQL Server stores a default as a "
                    "named constraint, and the declaration carries no constraint "
                    "name to drop",
                    False,
                    False,
                    nullable,
                )
            return (
                f"column {new.name} changes a constraint, generated/identity "
                "expression or storage attribute that SQL Server's ALTER COLUMN "
                "cannot respell in place",
                False,
                False,
                nullable,
            )
        return (
            None,
            old.data_type != new.data_type,
            cls._nullability(old) != cls._nullability(new),
            nullable,
        )


class _NoDefault:
    """Marker for 'the declaration states no default'."""

    def __repr__(self) -> str:  # pragma: no cover - debug aid
        return "<no default>"


_NO_DEFAULT = _NoDefault()
