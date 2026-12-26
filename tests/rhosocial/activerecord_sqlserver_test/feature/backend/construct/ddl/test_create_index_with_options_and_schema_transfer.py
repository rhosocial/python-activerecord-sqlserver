# tests/rhosocial/activerecord_sqlserver_test/feature/backend/construct/ddl/test_create_index_with_options_and_schema_transfer.py
import pytest

from rhosocial.activerecord.backend.expression.objects import Index, Table
from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect
from rhosocial.activerecord.backend.impl.sqlserver.expression.ddl import (
    ALTER_SCHEMA_TRANSFER_ENTITY_TYPES,
    SQLServerAlterSchemaTransferStatement,
    SQLServerCreateIndexOptions,
    SQLServerCreateIndexStatement,
)


def test_create_index_with_typed_with_options():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerCreateIndexStatement(
        dialect,
        Index(dialect, "ix_users_email"),
        Table(dialect, "users"),
        ["email"],
        unique=True,
        index_type="NONCLUSTERED",
        with_options=SQLServerCreateIndexOptions(
            online=True,
            fillfactor=80,
            sort_in_tempdb=True,
            maxdop=2,
            data_compression="ROW",
            pad_index=False,
        ),
    )
    sql, params = stmt.to_sql()
    assert sql == (
        "CREATE UNIQUE NONCLUSTERED INDEX [ix_users_email] ON [users] ([email]) "
        "WITH (PAD_INDEX = OFF, FILLFACTOR = 80, SORT_IN_TEMPDB = ON, "
        "ONLINE = ON, MAXDOP = 2, DATA_COMPRESSION = ROW)"
    )
    assert params == ()


def test_create_index_with_options_validation():
    with pytest.raises(ValueError):
        SQLServerCreateIndexOptions(fillfactor=101).to_with_items()
    with pytest.raises(ValueError):
        SQLServerCreateIndexOptions(data_compression="ZIP").to_with_items()
    with pytest.raises(TypeError):
        SQLServerCreateIndexOptions(online=1).to_with_items()  # type: ignore[arg-type]


def test_alter_schema_transfer_object():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterSchemaTransferStatement(
        dialect,
        target_schema="dbo",
        object_name="Order",
        object_schema="sales",
    )
    sql, params = stmt.to_sql()
    assert sql == "ALTER SCHEMA [dbo] TRANSFER [sales].[Order]"
    assert params == ()


def test_alter_schema_transfer_type():
    dialect = SQLServerDialect((16, 0, 0))
    stmt = SQLServerAlterSchemaTransferStatement(
        dialect,
        target_schema="dbo",
        object_name="PhoneNumber",
        object_schema="sales",
        object_type="TYPE",
    )
    sql, params = stmt.to_sql()
    assert sql == "ALTER SCHEMA [dbo] TRANSFER TYPE:: [sales].[PhoneNumber]"
    assert params == ()


def test_alter_schema_transfer_validation():
    dialect = SQLServerDialect((16, 0, 0))
    with pytest.raises(ValueError):
        SQLServerAlterSchemaTransferStatement(
            dialect, target_schema="dbo", object_name="x", object_type="TABLE"
        ).to_sql()
    assert ALTER_SCHEMA_TRANSFER_ENTITY_TYPES == ("OBJECT", "TYPE", "XML SCHEMA COLLECTION")
