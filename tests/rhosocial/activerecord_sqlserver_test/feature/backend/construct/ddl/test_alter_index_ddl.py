# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_alter_index_ddl.py
import pytest

from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.expression.ddl import (
    ALTER_INDEX_ACTIONS,
    SQLServerAlterIndexRebuildOptions,
    SQLServerAlterIndexReorganizeOptions,
    SQLServerAlterIndexResumeOptions,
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


def test_alter_index_rebuild_with_options():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(
        dialect,
        "ix_orders_date",
        "dbo.orders",
        "REBUILD",
        rebuild_options=SQLServerAlterIndexRebuildOptions(
            online=True,
            fillfactor=90,
            sort_in_tempdb=True,
            maxdop=4,
            data_compression="PAGE",
            pad_index=True,
        ),
    )
    sql, params = stmt.to_sql()
    assert sql == (
        "ALTER INDEX [ix_orders_date] ON [dbo].[orders] REBUILD WITH ("
        "PAD_INDEX = ON, FILLFACTOR = 90, SORT_IN_TEMPDB = ON, "
        "ONLINE = ON, MAXDOP = 4, DATA_COMPRESSION = PAGE)"
    )
    assert params == ()


def test_alter_index_reorganize_with_lob_compaction():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterIndexStatement(
        dialect,
        "ix_docs",
        "docs",
        "REORGANIZE",
        partition=2,
        reorganize_options=SQLServerAlterIndexReorganizeOptions(lob_compaction=True),
    )
    sql, params = stmt.to_sql()
    assert sql == (
        "ALTER INDEX [ix_docs] ON [docs] REORGANIZE PARTITION = 2 "
        "WITH (LOB_COMPACTION = ON)"
    )
    assert params == ()


def test_alter_index_resumable_rebuild_and_resume_pause_abort():
    dialect = SQLServerDialect((16, 0, 0))
    rebuild = SQLServerAlterIndexStatement(
        dialect,
        "ix_big",
        "dbo.big_table",
        "REBUILD",
        rebuild_options=SQLServerAlterIndexRebuildOptions(
            online=True,
            resumable=True,
            max_duration_minutes=30,
        ),
    )
    assert rebuild.to_sql()[0] == (
        "ALTER INDEX [ix_big] ON [dbo].[big_table] REBUILD WITH ("
        "ONLINE = ON, RESUMABLE = ON, MAX_DURATION = 30 MINUTES)"
    )

    pause = SQLServerAlterIndexStatement(dialect, "ix_big", "dbo.big_table", "PAUSE")
    assert pause.to_sql()[0] == "ALTER INDEX [ix_big] ON [dbo].[big_table] PAUSE"

    resume = SQLServerAlterIndexStatement(
        dialect,
        "ix_big",
        "dbo.big_table",
        "RESUME",
        resume_options=SQLServerAlterIndexResumeOptions(max_duration_minutes=10),
    )
    assert resume.to_sql()[0] == (
        "ALTER INDEX [ix_big] ON [dbo].[big_table] RESUME WITH (MAX_DURATION = 10 MINUTES)"
    )

    abort = SQLServerAlterIndexStatement(dialect, "ix_big", "dbo.big_table", "ABORT")
    assert abort.to_sql()[0] == "ALTER INDEX [ix_big] ON [dbo].[big_table] ABORT"


def test_alter_index_option_validation():
    dialect = SQLServerDialect((16, 0, 0))
    with pytest.raises(ValueError):
        SQLServerAlterIndexStatement(
            dialect,
            "ix_a",
            "t",
            "DISABLE",
            rebuild_options=SQLServerAlterIndexRebuildOptions(online=True),
        ).to_sql()
    with pytest.raises(ValueError):
        SQLServerAlterIndexStatement(
            dialect,
            "ALL",
            "t",
            "RESUME",
        ).to_sql()
    with pytest.raises(ValueError):
        SQLServerAlterIndexStatement(
            dialect,
            "ix_a",
            "t",
            "REBUILD",
            rebuild_options=SQLServerAlterIndexRebuildOptions(fillfactor=101),
        ).to_sql()


def test_alter_index_actions_constant():
    assert ALTER_INDEX_ACTIONS == ("REBUILD", "REORGANIZE", "DISABLE", "RESUME", "PAUSE", "ABORT")
