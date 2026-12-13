# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_table_reshape_suggestions.py
"""SQL Server's reshape, swap and copy answers, rendered offline.

A reshape is a shadow create plus an ``INSERT ... SELECT`` copy plus a
``sequential_window`` swap of two ``sp_rename`` calls.  The swap's window, its
rollback chain, the copy's chunk key and the identity bracket are all part of
the payload; a request SQL Server cannot spell (a native structural rewrite,
an online copy, an unhandled dependent) is refused without a payload.
"""

import pytest
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    ColumnConstraint,
    ColumnDefinition,
    ColumnNotNullConstraint,
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
    IdentityClause,
)
from rhosocial.activerecord.backend.expression.types import IntegerType, VarCharType
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestionSupport,
    DependentsPolicy,
    IdentityPolicy,
    ReshapeMode,
    ReshapeProperty,
    ReshapeRoute,
    ReshapeStepRole,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestionSupport,
    TableSwapRequest,
    TableSwapSuggestionSupport,
)


@pytest.fixture
def dialect():
    return SQLServerDialect((2022, 0, 0))


def _table(dialect, name, schema_name="dbo"):
    return Table(dialect, name, schema_name=schema_name)


def _declaration(dialect, name, *, identity=False):
    attributes = [IdentityClause(dialect)] if identity else []
    return CreateTableStatement(
        dialect,
        _table(dialect, name),
        (
            ColumnDefinition(
                dialect,
                "id",
                IntegerType(dialect),
                constraints=[
                    ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)),
                    ColumnConstraint(dialect, branch=ColumnPrimaryKeyConstraint(dialect)),
                ],
                attributes=attributes,
            ),
            ColumnDefinition(dialect, "code", VarCharType(dialect, 100)),
        ),
    )


def _reshape(dialect, mode=ReshapeMode.RESHAPE, *, identity=False, requested=()):
    if mode is ReshapeMode.SPLIT:
        return TableReshapeRequest(
            mode,
            (_table(dialect, "t"),),
            (_table(dialect, "ta"), _table(dialect, "tb")),
            target_declarations=(
                _declaration(dialect, "ta__staging", identity=identity),
                _declaration(dialect, "tb__staging", identity=identity),
            ),
            staging_names=("ta__staging", "tb__staging"),
            backup_names=("t__backup",),
            split_rules=("left", "right"),
            requested=requested,
        )
    if mode is ReshapeMode.MERGE:
        return TableReshapeRequest(
            mode,
            (_table(dialect, "ta"), _table(dialect, "tb")),
            (_table(dialect, "t"),),
            target_declarations=(_declaration(dialect, "t__staging", identity=identity),),
            staging_names=("t__staging",),
            backup_names=("ta__backup", "tb__backup"),
            merge_rules=("a", "b"),
            requested=requested,
        )
    return TableReshapeRequest(
        mode,
        (_table(dialect, "t"),),
        (_table(dialect, "t"),),
        target_declarations=(_declaration(dialect, "t__staging", identity=identity),),
        staging_names=("t__staging",),
        backup_names=("t__backup",),
        requested=requested,
    )


def _sql(statements):
    return [statement.to_sql()[0] for statement in statements]


CREATE_T = "CREATE TABLE [dbo].[t__staging] ([id] INT NOT NULL PRIMARY KEY, [code] VARCHAR(100))"


class TestComposition:
    def test_the_dialect_implements_all_three_protocols(self, dialect):
        assert isinstance(dialect, TableReshapeSuggestionSupport)
        assert isinstance(dialect, TableSwapSuggestionSupport)
        assert isinstance(dialect, DataCopySuggestionSupport)


