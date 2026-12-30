# src/rhosocial/activerecord/backend/impl/sqlserver/expression/operators/alter_column.py
"""SQL Server-specific ALTER TABLE column actions.

SQL Server re-specifies the full column rather than applying the standard
``SET``/``DROP`` subclauses, so ``ALTER COLUMN`` carries attributes with no
generic equivalent:

* ``data_type`` — the new type for ``ALTER COLUMN col <type>``.
* ``collate`` — the ``COLLATE <name>`` clause.
* ``not_null`` / ``nullable`` — ``NOT NULL`` / ``NULL`` (one parameter per
  spelling; neither formats nothing, both raises ``ValueError``).
* ``sparse`` — the ``SPARSE`` storage clause.
* ``masked_function`` / ``drop_masked`` — dynamic data masking.

They live on ``SQLServerAlterColumn`` (deriving the generic
``AlterColumnAction``) and are formatted by the SQL Server
``format_alter_column_action`` override.
SQL Server does **not** share them with any other backend.
"""

from typing import Any, Optional, Union, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.statements import (
    AlterColumnAction,
    ColumnAlterOperation,
)

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.dialect import SQLDialectBase
    from rhosocial.activerecord.backend.expression.types import DataType


__all__ = [
    "SQLServerAlterColumn",
]


class SQLServerAlterColumn(AlterColumnAction):
    """A SQL Server ``ALTER COLUMN`` action extending the generic one.

    Adds the SQL Server-only ``data_type``, ``collate``, ``not_null`` /
    ``nullable``, ``sparse``, ``masked_function`` and ``drop_masked`` fields.
    """
    KIND_RESERVED = ("SQLServer",)

    def __init__(
        self,
        dialect: "SQLDialectBase",
        column_name: str,
        operation: Union[ColumnAlterOperation, str] = "SET DATA TYPE",
        *,
        new_value: Any = None,
        cascade: bool = False,
        data_type: Optional[Union[str, "DataType"]] = None,
        collate: Optional[str] = None,
        not_null: bool = False,
        nullable: bool = False,
        sparse: bool = False,
        masked_function: Optional[str] = None,
        drop_masked: bool = False,
    ):
        if not_null and nullable:
            raise ValueError("not_null and nullable are mutually exclusive options")
        super().__init__(
            dialect,
            column_name,
            operation,
            new_value=new_value,
            cascade=cascade,
        )
        self.data_type = data_type
        self.collate = collate
        self.not_null = not_null
        self.nullable = nullable
        self.sparse = sparse
        self.masked_function = masked_function
        self.drop_masked = drop_masked
