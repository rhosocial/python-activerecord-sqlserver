# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/dialect/test_merge_statement.py
"""Tests for SQL Server's MERGE formatter.

T-SQL branches: ``WHEN MATCHED [AND cond] THEN UPDATE SET | DELETE``,
``WHEN NOT MATCHED [BY TARGET] [AND cond] THEN INSERT`` and ``WHEN NOT MATCHED
BY SOURCE [AND cond] THEN UPDATE SET | DELETE``. There is no DO NOTHING, and
the statement must end with a semicolon. Pure construction -- no database.
"""

import pytest

from rhosocial.activerecord.backend.dialect import UnsupportedFeatureError
from rhosocial.activerecord.backend.expression import (
    Column,
    ComparisonPredicate,
    InsertStatement,
    MergeAction,
    MergeActionType,
    MergeStatement,
    OnConflictClause,
    Parameter,
    ValuesSource,
)
from rhosocial.activerecord.backend.expression.objects import Table
from rhosocial.activerecord.backend.expression.sources import NamedRelationRef
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


@pytest.fixture
def dialect():
    return SQLServerDialect(version=(2019, 0, 0))


class TestSQLServerMergeCapabilities:
    def test_merge_parts(self, dialect):
        assert dialect.supports_merge_statement() is True
        assert dialect.supports_merge_do_nothing() is False
        assert dialect.supports_merge_when_not_matched_by_source() is True
        assert dialect.supports_on_conflict_clause() is False


class TestSQLServerMergeRendering:
    def test_matched_update_is_terminated_by_a_semicolon(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                )
            ],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN MATCHED THEN UPDATE SET [name] = [src].[name];"
        )
        assert params == ()

    def test_matched_update_with_condition(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.UPDATE,
            assignments={"name": Column(dialect, "name", "src")},
            condition=ComparisonPredicate(
                dialect, ">", Column(dialect, "qty", "src"), Parameter(dialect, 0)
            ),
        )
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[action],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN MATCHED AND [src].[qty] > ? THEN UPDATE SET [name] = [src].[name];"
        )
        assert params == (0,)

    def test_matched_delete(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[MergeAction(dialect, MergeActionType.DELETE)],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN MATCHED THEN DELETE;"
        )
        assert params == ()

    def test_not_matched_insert(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={
                        "id": Column(dialect, "id", "src"),
                        "name": Column(dialect, "name", "src"),
                    },
                )
            ],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN NOT MATCHED BY TARGET THEN INSERT ([id], [name]) "
            "VALUES ([src].[id], [src].[name]);"
        )
        assert params == ()

    def test_not_matched_insert_with_condition(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.INSERT,
            assignments={"id": Column(dialect, "id", "src")},
            condition=ComparisonPredicate(
                dialect, ">", Column(dialect, "qty", "src"), Parameter(dialect, 0)
            ),
        )
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[action],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN NOT MATCHED BY TARGET AND [src].[qty] > ? "
            "THEN INSERT ([id]) VALUES ([src].[id]);"
        )
        assert params == (0,)

    def test_not_matched_default_values(self, dialect):
        action = MergeAction(dialect, MergeActionType.INSERT)
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[action],
        )
        sql, params = expression.to_sql()
        assert sql.endswith("WHEN NOT MATCHED BY TARGET THEN INSERT DEFAULT VALUES;")
        assert params == ()

    def test_by_source_update(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"status": Column(dialect, "status", "src")},
                )
            ],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN NOT MATCHED BY SOURCE THEN UPDATE SET [status] = [src].[status];"
        )
        assert params == ()

    def test_by_source_delete_with_condition(self, dialect):
        action = MergeAction(
            dialect,
            MergeActionType.DELETE,
            condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "flag", "tgt"), Parameter(dialect, 1)
            ),
        )
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[action],
        )
        sql, params = expression.to_sql()
        assert sql == (
            "MERGE INTO [tgt] USING [src] ON [tgt].[id] = [src].[id] "
            "WHEN NOT MATCHED BY SOURCE AND [tgt].[flag] = ? THEN DELETE;"
        )
        assert params == (1,)


class TestSQLServerMergeRefusals:
    def test_do_nothing_is_refused(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[MergeAction(dialect, MergeActionType.DO_NOTHING)],
        )
        with pytest.raises(UnsupportedFeatureError, match="no DO NOTHING action"):
            expression.to_sql()

    def test_matched_insert_is_refused(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={"id": Column(dialect, "id", "src")},
                )
            ],
        )
        with pytest.raises(UnsupportedFeatureError, match="WHEN MATCHED branch accepts only"):
            expression.to_sql()

    def test_not_matched_update_is_refused(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched=[
                MergeAction(
                    dialect,
                    MergeActionType.UPDATE,
                    assignments={"name": Column(dialect, "name", "src")},
                )
            ],
        )
        with pytest.raises(UnsupportedFeatureError, match="WHEN NOT MATCHED branch accepts only"):
            expression.to_sql()

    def test_by_source_insert_is_refused(self, dialect):
        expression = MergeStatement(
            dialect,
            target_table=Table(dialect, "tgt"),
            source=NamedRelationRef(dialect, Table(dialect, "src")),
            on_condition=ComparisonPredicate(
                dialect, "=", Column(dialect, "id", "tgt"), Column(dialect, "id", "src")
            ),
            when_not_matched_by_source=[
                MergeAction(
                    dialect,
                    MergeActionType.INSERT,
                    assignments={"id": Column(dialect, "id", "src")},
                )
            ],
        )
        with pytest.raises(
            UnsupportedFeatureError, match="WHEN NOT MATCHED BY SOURCE branch accepts only"
        ):
            expression.to_sql()

    def test_on_conflict_clause_is_refused(self, dialect):
        source = ValuesSource(dialect, values_list=[[Parameter(dialect, 1)]])
        expr = InsertStatement(
            dialect,
            into=Table(dialect, "users"),
            source=source,
            on_conflict=OnConflictClause(dialect, ["id"], do_nothing=True),
        )
        with pytest.raises(UnsupportedFeatureError, match="does not support ON CONFLICT"):
            expr.to_sql()
