# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/create_index.py
"""SQL Server CREATE INDEX statement with typed WITH options."""

from dataclasses import dataclass
from typing import List, Optional, Union, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression, SQLPredicate
from rhosocial.activerecord.backend.expression.statements.ddl_index import CreateIndexStatement

if TYPE_CHECKING:
    from ...dialect import SQLServerDialect
    from rhosocial.activerecord.backend.expression.objects.index import Index
    from rhosocial.activerecord.backend.expression.objects.relation import Table


_DATA_COMPRESSION_VALUES = {
    "NONE",
    "ROW",
    "PAGE",
    "COLUMNSTORE",
    "COLUMNSTORE_ARCHIVE",
}

__all__ = ["SQLServerCreateIndexOptions", "SQLServerCreateIndexStatement"]


@dataclass(frozen=True)
class SQLServerCreateIndexOptions:
    """Typed WITH options for SQL Server ``CREATE INDEX``.

    Only scalar options with an unambiguous formatting are modeled.
    """

    pad_index: Optional[bool] = None
    fillfactor: Optional[int] = None
    sort_in_tempdb: Optional[bool] = None
    ignore_dup_key: Optional[bool] = None
    statistics_norecompute: Optional[bool] = None
    statistics_incremental: Optional[bool] = None
    drop_existing: Optional[bool] = None
    online: Optional[bool] = None
    resumable: Optional[bool] = None
    max_duration_minutes: Optional[int] = None
    allow_row_locks: Optional[bool] = None
    allow_page_locks: Optional[bool] = None
    optimize_for_sequential_key: Optional[bool] = None
    maxdop: Optional[int] = None
    data_compression: Optional[str] = None
    xml_compression: Optional[bool] = None

    def validate(self) -> None:
        if self.fillfactor is not None:
            if isinstance(self.fillfactor, bool) or not isinstance(self.fillfactor, int):
                raise TypeError("fillfactor must be an integer")
            if self.fillfactor < 0 or self.fillfactor > 100:
                raise ValueError("fillfactor must be between 0 and 100")
        if self.maxdop is not None:
            if isinstance(self.maxdop, bool) or not isinstance(self.maxdop, int):
                raise TypeError("maxdop must be an integer")
            if self.maxdop < 0:
                raise ValueError("maxdop must be >= 0")
        if self.max_duration_minutes is not None:
            if isinstance(self.max_duration_minutes, bool) or not isinstance(self.max_duration_minutes, int):
                raise TypeError("max_duration_minutes must be an integer")
            if self.max_duration_minutes < 0:
                raise ValueError("max_duration_minutes must be >= 0")
        if self.data_compression is not None:
            if not isinstance(self.data_compression, str):
                raise TypeError("data_compression must be a string")
            normalized = self.data_compression.upper()
            if normalized not in _DATA_COMPRESSION_VALUES:
                raise ValueError(
                    f"data_compression must be one of {sorted(_DATA_COMPRESSION_VALUES)}, got {self.data_compression!r}"
                )
        for name, value in (
            ("pad_index", self.pad_index),
            ("sort_in_tempdb", self.sort_in_tempdb),
            ("ignore_dup_key", self.ignore_dup_key),
            ("statistics_norecompute", self.statistics_norecompute),
            ("statistics_incremental", self.statistics_incremental),
            ("drop_existing", self.drop_existing),
            ("online", self.online),
            ("resumable", self.resumable),
            ("allow_row_locks", self.allow_row_locks),
            ("allow_page_locks", self.allow_page_locks),
            ("optimize_for_sequential_key", self.optimize_for_sequential_key),
            ("xml_compression", self.xml_compression),
        ):
            if value is not None and not isinstance(value, bool):
                raise TypeError(f"{name} must be a bool")

    def to_with_items(self) -> list[str]:
        self.validate()
        items: list[str] = []
        if self.pad_index is not None:
            items.append(f"PAD_INDEX = {'ON' if self.pad_index else 'OFF'}")
        if self.fillfactor is not None:
            items.append(f"FILLFACTOR = {self.fillfactor}")
        if self.sort_in_tempdb is not None:
            items.append(f"SORT_IN_TEMPDB = {'ON' if self.sort_in_tempdb else 'OFF'}")
        if self.ignore_dup_key is not None:
            items.append(f"IGNORE_DUP_KEY = {'ON' if self.ignore_dup_key else 'OFF'}")
        if self.statistics_norecompute is not None:
            items.append(f"STATISTICS_NORECOMPUTE = {'ON' if self.statistics_norecompute else 'OFF'}")
        if self.statistics_incremental is not None:
            items.append(f"STATISTICS_INCREMENTAL = {'ON' if self.statistics_incremental else 'OFF'}")
        if self.drop_existing is not None:
            items.append(f"DROP_EXISTING = {'ON' if self.drop_existing else 'OFF'}")
        if self.online is not None:
            items.append(f"ONLINE = {'ON' if self.online else 'OFF'}")
        if self.resumable is not None:
            items.append(f"RESUMABLE = {'ON' if self.resumable else 'OFF'}")
        if self.max_duration_minutes is not None:
            items.append(f"MAX_DURATION = {self.max_duration_minutes} MINUTES")
        if self.allow_row_locks is not None:
            items.append(f"ALLOW_ROW_LOCKS = {'ON' if self.allow_row_locks else 'OFF'}")
        if self.allow_page_locks is not None:
            items.append(f"ALLOW_PAGE_LOCKS = {'ON' if self.allow_page_locks else 'OFF'}")
        if self.optimize_for_sequential_key is not None:
            items.append(
                f"OPTIMIZE_FOR_SEQUENTIAL_KEY = {'ON' if self.optimize_for_sequential_key else 'OFF'}"
            )
        if self.maxdop is not None:
            items.append(f"MAXDOP = {self.maxdop}")
        if self.data_compression is not None:
            items.append(f"DATA_COMPRESSION = {self.data_compression.upper()}")
        if self.xml_compression is not None:
            items.append(f"XML_COMPRESSION = {'ON' if self.xml_compression else 'OFF'}")
        return items


class SQLServerCreateIndexStatement(CreateIndexStatement):
    """SQL Server CREATE INDEX with typed WITH options."""

    def __init__(
        self,
        dialect: "SQLServerDialect",
        index: "Index",
        table: "Table",
        columns: List[Union[str, "BaseExpression"]],
        unique: bool = False,
        if_not_exists: bool = False,
        index_type: Optional[str] = None,
        where: Optional["SQLPredicate"] = None,
        include: Optional[List[str]] = None,
        tablespace: Optional[str] = None,
        concurrent: bool = False,
        with_options: Optional[SQLServerCreateIndexOptions] = None,
    ):
        super().__init__(
            dialect=dialect,
            index=index,
            table=table,
            columns=columns,
            unique=unique,
            if_not_exists=if_not_exists,
            index_type=index_type,
            where=where,
            include=include,
            tablespace=tablespace,
            concurrent=concurrent,
        )
        self.with_options = with_options
