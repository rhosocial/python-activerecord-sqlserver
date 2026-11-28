# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/columnstore.py
"""SQL Server columnstore index DDL expression.

Columnstore indexes are the analytic workload workhorse of SQL Server:

    CREATE CLUSTERED COLUMNSTORE INDEX cci ON t;            -- 2014+, updatable
    CREATE NONCLUSTERED COLUMNSTORE INDEX ncci ON t (c);    -- 2012+, read-only
    CREATE COLUMNSTORE INDEX cci ON t ORDER (c1, c2);       -- 2022+, ordered CCI

SQL generation and version gating are delegated to the dialect's
``format_columnstore_index_statement`` formatter.
"""

from typing import Sequence, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:
    from ...dialect import SQLServerDialect


class SQLServerColumnstoreIndexStatement(BaseExpression):
    """SQL Server CREATE [CLUSTERED|NONCLUSTERED] COLUMNSTORE INDEX statement.

    Attributes:
        index_name: Name of the columnstore index.
        table_name: Table on which the index is created.
        columns: Key columns. Required for NONCLUSTERED columnstore
            (``nonclustered=True``), forbidden for clustered columnstore.
            The bare keyword accepts a key list too; the server records that
            form as NONCLUSTERED (measured on 2019 / 2022 / 2025), but it is
            the *absence* of both keywords, not a third spelling.
        clustered: ``True`` renders CLUSTERED; both parameters unset omits the
            keyword entirely.
        nonclustered: ``True`` renders NONCLUSTERED. Setting both raises
            ``ValueError``.
        order_columns: Optional ORDER (...) columns for ordered clustered
            columnstore (SQL Server 2022+).

    Example:
        >>> expr = SQLServerColumnstoreIndexStatement(
        ...     dialect, "cci", "t", clustered=True, order_columns=["c1", "c2"]
        ... )
        >>> sql, params = expr.to_sql()
        >>> assert sql == "CREATE CLUSTERED COLUMNSTORE INDEX [cci] ON [t] ORDER ([c1], [c2])"
    """
    KIND_RESERVED = ("SQLServer",)

    def __init__(
        self,
        dialect: "SQLServerDialect",
        index_name: str,
        table_name: str,
        columns: Sequence[str] = (),
        clustered: bool = False,
        nonclustered: bool = False,
        order_columns: Sequence[str] = (),
    ):
        super().__init__(dialect)
        if clustered and nonclustered:
            raise ValueError(
                "clustered and nonclustered are mutually exclusive options"
            )
        self.index_name = index_name
        self.table_name = table_name
        self.columns = list(columns)
        self.clustered = clustered
        self.nonclustered = nonclustered
        self.order_columns = list(order_columns)

    def validate(self, strict: bool = True) -> None:
        if not strict:
            return
        if self.nonclustered and not self.columns:
            raise ValueError("NONCLUSTERED columnstore requires key columns")
        if self.clustered and self.columns:
            raise ValueError("clustered columnstore does not allow key columns")
        if self.order_columns and self.nonclustered:
            raise ValueError("ORDER (...) is only valid for clustered columnstore")

    @property
    def format_method(self) -> str:
        """The dialect formatter that renders this columnstore statement."""
        return "format_columnstore_index_statement"
