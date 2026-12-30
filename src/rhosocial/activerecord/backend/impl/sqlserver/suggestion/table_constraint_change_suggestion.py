# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/table_constraint_change_suggestion.py
"""SQL Server's table-constraint-change suggestion.

T-SQL's disk-based ``ALTER TABLE`` grammar carries both halves of a constraint
change: ``ADD { <table_constraint> }`` and ``DROP [CONSTRAINT] constraint_name``
(Microsoft Learn, ``ALTER TABLE (Transact-SQL)``). Neither is edition- or
version-gated, so the backend can return a real chain: one
``AlterTableStatement`` per action, old constraints dropped before new ones are
added so a changed definition can reuse its name.

The core freezes a declared constraint to ``("params", ...)`` pairs. That
projection carries the constraint's ``name`` but not the branch *class*: a
UNIQUE and a PRIMARY KEY both reduce to ``{"columns": ...}``. A DROP needs only
the name, which the projection does carry. An ADD needs a real
``TableConstraint`` node; the enriched request carries the live declarations, so
the backend reuses the one whose branch names the kind instead of guessing one
from the frozen projection. Only UNIQUE / PRIMARY KEY / FOREIGN KEY / CHECK are
spellable in T-SQL: an unknown branch, SQL Server's refused constraint traits
(``DEFERRABLE`` / ``INITIALLY`` / ``ENFORCED`` / ``NOT VALID``), or a request
with only a frozen projection is refused. A request with no actual difference
between its two sides answers ``satisfied/absent`` (no action required).
"""

from __future__ import annotations

from ....expression.objects import Table
from ....expression.statements.ddl_alter import (
    AddTableConstraintAction,
    AlterTableStatement,
    DropTableConstraintAction,
)
from ....expression.statements.ddl_table import (
    ConstraintValidation,
    TableCheckConstraint,
    TableConstraint,
    TableForeignKeyConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from ....suggestion import (
    ChangePointFallback,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableConstraintChangeRequest,
    TableConstraintChangeSuggestion,
)
from ....suggestion.definitions.change_plan import change_point_reports
from ._change_common import fingerprint, live_by_name, named_values

__all__ = ["SQLServerTableConstraintChangeSuggestionMixin"]

_ALTERNATIVES = (ChangePointFallback.REBUILD,)
_ALTERNATIVE_PROSE = (
    "The remaining route is a rebuild: rebuild the table with the desired " "constraints."
)


def _refuse(
    request: TableConstraintChangeRequest, reason: str
) -> TableConstraintChangeSuggestion:
    """Refuse with the requested properties reported as unhonoured."""
    full_reason = f"{reason} {_ALTERNATIVE_PROSE}"
    return TableConstraintChangeSuggestion(
        SuggestionAnswerStatus.REFUSED,
        SuggestionValueState.ABSENT,
        alternatives=_ALTERNATIVES,
        reason=full_reason,
        property_reports=change_point_reports(
            request.requested,
            (),
            {property_: reason for property_ in request.requested},
        ),
    )


def _spellable_constraint(constraint: TableConstraint) -> bool:
    """Whether ``ALTER TABLE ... ADD CONSTRAINT`` can spell this live node.

    The accepted kinds are the four T-SQL table constraints, each of which
    the SQL Server dialect formats through its ``DDLColumnMixin``. ``EXCLUDE``
    and any unknown branch have no spelling, so they are refused rather than
    formatted into SQL the server rejects. The SQL-standard traits are refused
    by this dialect's formatter (Msg 102/156 on 2019); saying ``False`` here
    keeps the chain renderable, instead of returning actions that fail at
    ``to_sql()`` time.
    """
    branch = constraint.branch
    if not isinstance(
        branch,
        (
            TablePrimaryKeyConstraint,
            TableUniqueConstraint,
            TableCheckConstraint,
            TableForeignKeyConstraint,
        ),
    ):
        return False
    if (
        constraint.deferrable
        or constraint.not_deferrable
        or constraint.initially_deferred
        or constraint.initially_immediate
        or constraint.enforced
        or constraint.not_enforced
    ):
        return False
    if constraint.validation is ConstraintValidation.NOVALIDATE:
        return False
    return True



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_TABLE_CONSTRAINT_CHANGE_REQUEST = TableConstraintChangeRequest()

class SQLServerTableConstraintChangeSuggestionMixin:
    """Suggest one ALTER TABLE statement per changed table constraint."""

    def suggest_table_constraint_change(
        self,
        request: TableConstraintChangeRequest = _DEFAULT_TABLE_CONSTRAINT_CHANGE_REQUEST,
    ) -> TableConstraintChangeSuggestion:
        """Drop the removed constraints, then add the live new ones, one per statement."""
        old = named_values(request.old_constraints)
        new = named_values(request.new_constraints)
        if old is None or new is None:
            return _refuse(
                request,
                "Every changed constraint must be named so ALTER TABLE can add "
                "or drop it; this request carries a declaration without a usable name.",
            )
        old_live = live_by_name(request.old_constraint_declarations, TableConstraint)
        new_live = live_by_name(request.new_constraint_declarations, TableConstraint)
        removed = [
            name
            for name, value in old.items()
            if name not in new
            or fingerprint(name, value, old_live) != fingerprint(name, new[name], new_live)
        ]
        added = [
            name
            for name, value in new.items()
            if name not in old
            or fingerprint(name, value, new_live) != fingerprint(name, old[name], old_live)
        ]
        if not removed and not added:
            return TableConstraintChangeSuggestion(
                SuggestionAnswerStatus.SATISFIED,
                SuggestionValueState.ABSENT,
                reason="no constraint changed",
                property_reports=change_point_reports(
                    request.requested, request.requested
                ),
            )

        table_name = request.table_name
        if not isinstance(table_name, str) or not table_name.strip():
            return _refuse(
                request,
                "ALTER TABLE ... ADD/DROP CONSTRAINT needs a table name, and this "
                "request carries none.",
            )

        replacements = {}
        for name in added:
            constraint = new_live.get(name)
            if constraint is None and isinstance(new[name], TableConstraint):
                # A caller may pass the live node directly in new_constraints.
                constraint = new[name]
            if constraint is None or not _spellable_constraint(constraint):
                return _refuse(
                    request,
                    "SQL Server can add only a named UNIQUE / PRIMARY KEY / "
                    "FOREIGN KEY / CHECK constraint; this declaration names a "
                    "kind or a trait T-SQL has no spelling for.",
                )
            replacements[name] = constraint

        table = Table(self, table_name)
        actions = [DropTableConstraintAction(self, name) for name in removed]
        actions.extend(AddTableConstraintAction(self, replacements[name]) for name in added)
        statements = tuple(AlterTableStatement(self, table, action) for action in actions)
        return TableConstraintChangeSuggestion(
            SuggestionAnswerStatus.SATISFIED,
            SuggestionValueState.VALUED,
            operations=statements,
            property_reports=change_point_reports(request.requested, request.requested),
        )
