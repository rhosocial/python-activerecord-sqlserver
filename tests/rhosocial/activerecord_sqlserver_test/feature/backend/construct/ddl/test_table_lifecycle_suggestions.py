# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_table_lifecycle_suggestions.py
"""SQL Server's CREATE/DROP TABLE plan shape (offline, no server).

SQL Server carries its constraints inside CREATE TABLE, splits indexes and
extended-property comments out, treats a partition scheme as a clause of the
table (no child tables) and joins DDL in the surrounding transaction.
"""

from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.statements import (
    TableConstraint,
    TableForeignKeyConstraint,
)
from rhosocial.activerecord.backend.expression.types import IntegerType
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.suggestion import (
    CommentShape,
    ConstraintKind,
    ConstraintShape,
    CreateTableRequest,
    DropTableRequest,
    FailurePolicy,
    GeneratedKeyPreference,
    GeneratedKeyRequest,
    GeneratedMechanism,
    IndexShape,
    PartitionBuildRequest,
    PartitionStrategy,
    SequenceDisposition,
    TableStepRole,
)


def _dialect():
    return SQLServerDialect(version=(2022, 0, 0))


def _table(dialect):
    return Table(dialect, "orders", schema_name="dbo")


class TestCreatePlan:
    def test_transactional_ddl_is_clean(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(CreateTableRequest(table=_table(dialect)))
        assert answer.transactional_ddl is True
        assert answer.failure_policy is FailurePolicy.ATOMIC
        assert answer.advisories == ()
        assert answer.inline is True

    def test_identity_key_is_inline(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                generated_key=GeneratedKeyRequest(
                    default_type=IntegerType(),
                    preference=GeneratedKeyPreference.IDENTITY,
                ),
            )
        )
        assert answer.generated_key.mechanism is GeneratedMechanism.IDENTITY
        assert answer.step_roles == (TableStepRole.TABLE,)
        assert TableStepRole.GENERATED_KEY_OBJECT not in answer.step_roles

    def test_indexes_and_comments_split_after_the_table(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                indexes=(IndexShape(name="ix_orders_no", columns=("number",)),),
                comments=CommentShape(table=True, columns=("number",)),
            )
        )
        assert answer.layout.strategy == "split"
        assert answer.step_roles == (
            TableStepRole.TABLE,
            TableStepRole.INDEX,
            TableStepRole.COMMENT,
            TableStepRole.COMMENT,
        )
        assert answer.inline is False

    def test_constraints_travel_inline(self):
        dialect = _dialect()
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                constraints=(
                    ConstraintShape(kind=ConstraintKind.UNIQUE, name="uq_orders_no"),
                    ConstraintShape(
                        kind=ConstraintKind.FOREIGN_KEY,
                        name="fk_orders_user",
                        columns=("user_id",),
                        declaration=TableConstraint(
                            dialect,
                            branch=TableForeignKeyConstraint(
                                dialect,
                                columns=["user_id"],
                                references=(Table(dialect, "users"), ["id"]),
                            ),
                            name="fk_orders_user",
                        ),
                    ),
                ),
            )
        )
        assert TableStepRole.CONSTRAINT not in answer.step_roles

    def test_partition_scheme_is_part_of_the_table(self):
        dialect = _dialect()
        partition = PartitionBuildRequest(
            strategy=PartitionStrategy.RANGE, keys=("created_at",)
        )
        answer = dialect.suggest_create_table(
            CreateTableRequest(
                table=_table(dialect),
                partition=partition,
                indexes=(IndexShape(name="ix_orders_created", columns=("created_at",)),),
            )
        )
        assert TableStepRole.PARTITION_CHILD not in answer.step_roles
        assert answer.partition is partition


class TestDropPlan:
    def test_dependent_constraint_precedes_the_table(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                inbound_foreign_keys=("order_items.order_id",),
            )
        )
        assert answer.step_roles == (
            TableStepRole.DEPENDENT_CONSTRAINT,
            TableStepRole.TABLE,
        )
        assert answer.steps[0].target == "order_items.order_id"
        assert answer.steps[0].statement is not None
        assert "DROP CONSTRAINT" in answer.steps[0].statement.to_sql()[0]
        assert answer.inline is False
        assert answer.failure_policy is FailurePolicy.ATOMIC
        assert answer.advisories == ()

    def test_external_sequence_is_dropped_after_the_table(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(
            DropTableRequest(
                table=_table(dialect),
                owned_sequences=("orders_id_seq",),
                external_sequences=("orders_audit_seq",),
            )
        )
        assert answer.step_roles == (TableStepRole.TABLE, TableStepRole.SEQUENCE)
        assert answer.sequence_dispositions == (
            ("orders_id_seq", SequenceDisposition.KEPT),
            ("orders_audit_seq", SequenceDisposition.EXTERNAL_OWNER),
        )

    def test_plain_drop_keeps_the_historical_answer(self):
        dialect = _dialect()
        answer = dialect.suggest_drop_table(DropTableRequest(table=_table(dialect)))
        assert answer.inline is True
        assert answer.steps == ()
        assert len(answer.statements) == 1
