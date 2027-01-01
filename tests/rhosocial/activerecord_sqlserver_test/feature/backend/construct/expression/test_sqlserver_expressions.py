# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/expression/test_sqlserver_expressions.py
"""
Tests for SQL Server expression formatting.

This module tests SQL Server-specific expression formatting including
OFFSET FETCH, OUTPUT clause, and other SQL Server features.
"""
import pytest
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect


class TestOffsetFetchExpression:
    """Test cases for OFFSET FETCH expression formatting."""

    @pytest.fixture
    def dialect(self):
        return SQLServerDialect(version=(16, 0, 0))

    def test_offset_fetch_basic(self, dialect):
        """Test basic OFFSET FETCH formatting."""
        from rhosocial.activerecord.backend.expression import (
            QueryStatement,
            Column,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.query_parts import LimitOffsetClause

        query = QueryStatement(
            dialect=dialect,
            select=[Column(dialect, "id"), Column(dialect, "name")],
            from_=Table(dialect, "users"),
            limit_offset=LimitOffsetClause(dialect, limit=10, offset=0),
        )

        sql, params = query.to_sql()
        assert "OFFSET 0 ROWS" in sql
        assert "FETCH NEXT 10 ROWS ONLY" in sql

    def test_offset_fetch_with_offset(self, dialect):
        """Test OFFSET FETCH with non-zero offset."""
        from rhosocial.activerecord.backend.expression import (
            QueryStatement,
            Column,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.query_parts import LimitOffsetClause

        query = QueryStatement(
            dialect=dialect,
            select=[Column(dialect, "id")],
            from_=Table(dialect, "products"),
            limit_offset=LimitOffsetClause(dialect, limit=20, offset=10),
        )

        sql, params = query.to_sql()
        assert "OFFSET 10 ROWS" in sql
        assert "FETCH NEXT 20 ROWS ONLY" in sql

    def test_offset_only_no_fetch(self, dialect):
        """Test OFFSET with LIMIT (SQL Server requires LIMIT with OFFSET)."""
        from rhosocial.activerecord.backend.expression import (
            QueryStatement,
            Column,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.query_parts import LimitOffsetClause

        # In SQL Server, you cannot have OFFSET without LIMIT
        # So we test that OFFSET FETCH works correctly
        query = QueryStatement(
            dialect=dialect,
            select=[Column(dialect, "id")],
            from_=Table(dialect, "items"),
            limit_offset=LimitOffsetClause(dialect, limit=10, offset=5),
        )

        sql, params = query.to_sql()
        assert "OFFSET 5 ROWS" in sql
        assert "FETCH NEXT 10 ROWS ONLY" in sql


class TestOutputClauseExpression:
    """Test cases for OUTPUT clause expression formatting."""

    @pytest.fixture
    def dialect(self):
        return SQLServerDialect(version=(16, 0, 0))

    def test_output_clause_insert(self, dialect):
        """Test OUTPUT clause in INSERT statement."""
        from rhosocial.activerecord.backend.expression import (
            InsertStatement,
            ValuesSource,
            ReturningClause,
            Column,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter

        insert = InsertStatement(
            dialect=dialect,
            into=Table(dialect, "users"),
            columns=["name"],
            source=ValuesSource(dialect, [[Parameter(dialect, "Alice")]]),
            returning=ReturningClause(dialect, [Column(dialect, "id")]),
        )

        sql, params = insert.to_sql()
        assert "INSERT INTO" in sql
        assert "OUTPUT INSERTED.[id]" in sql
        assert "VALUES" in sql

    def test_output_clause_multiple_columns(self, dialect):
        """Test OUTPUT clause with multiple columns."""
        from rhosocial.activerecord.backend.expression import (
            InsertStatement,
            ValuesSource,
            ReturningClause,
            Column,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter

        insert = InsertStatement(
            dialect=dialect,
            into=Table(dialect, "products"),
            columns=["name", "price"],
            source=ValuesSource(dialect, [[Parameter(dialect, "Widget"), Parameter(dialect, 9.99)]]),
            returning=ReturningClause(dialect, [Column(dialect, "id"), Column(dialect, "created_at")]),
        )

        sql, params = insert.to_sql()
        assert "INSERTED.[id]" in sql
        assert "INSERTED.[created_at]" in sql


class TestCreateIndexExpression:
    """Test cases for CREATE INDEX expression formatting."""

    @pytest.fixture
    def dialect(self):
        return SQLServerDialect(version=(16, 0, 0))

    def test_basic_index(self, dialect):
        """Test basic CREATE INDEX."""
        from rhosocial.activerecord.backend.expression import CreateIndexStatement
        from rhosocial.activerecord.backend.expression.objects import Index, Table

        idx = CreateIndexStatement(
            dialect=dialect,
            index=Index(dialect, "idx_users_email"),
            table=Table(dialect, "users"),
            columns=["email"],
        )

        sql, params = dialect.format_create_index_statement(idx)
        assert "CREATE INDEX [idx_users_email]" in sql
        assert "ON [users]" in sql
        assert "([email])" in sql

    def test_unique_index(self, dialect):
        """Test CREATE UNIQUE INDEX."""
        from rhosocial.activerecord.backend.expression import CreateIndexStatement
        from rhosocial.activerecord.backend.expression.objects import Index, Table

        idx = CreateIndexStatement(
            dialect=dialect,
            index=Index(dialect, "idx_users_email_unique"),
            table=Table(dialect, "users"),
            columns=["email"],
            unique=True,
        )

        sql, params = dialect.format_create_index_statement(idx)
        assert "CREATE UNIQUE INDEX" in sql

    def test_composite_index(self, dialect):
        """Test CREATE INDEX with multiple columns."""
        from rhosocial.activerecord.backend.expression import CreateIndexStatement
        from rhosocial.activerecord.backend.expression.objects import Index, Table

        idx = CreateIndexStatement(
            dialect=dialect,
            index=Index(dialect, "idx_orders_composite"),
            table=Table(dialect, "orders"),
            columns=["user_id", "created_at"],
        )

        sql, params = dialect.format_create_index_statement(idx)
        assert "[user_id]" in sql
        assert "[created_at]" in sql

    def test_same_schema_index_name_is_rendered_bare(self, dialect):
        """CREATE INDEX puts the schema on ON <table>, not on the index name."""
        from rhosocial.activerecord.backend.expression import CreateIndexStatement
        from rhosocial.activerecord.backend.expression.objects import Index, Table

        idx = CreateIndexStatement(
            dialect=dialect,
            index=Index(dialect, "idx_users_email", schema_name="dbo"),
            table=Table(dialect, "users", schema_name="dbo"),
            columns=["email"],
        )

        sql, params = dialect.format_create_index_statement(idx)
        assert sql == "CREATE INDEX [idx_users_email] ON [dbo].[users] ([email])"
        assert params == ()

    def test_mismatched_index_schema_is_refused(self, dialect):
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
        from rhosocial.activerecord.backend.expression import CreateIndexStatement
        from rhosocial.activerecord.backend.expression.objects import Index, Table

        idx = CreateIndexStatement(
            dialect=dialect,
            index=Index(dialect, "idx_users_email", schema_name="other"),
            table=Table(dialect, "users", schema_name="dbo"),
            columns=["email"],
        )

        with pytest.raises(UnsupportedFeatureError) as excinfo:
            dialect.format_create_index_statement(idx)
        assert "schema-qualified index name in CREATE INDEX" in str(excinfo.value)
        assert excinfo.value.suggestion is not None
        assert "name the index bare; its schema is the table's" in excinfo.value.suggestion

    def test_create_index_schema_qualification_is_not_a_dialect_capability(self, dialect):
        """SQL Server creates the index in its table's schema, so it answers False."""
        assert dialect.supports_create_index_schema_qualification() is False


class TestJoinClause:
    """Test cases for JOIN expression formatting."""

    @pytest.fixture
    def dialect(self):
        return SQLServerDialect(version=(16, 0, 0))

    def test_inner_join(self, dialect):
        """Test INNER JOIN formatting."""
        from rhosocial.activerecord.backend.expression import (
            QueryStatement,
            Column,
            JoinClause,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate
        from rhosocial.activerecord.backend.expression.sources import NamedRelationRef

        join = JoinClause(
            dialect=dialect,
            left_table=NamedRelationRef(dialect, Table(dialect, "users"), alias="u"),
            right_table=NamedRelationRef(dialect, Table(dialect, "orders"), alias="o"),
            join_type="INNER JOIN",
            condition=ComparisonPredicate(
                dialect,
                "=",
                Column(dialect, "id", "u"),
                Column(dialect, "user_id", "o"),
            ),
        )

        query = QueryStatement(
            dialect=dialect,
            select=[Column(dialect, "name", "u")],
            from_=join,
        )

        sql, params = query.to_sql()
        assert "INNER JOIN" in sql
        assert "[users] AS [u]" in sql
        assert "[orders] AS [o]" in sql

    def test_left_join(self, dialect):
        """Test LEFT JOIN formatting."""
        from rhosocial.activerecord.backend.expression import (
            QueryStatement,
            Column,
            JoinClause,
        )
        from rhosocial.activerecord.backend.expression.objects import Table
        from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate
        from rhosocial.activerecord.backend.expression.sources import NamedRelationRef

        join = JoinClause(
            dialect=dialect,
            left_table=NamedRelationRef(dialect, Table(dialect, "users"), alias="u"),
            right_table=NamedRelationRef(dialect, Table(dialect, "profiles"), alias="p"),
            join_type="LEFT JOIN",
            condition=ComparisonPredicate(
                dialect,
                "=",
                Column(dialect, "id", "u"),
                Column(dialect, "user_id", "p"),
            ),
        )

        query = QueryStatement(
            dialect=dialect,
            select=[Column(dialect, "name", "u")],
            from_=join,
        )

        sql, params = query.to_sql()
        assert "LEFT JOIN" in sql
