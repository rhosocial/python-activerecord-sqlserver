# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_alter_table_suggestions.py
"""SQL Server's per-operation ALTER TABLE suggestions: every satisfying step carries SQL.

Each ALTER intent is its own request/value pair.  The backend answers with a
*valued* chain where T-SQL has an expression: the columns' type and nullability
changes are the ``ALTER COLUMN`` action, a rename is ``sp_rename``, an index is a
standalone ``CREATE INDEX`` / ``DROP INDEX`` statement and a constraint is
``ADD`` / ``DROP CONSTRAINT``.  A change with no in-place expression (a column
reorder, a named default constraint, a table option, a partition change) is
refused with the route the caller can take instead.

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
    TableConstraint,
    TablePrimaryKeyConstraint,
    TableUniqueConstraint,
)
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.suggestion import (
    AlterAddColumnRequest,
    AlterAddColumnSuggestion,
    AlterAddConstraintRequest,
    AlterAddConstraintSuggestion,
    AlterAddIndexRequest,
    AlterAddIndexSuggestion,
    AlterAddPrimaryKeyRequest,
    AlterAddPrimaryKeySuggestion,
    AlterAlterSequenceRequest,
    AlterAlterSequenceSuggestion,
    AlterCommentRequest,
    AlterCommentSuggestion,
    AlterCreateSequenceRequest,
    AlterCreateSequenceSuggestion,
    AlterDropColumnRequest,
    AlterDropColumnSuggestion,
    AlterDropConstraintRequest,
    AlterDropConstraintSuggestion,
    AlterDropIndexRequest,
    AlterDropIndexSuggestion,
    AlterDropPrimaryKeyRequest,
    AlterDropPrimaryKeySuggestion,
    AlterModifyColumnRequest,
    AlterModifyColumnSuggestion,
    AlterPartitionRequest,
    AlterPartitionSuggestion,
    AlterRenameColumnRequest,
    AlterRenameColumnSuggestion,
    AlterRenameIndexRequest,
    AlterRenameIndexSuggestion,
    AlterRenameTableRequest,
    AlterRenameTableSuggestion,
    AlterReorderColumnRequest,
    AlterReorderColumnSuggestion,
    AlterStepRole,
    AlterTableOperation,
    AlterTableOptionsRequest,
    AlterTableOptionsSuggestion,
    ChangePointFallback,
    CommentTarget,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableObjectOperation,
    resolve_alter_suggestion,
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
    resolution = resolve_alter_suggestion(dialect, request)
    assert resolution.implemented is True
    return resolution.answer


def _statements(answer):
    return tuple(statement.to_sql()[0] for statement in answer.statements)


def _assert_valued(answer):
    assert answer.status is SuggestionAnswerStatus.SATISFIED
    assert answer.state is SuggestionValueState.VALUED
    assert answer.statements
    assert len(answer.statements) == len(answer.steps)
    assert all(step.statement is not None for step in answer.steps)


def _assert_refused(answer, fallback):
    assert answer.status is SuggestionAnswerStatus.REFUSED
    assert answer.state is SuggestionValueState.ABSENT
    assert fallback in answer.fallbacks
    assert answer.reason
    assert answer.steps == ()
    assert answer.statements == ()


class TestSurface:
    def test_every_operation_has_its_own_method_and_no_family_method(self, dialect):
        """One operation, one method; the aggregate ALTER dispatcher is gone."""
        for operation in AlterTableOperation:
            assert f"suggest_alter_{operation.value}" in dir(dialect), operation
        assert "suggest_alter_table" not in dir(dialect)


class TestTypeAndNullability:
    def test_type_change_is_an_alter_column_statement(self, dialect):
        request = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect)),
            new_declaration=_column(dialect, "code", VarCharType(dialect, 100)),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterModifyColumnSuggestion)
        assert answer.step_roles == (AlterStepRole.MODIFY_COLUMN,)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] VARCHAR(100)",
        )

    def test_nullability_change_to_not_null_keeps_the_full_type(self, dialect):
        request = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
            new_declaration=_column(dialect, "code", IntegerType(dialect)),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] INT NOT NULL",
        )

    def test_nullability_change_to_nullable_spells_null(self, dialect):
        request = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect)),
            new_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] ALTER COLUMN [code] INT NULL",)

    def test_type_and_nullability_change_share_one_statement(self, dialect):
        request = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect), nullable=True),
            new_declaration=_column(dialect, "code", VarCharType(dialect, 100)),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ALTER COLUMN [code] VARCHAR(100) NOT NULL",
        )


class TestRename:
    def test_column_rename_is_sp_rename_on_the_dotted_address(self, dialect):
        request = AlterRenameColumnRequest(table=_table(dialect), name="legacy", new_name="code")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterRenameColumnSuggestion)
        assert answer.step_roles == (AlterStepRole.RENAME_COLUMN,)
        assert answer.steps[0].target == "code"
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events.legacy', N'code', N'COLUMN'",)

    def test_column_rename_defaults_to_the_dbo_schema(self, dialect):
        request = AlterRenameColumnRequest(
            table=_table(dialect, schema_name=None), name="legacy", new_name="code"
        )
        answer = _answer(dialect, request)
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events.legacy', N'code', N'COLUMN'",)

    def test_table_rename_is_sp_rename_with_the_object_kind(self, dialect):
        request = AlterRenameTableRequest(table=_table(dialect), new_name="events_new")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterRenameTableSuggestion)
        assert answer.step_roles == (AlterStepRole.RENAME_TABLE,)
        assert _statements(answer) == ("EXEC sp_rename N'dbo.events', N'events_new', N'OBJECT'",)


class TestAddDropColumn:
    def test_add_column_renders_the_add_action(self, dialect):
        request = AlterAddColumnRequest(
            table=_table(dialect),
            declaration=_column(dialect, "code", IntegerType(dialect)),
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterAddColumnSuggestion)
        assert answer.step_roles == (AlterStepRole.ADD_COLUMN,)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] ADD [code] INT NOT NULL",)

    def test_drop_column_renders_the_drop_action(self, dialect):
        request = AlterDropColumnRequest(table=_table(dialect), name="legacy")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterDropColumnSuggestion)
        assert answer.step_roles == (AlterStepRole.DROP_COLUMN,)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] DROP COLUMN [legacy]",)

    def test_add_without_a_declaration_is_refused(self, dialect):
        answer = _answer(dialect, AlterAddColumnRequest(table=_table(dialect)))
        _assert_refused(answer, ChangePointFallback.SUPPLY_DECLARATION)

    def test_a_positioned_add_is_refused_in_favour_of_a_rebuild(self, dialect):
        from rhosocial.activerecord.backend.suggestion import (
            ColumnPosition,
            ColumnPositionKind,
        )

        request = AlterAddColumnRequest(
            table=_table(dialect),
            declaration=_column(dialect, "code", IntegerType(dialect)),
            position=ColumnPosition(ColumnPositionKind.FIRST),
        )
        _assert_refused(_answer(dialect, request), ChangePointFallback.REBUILD)


class TestIndex:
    def test_drop_index_is_a_standalone_statement(self, dialect):
        request = AlterDropIndexRequest(table=_table(dialect), name="ix_code")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterDropIndexSuggestion)
        assert answer.step_roles == (AlterStepRole.DROP_INDEX,)
        assert _statements(answer) == ("DROP INDEX [ix_code] ON [dbo].[events]",)

    def test_add_index_is_a_standalone_statement(self, dialect):
        declaration = IndexDefinition(dialect, name="ix_code", columns=["code"])
        request = AlterAddIndexRequest(table=_table(dialect), declaration=declaration)
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterAddIndexSuggestion)
        assert answer.step_roles == (AlterStepRole.ADD_INDEX,)
        assert _statements(answer) == ("CREATE INDEX [ix_code] ON [dbo].[events] ([code])",)

    def test_rename_index_without_a_declaration_is_refused(self, dialect):
        request = AlterRenameIndexRequest(
            table=_table(dialect), name="ix_code", new_name="ix_value"
        )
        answer = _answer(dialect, request)
        assert isinstance(answer, AlterRenameIndexSuggestion)
        _assert_refused(answer, ChangePointFallback.SUPPLY_DECLARATION)


class TestConstraint:
    def _unique(self, dialect):
        return TableConstraint(
            dialect,
            branch=TableUniqueConstraint(dialect, ["code"]),
            name="uq_code",
        )

    def _primary_key(self, dialect):
        return TableConstraint(
            dialect,
            branch=TablePrimaryKeyConstraint(dialect, ["id"]),
            name="pk_events",
        )

    def test_add_constraint_renders_add_constraint(self, dialect):
        request = AlterAddConstraintRequest(
            table=_table(dialect), declaration=self._unique(dialect)
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterAddConstraintSuggestion)
        assert answer.step_roles == (AlterStepRole.ADD_CONSTRAINT,)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ADD CONSTRAINT [uq_code] UNIQUE ([code])",
        )

    def test_drop_constraint_renders_drop_constraint(self, dialect):
        request = AlterDropConstraintRequest(table=_table(dialect), name="uq_code")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterDropConstraintSuggestion)
        assert answer.step_roles == (AlterStepRole.DROP_CONSTRAINT,)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] DROP CONSTRAINT [uq_code]",)

    def test_add_primary_key_is_an_add_constraint_step(self, dialect):
        request = AlterAddPrimaryKeyRequest(
            table=_table(dialect), declaration=self._primary_key(dialect)
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterAddPrimaryKeySuggestion)
        assert answer.step_roles == (AlterStepRole.ADD_CONSTRAINT,)
        assert _statements(answer) == (
            "ALTER TABLE [dbo].[events] ADD CONSTRAINT [pk_events] PRIMARY KEY ([id])",
        )

    def test_drop_primary_key_is_a_drop_constraint_step(self, dialect):
        request = AlterDropPrimaryKeyRequest(table=_table(dialect), name="pk_events")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterDropPrimaryKeySuggestion)
        assert answer.step_roles == (AlterStepRole.DROP_CONSTRAINT,)
        assert _statements(answer) == ("ALTER TABLE [dbo].[events] DROP CONSTRAINT [pk_events]",)


class TestComment:
    def test_a_table_comment_is_an_extended_property_write(self, dialect):
        request = AlterCommentRequest(
            table=_table(dialect),
            target=CommentTarget.TABLE,
            change=TableObjectOperation.CREATE,
            new_text="note",
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterCommentSuggestion)
        assert answer.step_roles == (AlterStepRole.COMMENT,)
        assert "sp_addextendedproperty" in _statements(answer)[0]

    def test_a_comment_only_column_change_is_not_a_modify_step(self, dialect):
        """The comment has its own operation; MODIFY reports that it has nothing to alter."""
        modify = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect)),
            new_declaration=_column(dialect, "code", IntegerType(dialect), comment="note"),
        )
        answer = _answer(dialect, modify)
        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.steps == ()

        comment = AlterCommentRequest(
            table=_table(dialect),
            target=CommentTarget.COLUMN,
            column="code",
            change=TableObjectOperation.CREATE,
            new_text="note",
        )
        commented = _answer(dialect, comment)
        _assert_valued(commented)
        assert "sp_addextendedproperty" in _statements(commented)[0]


class TestSequence:
    def test_create_sequence_renders_create(self, dialect):
        request = AlterCreateSequenceRequest(table=_table(dialect), name="event_seq")
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterCreateSequenceSuggestion)
        assert answer.step_roles == (AlterStepRole.SEQUENCE_CREATE,)
        assert _statements(answer) == ("CREATE SEQUENCE [event_seq]",)

    def test_alter_sequence_is_drop_then_create(self, dialect):
        request = AlterAlterSequenceRequest(
            table=_table(dialect), name="event_seq", new_name="event_seq_v2"
        )
        answer = _answer(dialect, request)
        _assert_valued(answer)
        assert isinstance(answer, AlterAlterSequenceSuggestion)
        assert answer.step_roles == (
            AlterStepRole.SEQUENCE_DROP,
            AlterStepRole.SEQUENCE_CREATE,
        )
        assert _statements(answer) == (
            "DROP SEQUENCE [event_seq]",
            "CREATE SEQUENCE [event_seq_v2]",
        )


class TestRefusals:
    def test_reorder_has_no_in_place_expression(self, dialect):
        answer = _answer(dialect, AlterReorderColumnRequest(table=_table(dialect), name="code"))
        assert isinstance(answer, AlterReorderColumnSuggestion)
        _assert_refused(answer, ChangePointFallback.REBUILD)
        assert "rebuilding the table" in answer.reason

    def test_default_change_names_the_named_constraint_limit(self, dialect):
        request = AlterModifyColumnRequest(
            table=_table(dialect),
            name="code",
            old_declaration=_column(dialect, "code", IntegerType(dialect), default="a"),
            new_declaration=_column(dialect, "code", IntegerType(dialect), default="b"),
        )
        answer = _answer(dialect, request)
        _assert_refused(answer, ChangePointFallback.MIGRATION)
        assert "named constraint" in answer.reason

    def test_table_options_have_no_expression(self, dialect):
        request = AlterTableOptionsRequest(table=_table(dialect), new=object())
        answer = _answer(dialect, request)
        assert isinstance(answer, AlterTableOptionsSuggestion)
        _assert_refused(answer, ChangePointFallback.OTHER_CLAUSE)

    def test_partition_change_points_at_the_partition_api(self, dialect):
        request = AlterPartitionRequest(table=_table(dialect))
        answer = _answer(dialect, request)
        assert isinstance(answer, AlterPartitionSuggestion)
        _assert_refused(answer, ChangePointFallback.MIGRATION)
        assert "partition API" in answer.reason
