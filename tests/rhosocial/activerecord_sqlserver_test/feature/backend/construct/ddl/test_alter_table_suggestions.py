# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_alter_table_suggestions.py
"""SQL Server's ALTER TABLE suggestion: every satisfying step carries SQL.

The backend answers with a *valued* chain: the columns' type and nullability
changes are the T-SQL ``ALTER COLUMN`` action, a rename is ``sp_rename`` and an
index is a standalone ``CREATE INDEX`` / ``DROP INDEX`` statement.  A change
with no in-place expression (a column reorder, a named default constraint, a
table option) is refused with the route the caller can take instead.

Pure-construction tests: no database connection is required.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnCommentClause,
    ColumnConstraint,
    ColumnDefaultConstraint,
    ColumnDefinition,
    ColumnNotNullConstraint,
    ColumnNullableConstraint,
    IndexDefinition,
)
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.suggestion import (
    AlterStepRole,
    AlterTableRequest,
    ChangePointFallback,
    ColumnChangeShape,
    CommentChangeShape,
    CommentTarget,
    IndexChangeShape,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    TableOptionsChangeShape,
)

from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


@pytest.fixture
def dialect():
    return SQLServerDialect((2019, 0, 0))


def _table(dialect, schema_name="dbo"):
    return Table(dialect, "events", schema_name=schema_name)


def _column(dialect, name, data_type, *, nullable=False, default=None, comment=None):
    branch = (ColumnNullableConstraint if nullable else ColumnNotNullConstraint)(dialect)
    constraints = [ColumnConstraint(dialect, branch=branch)]
    if default is not None:
        constraints.append(
            ColumnConstraint(dialect, branch=ColumnDefaultConstraint(dialect, default))
        )
    return ColumnDefinition(
        dialect,
        name,
        data_type,
        constraints=constraints,
        comment=ColumnCommentClause(dialect, comment) if comment is not None else None,
    )


def _answer(dialect, request):
    return dialect.suggest_alter_table(request)


def _statements(answer):
    return tuple(statement.to_sql()[0] for statement in answer.statements)


def _assert_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.statements
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)


class TestTypeAndNullability:
    def test_type_change_is_an_alter_column_statement(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect)),
                    new_declaration=_column(dialect, "code", VarCharType(dialect, 100)),
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.MODIFY_COLUMN,)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] VARCHAR(100)",
        )

    def test_nullability_change_to_not_null_keeps_the_full_type(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
                    new_declaration=_column(dialect, "code", IntegerType(dialect)),
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] INT NOT NULL",
        )

    def test_nullability_change_to_nullable_spells_null(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect)),
                    new_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] ALTER COLUMN [code] INT NULL",)

    def test_type_and_nullability_change_share_one_statement(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
                    new_declaration=_column(dialect, "code", VarCharType(dialect, 100)),
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] VARCHAR(100) NOT NULL",
        )


class TestRename:
    def test_column_rename_is_sp_rename_on_the_dotted_address(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(ColumnChangeShape("legacy", TableObjectOperation.RENAME, new_name="code"),),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.RENAME_COLUMN,)
        assert answer.steps[0].target == "code"
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events.legacy', N'code', N'COLUMN'",)

    def test_column_rename_defaults_to_the_dbo_schema(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect, schema_name=None),
            columns=(ColumnChangeShape("legacy", TableObjectOperation.RENAME, new_name="code"),),
        )
        answer = _answer(dialect, request)
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events.legacy', N'code', N'COLUMN'",)

    def test_table_rename_is_sp_rename_with_the_object_kind(self, dialect):
        request = AlterTableRequest(table=_table(dialect), rename="events_new")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.RENAME_TABLE,)
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events', N'events_new', N'OBJECT'",)


class TestAddDrop:
    def test_drop_then_add_keeps_the_chain_order(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape("legacy", TableObjectOperation.DROP),
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.CREATE,
                    new_declaration=_column(dialect, "code", IntegerType(dialect)),
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (
            AlterStepRole.DROP_COLUMN,
            AlterStepRole.ADD_COLUMN,
        )
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] DROP COLUMN [legacy]",
            "ALTER TABLE [dbo].[events] ADD [code] INT NOT NULL",
        )

    def test_add_without_a_declaration_is_refused(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(ColumnChangeShape("code", TableObjectOperation.CREATE),),
        )
        answer = _answer(dialect, request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives == (ChangePointFallback.SUPPLY_DECLARATION,)
        assert answer.steps == ()
        assert answer.statements == ()


class TestIndex:
    def test_drop_index_is_a_standalone_statement(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            indexes=(IndexChangeShape("ix_code", TableObjectOperation.DROP),),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.DROP_INDEX,)
        assert _statements(answer) == ("DROP INDEX [ix_code] ON [dbo].[events]",)

    def test_add_index_is_a_standalone_statement(self, dialect):
        declaration = IndexDefinition(dialect, name="ix_code", columns=["code"])
        request = AlterTableRequest(
            table=_table(dialect),
            indexes=(
                IndexChangeShape(
                    "ix_code",
                    TableObjectOperation.CREATE,
                    declaration=declaration,
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.ADD_INDEX,)
        assert _statements(answer) == ("CREATE INDEX [ix_code] ON [dbo].[events] ([code])",)

    def test_redefined_index_drops_before_adding(self, dialect):
        declaration = IndexDefinition(dialect, name="ix_code", columns=["code"])
        request = AlterTableRequest(
            table=_table(dialect),
            indexes=(
                IndexChangeShape(
                    "ix_code",
                    TableObjectOperation.ALTER,
                    declaration=declaration,
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.DROP_INDEX, AlterStepRole.ADD_INDEX)
        assert _statements(answer) == (
            "DROP INDEX [ix_code] ON [dbo].[events]",
            "CREATE INDEX [ix_code] ON [dbo].[events] ([code])",
        )


class TestRefusals:
    def test_reorder_has_no_in_place_expression(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(ColumnChangeShape("code", TableObjectOperation.REORDER),),
        )
        answer = _answer(dialect, request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives == (ChangePointFallback.REBUILD,)
        assert "rebuilding the table" in answer.reason
        assert answer.steps == ()
        assert answer.statements == ()

    def test_default_change_names_the_named_constraint_limit(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect), default="a"),
                    new_declaration=_column(dialect, "code", IntegerType(dialect), default="b"),
                ),
            ),
        )
        answer = _answer(dialect, request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
        assert "named constraint" in answer.reason

    def test_table_options_have_no_expression(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            table_options=TableOptionsChangeShape(changed=("options",)),
        )
        answer = _answer(dialect, request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives == (ChangePointFallback.OTHER_CLAUSE,)

    def test_partition_change_points_at_the_partition_api(self, dialect):
        request = AlterTableRequest(table=_table(dialect), partition=object())
        answer = _answer(dialect, request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.alternatives == (ChangePointFallback.MIGRATION,)
        assert "partition API" in answer.reason

    def test_a_comment_only_column_change_is_not_a_modify_step(self, dialect):
        request = AlterTableRequest(
            table=_table(dialect),
            columns=(
                ColumnChangeShape(
                    "code",
                    TableObjectOperation.ALTER,
                    old_declaration=_column(dialect, "code", IntegerType(dialect)),
                    new_declaration=_column(dialect, "code", IntegerType(dialect), comment="note"),
                ),
            ),
            comments=(
                CommentChangeShape(
                    CommentTarget.COLUMN,
                    TableObjectOperation.ALTER,
                    column="code",
                    new_text="note",
                ),
            ),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert answer.step_roles == (AlterStepRole.COMMENT,)
        assert "sp_addextendedproperty" in _statements(answer)[0]
