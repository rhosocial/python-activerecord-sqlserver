# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_alter_index_ddl.py
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.expression.ddl import (
    ALTER_INDEX_ACTIONS,
    SQLServerAlterIndexStatement,
)


def test_alter_index_rebuild():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(dialect, "ix_users_email", "users", "REBUILD")
    sql, params = stmt.to_sql()
    assert sql == "ALTER INDEX [ix_users_email] ON [users] REBUILD"
    assert params == ()


def test_alter_index_reorganize_all_schema_qualified():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(
        dialect, "ALL", "users", "reorganize", schema="dbo"
    )
    sql, params = stmt.to_sql()
    assert sql == "ALTER INDEX ALL ON [dbo].[users] REORGANIZE"
    assert params == ()


def test_alter_index_disable_dotted_table():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(dialect, "ix_a", "dbo.orders", "DISABLE")
    sql, params = stmt.to_sql()
    assert sql == "ALTER INDEX [ix_a] ON [dbo].[orders] DISABLE"
    assert params == ()


def test_alter_index_rebuild_partition():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(
        dialect, "ix_orders_date", "orders", "REBUILD", partition=3
    )
    sql, params = stmt.to_sql()
    assert sql == "ALTER INDEX [ix_orders_date] ON [orders] REBUILD PARTITION = 3"
    assert params == ()


def test_alter_index_actions_constant():
    assert ALTER_INDEX_ACTIONS == ("REBUILD", "REORGANIZE", "DISABLE")