class TestShadowReshape:
    def test_shadow_reshape_reports_create_copy_and_sequential_swap(self, dialect):
        answer = dialect.suggest_table_reshape(
            _reshape(dialect, requested=(ReshapeProperty.ROUTE, ReshapeProperty.COPY))
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.state is SuggestionValueState.VALUED
        assert answer.route is ReshapeRoute.SHADOW
        assert answer.is_actionable
        assert answer.requires_quiesce is True
        assert answer.requires_data is True
        assert answer.dependents_policy is DependentsPolicy.UNKNOWN
        assert len(answer.swaps) == 1
        assert len(answer.copies) == 1

        assert _sql(answer.statements) == [
            CREATE_T,
            "EXEC sp_rename N'dbo.t', N't__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__staging', N't', N'OBJECT'",
        ]
        assert _sql(answer.rollback_statements) == [
            "EXEC sp_rename N'dbo.t', N't__staging', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__backup', N't', N'OBJECT'",
        ]
        assert [step.role for step in answer.steps] == [
            ReshapeStepRole.CREATE_STAGING,
            ReshapeStepRole.SWAP_BEFORE,
            ReshapeStepRole.SWAP_AFTER,
        ]
        assert answer.swaps[0].strategy is SwapStrategy.SEQUENTIAL_WINDOW
        assert answer.swaps[0].window
        assert answer.swaps[0].atomic is True
        assert answer.copies[0].route is DataCopyRoute.INSERT_SELECT
        assert answer.copies[0].chunk_key == ("id",)
        assert answer.copies[0].order_key == ("id",)
        assert answer.copies[0].identity_policy is IdentityPolicy.RESET
        assert answer.reports_cover((ReshapeProperty.ROUTE, ReshapeProperty.COPY))

    def test_every_reported_step_carries_its_statement(self, dialect):
        for mode in (ReshapeMode.RESHAPE, ReshapeMode.SPLIT, ReshapeMode.MERGE):
            answer = dialect.suggest_table_reshape(_reshape(dialect, mode))
            assert answer.is_actionable
            assert answer.steps
            assert len(answer.statements) == len(answer.steps)
            assert all(step.statement is not None for step in answer.steps)
            assert all(swap.is_actionable for swap in answer.swaps)
            assert all(copy.is_actionable for copy in answer.copies)

    def test_identity_declaration_brackets_the_copy_with_set_identity_insert(self, dialect):
        answer = dialect.suggest_table_reshape(_reshape(dialect, identity=True))

        assert _sql(answer.statements)[0] == (
            "CREATE TABLE [dbo].[t__staging] ([id] INT NOT NULL PRIMARY KEY "
            "IDENTITY(1, 1), [code] VARCHAR(100))"
        )
        assert answer.copies[0].identity_policy is IdentityPolicy.SET_IDENTITY_INSERT
        assert _sql(answer.copies[0].copy_statements) == [
            "SET IDENTITY_INSERT [dbo].[t__staging] ON"
        ]
        assert _sql(answer.copies[0].post_copy_statements) == [
            "SET IDENTITY_INSERT [dbo].[t__staging] OFF"
        ]


class TestSwap:
    def test_replace_swap_is_two_sp_rename_calls_with_a_window(self, dialect):
        answer = dialect.suggest_table_swap(
            TableSwapRequest(
                staging_name="t__staging",
                table=_table(dialect, "t"),
                backup_name="t__backup",
            )
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.state is SuggestionValueState.VALUED
        assert answer.strategy is SwapStrategy.SEQUENTIAL_WINDOW
        assert answer.window
        assert _sql(answer.statements) == [
            "EXEC sp_rename N'dbo.t', N't__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__staging', N't', N'OBJECT'",
        ]
        assert _sql(answer.rollback_statements) == [
            "EXEC sp_rename N'dbo.t', N't__staging', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__backup', N't', N'OBJECT'",
        ]
        assert [step.role for step in answer.steps] == [
            ReshapeStepRole.SWAP_BEFORE,
            ReshapeStepRole.SWAP_AFTER,
        ]

    def test_new_name_swap_publishes_the_staging_table_without_a_backup(self, dialect):
        answer = dialect.suggest_table_swap(
            TableSwapRequest(staging_name="branch__staging", final_name="branch")
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.strategy is SwapStrategy.SEQUENTIAL_WINDOW
        assert _sql(answer.statements) == [
            "EXEC sp_rename N'dbo.branch__staging', N'branch', N'OBJECT'"
        ]
        assert _sql(answer.rollback_statements) == [
            "EXEC sp_rename N'dbo.branch', N'branch__staging', N'OBJECT'"
        ]
        assert [step.role for step in answer.steps] == [ReshapeStepRole.SWAP_AFTER]

    def test_swap_refuses_a_name_collision(self, dialect):
        answer = dialect.suggest_table_swap(
            TableSwapRequest(
                staging_name="t__staging",
                table=_table(dialect, "t"),
                backup_name="t__staging",
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert not answer.statements
        assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives


class TestDataCopy:
    def test_insert_select_copy_names_its_chunk_key_and_batch(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "t"),
                target=_table(dialect, "t__staging"),
                columns=(("id", "id"), ("code", "code")),
                chunk_key=("id",),
                batch_size=250,
            )
        )

        assert answer.status is SuggestionAnswerStatus.SATISFIED
        assert answer.route is DataCopyRoute.INSERT_SELECT
        assert answer.chunk_key == ("id",)
        assert answer.batch_limit == 250
        assert answer.order_key == ("id",)
        assert answer.copy_statements == ()
        assert answer.is_actionable

    def test_partition_target_is_a_switch_statement(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "t__staging"),
                target=_table(dialect, "t"),
                target_partition={"source_partition": 1, "target_partition": 4},
            )
        )

        assert answer.route is DataCopyRoute.PARTITION_EXCHANGE
        assert _sql(answer.copy_statements) == [
            "ALTER TABLE [dbo].[t__staging] SWITCH PARTITION 1 TO [dbo].[t] PARTITION 4"
        ]

    def test_whole_table_switch_names_only_the_target_partition(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "t__staging"),
                target=_table(dialect, "t"),
                target_partition=4,
            )
        )
        assert _sql(answer.copy_statements) == [
            "ALTER TABLE [dbo].[t__staging] SWITCH TO [dbo].[t] PARTITION 4"
        ]

    def test_switch_without_a_partition_number_is_refused(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "t__staging"),
                target=_table(dialect, "t"),
                target_partition={"source_partition": 1},
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert not answer.copy_statements
        assert ChangePointFallback.SUPPLY_DECLARATION in answer.alternatives

    def test_copy_without_a_chunk_key_is_refused(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(source=_table(dialect, "t"), target=_table(dialect, "t__staging"))
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives

    def test_online_copy_is_refused(self, dialect):
        answer = dialect.suggest_data_copy(
            DataCopyRequest(
                source=_table(dialect, "t"),
                target=_table(dialect, "t__staging"),
                chunk_key=("id",),
                online=True,
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.AUTHORISED_PLAN in answer.alternatives


class TestNativeAndOnline:
    def test_native_reshape_is_refused_without_a_payload(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                strategy=ReshapeStrategy.NATIVE,
            )
        )

        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.state is SuggestionValueState.ABSENT
        assert answer.route is ReshapeRoute.NATIVE
        assert answer.native is None
        assert not answer.swaps and not answer.copies and not answer.statements
        assert ChangePointFallback.REBUILD in answer.alternatives
        assert ChangePointFallback.MIGRATION in answer.alternatives

    def test_online_reshape_is_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                online=True,
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.AUTHORISED_PLAN in answer.alternatives


class TestSplitAndMerge:
    def test_split_has_one_swap_per_target_and_one_source_backup(self, dialect):
        answer = dialect.suggest_table_reshape(_reshape(dialect, ReshapeMode.SPLIT))

        assert answer.route is ReshapeRoute.SPLIT_MERGE
        assert len(answer.swaps) == 2
        assert len(answer.copies) == 2
        assert [step.role for step in answer.steps] == [
            ReshapeStepRole.CREATE_STAGING,
            ReshapeStepRole.CREATE_STAGING,
            ReshapeStepRole.SWAP_BEFORE,
            ReshapeStepRole.SWAP_AFTER,
            ReshapeStepRole.SWAP_AFTER,
        ]
        assert _sql(answer.statements)[-3:] == [
            "EXEC sp_rename N'dbo.t', N't__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.ta__staging', N'ta', N'OBJECT'",
            "EXEC sp_rename N'dbo.tb__staging', N'tb', N'OBJECT'",
        ]
        assert _sql(answer.rollback_statements) == [
            "EXEC sp_rename N'dbo.tb', N'tb__staging', N'OBJECT'",
            "EXEC sp_rename N'dbo.ta', N'ta__staging', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__backup', N't', N'OBJECT'",
        ]

    def test_merge_renames_every_source_before_the_staging_table(self, dialect):
        answer = dialect.suggest_table_reshape(_reshape(dialect, ReshapeMode.MERGE))

        assert answer.route is ReshapeRoute.SPLIT_MERGE
        assert len(answer.swaps) == 1
        assert len(answer.copies) == 2
        assert answer.swaps[0].strategy is SwapStrategy.SEQUENTIAL_WINDOW
        assert _sql(answer.statements) == [
            CREATE_T,
            "EXEC sp_rename N'dbo.ta', N'ta__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.tb', N'tb__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__staging', N't', N'OBJECT'",
        ]
        assert _sql(answer.rollback_statements) == [
            "EXEC sp_rename N'dbo.t', N't__staging', N'OBJECT'",
            "EXEC sp_rename N'dbo.tb__backup', N'tb', N'OBJECT'",
            "EXEC sp_rename N'dbo.ta__backup', N'ta', N'OBJECT'",
        ]

    def test_merge_with_a_partition_target_is_refused(self, dialect):
        request = TableReshapeRequest(
            ReshapeMode.MERGE,
            (_table(dialect, "ta"), _table(dialect, "tb")),
            (_table(dialect, "t"),),
            target_declarations=(_declaration(dialect, "t__staging"),),
            target_partition=4,
            staging_names=("t__staging",),
            backup_names=("ta__backup", "tb__backup"),
            merge_rules=("a", "b"),
        )
        answer = dialect.suggest_table_reshape(request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.OTHER_CLAUSE in answer.alternatives

    def test_split_with_a_partition_target_is_refused(self, dialect):
        request = TableReshapeRequest(
            ReshapeMode.SPLIT,
            (_table(dialect, "t"),),
            (_table(dialect, "ta"), _table(dialect, "tb")),
            target_declarations=(
                _declaration(dialect, "ta__staging"),
                _declaration(dialect, "tb__staging"),
            ),
            target_partition=4,
            staging_names=("ta__staging", "tb__staging"),
            backup_names=("t__backup",),
            split_rules=("left", "right"),
        )
        answer = dialect.suggest_table_reshape(request)
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.OTHER_CLAUSE in answer.alternatives

    def test_partition_reshape_routes_to_an_exchange(self, dialect):
        request = TableReshapeRequest(
            ReshapeMode.RESHAPE,
            (_table(dialect, "t"),),
            (_table(dialect, "t"),),
            target_declarations=(_declaration(dialect, "t__staging"),),
            target_partition={"target_partition": 4},
            staging_names=("t__staging",),
            backup_names=("t__backup",),
        )
        answer = dialect.suggest_table_reshape(request)

        assert answer.route is ReshapeRoute.PARTITION_EXCHANGE
        assert answer.copies[0].route is DataCopyRoute.PARTITION_EXCHANGE
        assert _sql(answer.copies[0].copy_statements) == [
            "ALTER TABLE [dbo].[t] SWITCH TO [dbo].[t__staging] PARTITION 4"
        ]
        assert _sql(answer.statements) == [
            CREATE_T,
            "EXEC sp_rename N'dbo.t', N't__backup', N'OBJECT'",
            "EXEC sp_rename N'dbo.t__staging', N't', N'OBJECT'",
        ]


class TestRefusals:
    def test_missing_declaration_is_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                staging_names=("t__staging",),
                backup_names=("t__backup",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert not answer.statements
        assert ChangePointFallback.SUPPLY_DECLARATION in answer.alternatives

    def test_missing_shadow_names_are_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                target_declarations=(_declaration(dialect, "t__staging"),),
                staging_names=("t__staging",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives

    def test_split_without_rules_is_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.SPLIT,
                (_table(dialect, "t"),),
                (_table(dialect, "ta"), _table(dialect, "tb")),
                target_declarations=(
                    _declaration(dialect, "ta__staging"),
                    _declaration(dialect, "tb__staging"),
                ),
                staging_names=("ta__staging", "tb__staging"),
                backup_names=("t__backup",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_DECLARATION in answer.alternatives

    def test_merge_without_rules_is_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.MERGE,
                (_table(dialect, "ta"), _table(dialect, "tb")),
                (_table(dialect, "t"),),
                target_declarations=(_declaration(dialect, "t__staging"),),
                staging_names=("t__staging",),
                backup_names=("ta__backup", "tb__backup"),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_DECLARATION in answer.alternatives

    def test_dependents_block_the_reshape(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                target_declarations=(_declaration(dialect, "t__staging"),),
                staging_names=("t__staging",),
                backup_names=("t__backup",),
                dependents=("schema_bound_view:dbo.v_t",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert answer.dependents_policy is DependentsPolicy.BLOCK
        assert "schema-bound" in answer.reason
        assert ChangePointFallback.AUTHORISED_PLAN in answer.alternatives

    def test_target_without_a_primary_key_has_no_chunk_key(self, dialect):
        declaration = CreateTableStatement(
            dialect,
            _table(dialect, "t__staging"),
            (ColumnDefinition(dialect, "code", VarCharType(dialect, 100)),),
        )
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                target_declarations=(declaration,),
                staging_names=("t__staging",),
                backup_names=("t__backup",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert "chunk key" in answer.reason

    def test_non_table_sources_are_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                ("t",),
                (_table(dialect, "t"),),
                staging_names=("t__staging",),
                backup_names=("t__backup",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_DECLARATION in answer.alternatives

    def test_a_cross_schema_target_is_refused(self, dialect):
        answer = dialect.suggest_table_reshape(
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t", "dbo"),),
                (_table(dialect, "t", "sales"),),
                target_declarations=(_declaration(dialect, "t__staging"),),
                staging_names=("t__staging",),
                backup_names=("t__backup",),
            )
        )
        assert answer.status is SuggestionAnswerStatus.REFUSED
        assert ChangePointFallback.SUPPLY_FIELD in answer.alternatives

    def test_every_refusal_has_a_reason_and_an_alternative(self, dialect):
        requests = (
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                strategy=ReshapeStrategy.NATIVE,
            ),
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                online=True,
            ),
            TableReshapeRequest(
                ReshapeMode.RESHAPE,
                (_table(dialect, "t"),),
                (_table(dialect, "t"),),
                dependents=("view",),
            ),
        )
        for request in requests:
            answer = dialect.suggest_table_reshape(request)
            assert answer.status is SuggestionAnswerStatus.REFUSED
            assert answer.state is SuggestionValueState.ABSENT
            assert answer.reason
            assert answer.alternatives
            assert not answer.steps and not answer.statements
            assert answer.swaps == () and answer.copies == ()
