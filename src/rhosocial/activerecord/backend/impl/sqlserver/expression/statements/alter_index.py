# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/alter_index.py
"""SQL Server ALTER INDEX maintenance statement.

SQL Server maintains indexes with ``ALTER INDEX`` rather than bespoke
per-action statements:

    ALTER INDEX [idx] ON [dbo].[t] REBUILD;
    ALTER INDEX ALL ON [dbo].[t] REORGANIZE;
    ALTER INDEX [idx] ON [dbo].[t] DISABLE;

SQL generation is delegated to the dialect's
``format_alter_index_statement`` formatter.
"""

from typing import Optional, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:
    from ...dialect import SQLServerDialect


ALTER_INDEX_ACTIONS = ("REBUILD", "REORGANIZE", "DISABLE")

__all__ = ["ALTER_INDEX_ACTIONS", "SQLServerAlterIndexStatement"]


class SQLServerAlterIndexStatement(BaseExpression):
    """SQL Server ``ALTER INDEX ... REBUILD|REORGANIZE|DISABLE`` statement.

    Attributes:
        index_name: Index name, or ``ALL`` to target every index on the table.
        table_name: Table that owns the index.
        action: One of ``REBUILD``, ``REORGANIZE``, ``DISABLE``.
        schema: Optional schema qualifier for the table.
        partition: Optional partition number to maintain a single partition.
    """
    KIND_RESERVED = ("SQLServer",)

    def __init__(
        self,
        dialect: "SQLServerDialect",
        index_name: str,
        table_name: str,
        action: str,
        *,
        schema: Optional[str] = None,
        partition: Optional[int] = None,
    ):
        super().__init__(dialect)
        self.index_name = index_name
        self.table_name = table_name
        self.action = action
        self.schema = schema
        self.partition = partition

    def validate(self, strict: bool = True) -> None:
        if not strict:
            return
        if not isinstance(self.index_name, str) or not self.index_name.strip():
            raise ValueError("index_name is required")
        if not isinstance(self.table_name, str) or not self.table_name.strip():
            raise ValueError("table_name is required")
        action = self.action.upper() if isinstance(self.action, str) else self.action
        if action not in ALTER_INDEX_ACTIONS:
            raise ValueError(
                f"action must be one of {ALTER_INDEX_ACTIONS}, got {self.action!r}"
            )
        if self.partition is not None:
            if not isinstance(self.partition, int) or self.partition < 1:
                raise ValueError("partition must be a positive integer")
            if action == "DISABLE":
                raise ValueError("PARTITION is not valid with DISABLE")

    @property
    def format_method(self) -> str:
        """The dialect formatter that renders this ALTER INDEX statement."""
        return "format_alter_index_statement"
