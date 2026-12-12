# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/alter_table_suggestion.py
"""SQL Server's ALTER TABLE plan.

SQL Server can add, drop and rename a column, create/drop an index, add/drop a
constraint, create/drop a sequence and rename the table.  Comments are SQL
Server extended properties (``MS_Description``), written through
``sys.sp_*extendedproperty``.  DDL joins the transaction on this engine, so a
multi-step chain can claim ``ATOMIC``.  Partition maintenance is a separate API,
so an ALTER request that carries a partition change is refused here.

Every step this module reports carries the expression that executes it, and a
satisfying answer publishes those expressions as its ``statements`` payload.
T-SQL's own mechanisms decide the spelling:

* a column type or nullability change is ``ALTER COLUMN <col> <full type>
  [NULL | NOT NULL]``, the SQL Server-specific ``SQLServerAlterColumn`` action;
* a column or table rename is the ``sp_rename`` procedure
  (``SQLServerRenameObjectStatement``), because T-SQL has no ``RENAME`` clause;
* an index is a standalone ``CREATE INDEX`` / ``DROP INDEX`` statement, not an
  ``ALTER TABLE`` action;
* a column reorder and a table-option change have no in-place expression here,
  so they are refused rather than reported as statement-less steps.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from ....expression.objects import Index, Sequence, Table
from ....suggestion import (
    AlterStep,
    AlterStepRole,
    AlterTableSuggestion,
    ChangePointFallback,
    IndexShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    chain_advisories,
    create_index_statements,
    dialect_transactional_ddl,
    failure_policy,
    suggestion_property_reports,
)
from ..expression.statements.extended_property import SQLServerExtendedPropertyWriteStatement
from ..expression.statements.rename import SQLServerRenameObjectStatement

if TYPE_CHECKING:  # pragma: no cover
    from ....suggestion import AlterTableRequest

__all__ = ["SQLServerAlterTableSuggestionMixin"]


class SQLServerAlterTableSuggestionMixin:
    """Answer SQL Server's in-place ALTER chain, or the route it needs instead."""

    def suggest_alter_table(self, request: "AlterTableRequest") -> AlterTableSuggestion:
        def refused(alternatives: tuple, reason: str) -> AlterTableSuggestion:
            """A statement-less refusal: it names the route the caller can take."""
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=alternatives,
                reason=reason,
            )

        def freeze(value):
            """A comparable form of a declaration value, without rendering SQL.

            Declarations are fresh objects on every comparison, so identity says
            nothing and the default ``repr`` embeds an address.  The comparable
            form is the expression tree's own declared parameters
            (``get_params``), recursing through lists, dicts and enums; a value
            that is not an expression falls back to its instance state so a
            dataclass attribute still compares by content.
            """
            if value is None or isinstance(value, (str, int, float, bool, bytes)):
                return value
            if isinstance(value, Enum):
                return ("enum", type(value).__name__, value.name)
            if isinstance(value, tuple):
                return tuple(freeze(item) for item in value)
            if isinstance(value, (list, set, frozenset)):
                return tuple(sorted((freeze(item) for item in value), key=repr))
            if isinstance(value, dict):
                return tuple(sorted((str(key), freeze(item)) for key, item in value.items()))
            identity = getattr(value, "identity", None)
            if callable(identity):
                try:
                    return ("identity", type(value).__name__, freeze(identity()))
                except Exception:  # pragma: no cover - partial identity node
                    pass
            getter = getattr(value, "get_params", None)
            if callable(getter):
                try:
                    return ("params", type(value).__name__, freeze(getter()))
                except Exception:  # pragma: no cover - undeclared param
                    pass
            state = getattr(value, "__dict__", None)
            if isinstance(state, dict) and state:
                return (
                    type(value).__name__,
                    tuple(sorted((str(key), freeze(item)) for key, item in state.items())),
                )
            slots = getattr(type(value), "__slots__", ())
            if isinstance(slots, str):
                slots = (slots,)
            slot_state = tuple(
                (name, freeze(getattr(value, name))) for name in slots if hasattr(value, name)
            )
            if slot_state:
                return (type(value).__name__, tuple(sorted(slot_state)))
            return ("repr", repr(value))

        def is_nullable(declaration) -> bool:
            """Whether *declaration* allows NULL; SQL's default is nullable."""
            for constraint in getattr(declaration, "constraints", ()) or ():
                branch = getattr(constraint, "branch", None)
                name = type(branch).__name__
                if name == "ColumnNullableConstraint":
                    return True
                if name == "ColumnNotNullConstraint":
                    return False
            return True

        def remainder(declaration) -> tuple:
            """The declaration facts neither type nor nullability covers.

            ``comment`` is excluded because a column comment has its own change
            shape and its own extended-property statement.  The primary-key
            branch is excluded for the same reason: it is dropped and added
            through the request's ``primary_key`` field.  Everything else --
            default, check, unique, foreign key, generated expression,
            identity/storage attributes -- must be unchanged, because
            ``ALTER COLUMN`` cannot respell any of them in place.
            """
            constraints = tuple(
                freeze(constraint)
                for constraint in getattr(declaration, "constraints", ()) or ()
                if type(getattr(constraint, "branch", None)).__name__
                not in (
                    "ColumnNotNullConstraint",
                    "ColumnNullableConstraint",
                    "ColumnPrimaryKeyConstraint",
                )
            )
            return (
                constraints,
                freeze(getattr(declaration, "generated_expression", None)),
                tuple(
                    freeze(attribute) for attribute in getattr(declaration, "attributes", ()) or ()
                ),
                freeze(getattr(declaration, "sparse", None)),
                freeze(getattr(declaration, "rowguidcol", None)),
            )

        def default_value(declaration):
            """The default value a declaration states, if any."""
            for constraint in getattr(declaration, "constraints", ()) or ():
                branch = getattr(constraint, "branch", None)
                if type(branch).__name__ == "ColumnDefaultConstraint":
                    return freeze(getattr(branch, "value", None))
            return None

        def alter_facts(old, new):
            """Classify one ``ALTER`` column change.

            Returns ``(refusal_reason, type_changed, nullability_changed, nullable)``.
            A refusal reason is set when the change carries a fact this backend
            cannot respell in place; the caller then refuses the whole request
            instead of emitting a partial chain.
            """
            from ....expression.statements import ColumnDefinition

            if not isinstance(old, ColumnDefinition) or not isinstance(new, ColumnDefinition):
                return (
                    "the ALTER column change does not carry a column declaration on " "both sides",
                    False,
                    False,
                    True,
                )
            nullable = is_nullable(new)
            if remainder(old) != remainder(new):
                if default_value(old) != default_value(new):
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
                is_nullable(old) != nullable,
                nullable,
            )

        if not isinstance(request.table, Table):
            return refused(
                (ChangePointFallback.SUPPLY_DECLARATION,),
                "ALTER TABLE needs an expression Table reference",
            )
        if request.table_options is not None:
            return refused(
                (ChangePointFallback.OTHER_CLAUSE,),
                "SQL Server table options have no portable ALTER expression",
            )
        if request.partition is not None:
            reason = (
                "SQL Server partition changes are maintenance operations, not "
                "ALTER TABLE column expressions; plan them through the partition API"
            )
            if not self.supports_table_partitioning():
                reason = "this SQL Server edition has no table partitioning"
            return refused((ChangePointFallback.MIGRATION,), reason)

        from ....expression.statements import (
            AddColumnAction,
            AddTableConstraintAction,
            AlterTableStatement,
            ColumnAlterOperation,
            CreateSequenceStatement,
            DropColumnAction,
            DropIndexStatement,
            DropSequenceStatement,
            DropTableConstraintAction,
        )
        from ..expression.operators.alter_column import SQLServerAlterColumn

        table = request.table
        sequence_create = []
        drops = []
        changes = []
        additions = []
        comments = []
        sequence_drop = []
        rename = []

        for sequence in request.sequences:
            target = sequence.new_name or sequence.name
            if sequence.operation is not TableObjectOperation.CREATE:
                sequence_drop.append(
                    AlterStep(
                        AlterStepRole.SEQUENCE_DROP,
                        DropSequenceStatement(self, Sequence(self, sequence.name)),
                        target=sequence.name,
                    )
                )
            if sequence.operation is TableObjectOperation.DROP:
                continue
            statement = None
            if target:
                statement = CreateSequenceStatement(self, Sequence(self, target))
            sequence_create.append(
                AlterStep(AlterStepRole.SEQUENCE_CREATE, statement, target=target)
            )

        for column in request.columns:
            if column.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_COLUMN,
                        AlterTableStatement(self, table, DropColumnAction(self, column.name)),
                        target=column.name,
                    )
                )
            elif column.operation is TableObjectOperation.RENAME:
                changes.append(
                    AlterStep(
                        AlterStepRole.RENAME_COLUMN,
                        SQLServerRenameObjectStatement(
                            self,
                            f"{table.schema_name or 'dbo'}.{table.name}.{column.name}",
                            column.new_name,
                            "COLUMN",
                        ),
                        target=column.new_name,
                    )
                )
            elif column.operation is TableObjectOperation.CREATE:
                statement = None
                if column.new_declaration is not None:
                    statement = AlterTableStatement(
                        self,
                        table,
                        AddColumnAction(self, column.new_declaration),
                    )
                additions.append(AlterStep(AlterStepRole.ADD_COLUMN, statement, target=column.name))
            elif column.operation is TableObjectOperation.REORDER:
                return refused(
                    (ChangePointFallback.REBUILD,),
                    "SQL Server has no ALTER TABLE column-position clause; a reorder "
                    "requires rebuilding the table with the target order",
                )
            elif column.operation is TableObjectOperation.ALTER:
                reason, type_changed, nullability_changed, nullable = alter_facts(
                    column.old_declaration, column.new_declaration
                )
                if reason is not None:
                    return refused((ChangePointFallback.MIGRATION,), reason)
                if not (type_changed or nullability_changed):
                    # The declarations agree on every spellable fact; a change
                    # outside this statement (a comment) owns its own step.
                    continue
                changes.append(
                    AlterStep(
                        AlterStepRole.MODIFY_COLUMN,
                        AlterTableStatement(
                            self,
                            table,
                            SQLServerAlterColumn(
                                self,
                                column.name,
                                operation=ColumnAlterOperation.SET_DATA_TYPE,
                                data_type=column.new_declaration.data_type,
                                nullable=nullability_changed and nullable,
                                not_null=nullability_changed and not nullable,
                            ),
                        ),
                        target=column.name,
                    )
                )
            else:  # pragma: no cover - the enum has no other member
                return refused(
                    (ChangePointFallback.MIGRATION,),
                    f"unknown column operation {column.operation!r}",
                )

        for index in request.indexes:
            if index.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        DropIndexStatement(
                            self,
                            index=Index(self, index.name),
                            table=table,
                        ),
                        target=index.name,
                    )
                )
                continue
            if index.operation in (
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_INDEX,
                        DropIndexStatement(
                            self,
                            index=Index(self, index.name),
                            table=table,
                        ),
                        target=index.name,
                    )
                )
            statement = None
            if index.declaration is not None:
                shape = IndexShape(
                    name=index.declaration.name,
                    declaration=index.declaration,
                )
                built = create_index_statements(self, table, (shape,))
                statement = built[0] if built else None
            additions.append(
                AlterStep(AlterStepRole.ADD_INDEX, statement, target=index.new_name or index.name)
            )

        for constraint in request.constraints:
            target = constraint.name or str(constraint.kind)
            if constraint.operation is TableObjectOperation.DROP:
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_CONSTRAINT,
                        AlterTableStatement(
                            self,
                            table,
                            DropTableConstraintAction(
                                self,
                                constraint_name=constraint.name,
                                constraint=constraint.old_declaration,
                            ),
                        ),
                        target=target,
                    )
                )
                continue
            if constraint.operation in (
                TableObjectOperation.ALTER,
                TableObjectOperation.RENAME,
            ):
                drops.append(
                    AlterStep(
                        AlterStepRole.DROP_CONSTRAINT,
                        AlterTableStatement(
                            self,
                            table,
                            DropTableConstraintAction(
                                self,
                                constraint_name=constraint.name,
                                constraint=constraint.old_declaration,
                            ),
                        ),
                        target=target,
                    )
                )
            statement = None
            if constraint.declaration is not None:
                statement = AlterTableStatement(
                    self, table, AddTableConstraintAction(self, constraint.declaration)
                )
            additions.append(
                AlterStep(
                    AlterStepRole.ADD_CONSTRAINT,
                    statement,
                    target=constraint.new_name or target,
                )
            )

        if request.primary_key is not None:
            primary = request.primary_key
            target = primary.name or str(primary.kind)
            statement = None
            if primary.old_declaration is not None:
                statement = AlterTableStatement(
                    self,
                    table,
                    DropTableConstraintAction(
                        self,
                        constraint_name=primary.name,
                        constraint=primary.old_declaration,
                    ),
                )
            drops.append(AlterStep(AlterStepRole.DROP_CONSTRAINT, statement, target=target))
            statement = None
            if primary.declaration is not None:
                statement = AlterTableStatement(
                    self, table, AddTableConstraintAction(self, primary.declaration)
                )
            additions.append(AlterStep(AlterStepRole.ADD_CONSTRAINT, statement, target=target))

        for comment in request.comments or ():
            target = comment.column or "table"
            operation = (
                "DROP" if comment.clear else ("ADD" if comment.old_text is None else "UPDATE")
            )
            value = None if operation == "DROP" else comment.new_text
            statement = SQLServerExtendedPropertyWriteStatement(
                self,
                operation,
                "MS_Description",
                value=value,
                level0type="SCHEMA",
                level0name=table.schema_name or "dbo",
                level1type="TABLE",
                level1name=table.name,
                level2type="COLUMN" if comment.column else None,
                level2name=comment.column,
            )
            comments.append(AlterStep(AlterStepRole.COMMENT, statement, target=target))

        if request.rename:
            rename.append(
                AlterStep(
                    AlterStepRole.RENAME_TABLE,
                    SQLServerRenameObjectStatement(
                        self,
                        f"{table.schema_name or 'dbo'}.{table.name}",
                        request.rename,
                        "OBJECT",
                    ),
                    target=request.rename,
                )
            )

        steps = tuple(
            sequence_create + drops + changes + additions + comments + sequence_drop + rename
        )
        if not steps:
            return refused(
                (ChangePointFallback.MIGRATION,),
                "the declarations differ outside SQL Server's ALTER TABLE "
                "expressions; no executable step was produced",
            )
        payload = tuple(step.statement for step in steps if step.statement is not None)
        if len(payload) != len(steps):
            return AlterTableSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                reason=(
                    "some planned steps carry no expression payload; supply the "
                    "missing declaration"
                ),
            )
        requires_data = any(
            column.needs_backfill or column.data_change for column in request.columns
        )
        transactional = dialect_transactional_ddl(self)
        honoured = tuple(item.value for item in request.requested)
        return AlterTableSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            steps=steps,
            statements=payload,
            ordered=True,
            failure_policy=failure_policy(transactional, len(steps) or 1),
            advisories=chain_advisories(transactional, len(steps) or 1),
            property_reports=suggestion_property_reports(honoured, honoured),
            requires_data=requires_data,
        )
