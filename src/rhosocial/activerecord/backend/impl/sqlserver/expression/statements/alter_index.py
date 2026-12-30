# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/alter_index.py
"""SQL Server ALTER INDEX maintenance statement.

SQL Server maintains indexes with ``ALTER INDEX`` rather than bespoke
per-action statements:

    ALTER INDEX [idx] ON [dbo].[t] REBUILD;
    ALTER INDEX ALL ON [dbo].[t] REORGANIZE;
    ALTER INDEX [idx] ON [dbo].[t] DISABLE;
    ALTER INDEX [idx] ON [dbo].[t] REBUILD WITH (ONLINE = ON, FILLFACTOR = 90);
    ALTER INDEX [idx] ON [dbo].[t] REORGANIZE WITH (LOB_COMPACTION = ON);
    ALTER INDEX [idx] ON [dbo].[t] RESUME;

SQL generation is delegated to the dialect's
``format_alter_index_statement`` formatter.
"""

from dataclasses import dataclass
from typing import Optional, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:
    from ...dialect import SQLServerDialect


ALTER_INDEX_ACTIONS = ("REBUILD", "REORGANIZE", "DISABLE", "RESUME", "PAUSE", "ABORT")

_DATA_COMPRESSION_VALUES = {
    "NONE",
    "ROW",
    "PAGE",
    "COLUMNSTORE",
    "COLUMNSTORE_ARCHIVE",
}

__all__ = [
    "ALTER_INDEX_ACTIONS",
    "SQLServerAlterIndexRebuildOptions",
    "SQLServerAlterIndexReorganizeOptions",
    "SQLServerAlterIndexResumeOptions",
    "SQLServerAlterIndexStatement",
]


@dataclass(frozen=True)
class SQLServerAlterIndexRebuildOptions:
    """Typed WITH options for ``ALTER INDEX ... REBUILD``.

    Only options that can be formatted unambiguously as scalar ``name = value``
    clauses are modeled here. This keeps the formatter deterministic and avoids
    silently emitting SQL Server syntax the dialect does not fully understand.
    """

    online: Optional[bool] = None
    fillfactor: Optional[int] = None
    sort_in_tempdb: Optional[bool] = None
    pad_index: Optional[bool] = None
    maxdop: Optional[int] = None
    data_compression: Optional[str] = None
    allow_row_locks: Optional[bool] = None
    allow_page_locks: Optional[bool] = None
    ignore_dup_key: Optional[bool] = None
    statistics_norecompute: Optional[bool] = None
    resumable: Optional[bool] = None
    max_duration_minutes: Optional[int] = None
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
            ("online", self.online),
            ("sort_in_tempdb", self.sort_in_tempdb),
            ("pad_index", self.pad_index),
            ("allow_row_locks", self.allow_row_locks),
            ("allow_page_locks", self.allow_page_locks),
            ("ignore_dup_key", self.ignore_dup_key),
            ("statistics_norecompute", self.statistics_norecompute),
            ("resumable", self.resumable),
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
        if self.maxdop is not None:
            items.append(f"MAXDOP = {self.maxdop}")
        if self.data_compression is not None:
            items.append(f"DATA_COMPRESSION = {self.data_compression.upper()}")
        if self.xml_compression is not None:
            items.append(f"XML_COMPRESSION = {'ON' if self.xml_compression else 'OFF'}")
        return items


@dataclass(frozen=True)
class SQLServerAlterIndexReorganizeOptions:
    """Typed WITH options for ``ALTER INDEX ... REORGANIZE``."""

    lob_compaction: Optional[bool] = None
    compress_all_row_groups: Optional[bool] = None

    def validate(self) -> None:
        for name, value in (
            ("lob_compaction", self.lob_compaction),
            ("compress_all_row_groups", self.compress_all_row_groups),
        ):
            if value is not None and not isinstance(value, bool):
                raise TypeError(f"{name} must be a bool")

    def to_with_items(self) -> list[str]:
        self.validate()
        items: list[str] = []
        if self.lob_compaction is not None:
            items.append(f"LOB_COMPACTION = {'ON' if self.lob_compaction else 'OFF'}")
        if self.compress_all_row_groups is not None:
            items.append(
                f"COMPRESS_ALL_ROW_GROUPS = {'ON' if self.compress_all_row_groups else 'OFF'}"
            )
        return items


@dataclass(frozen=True)
class SQLServerAlterIndexResumeOptions:
    """Typed WITH options for ``ALTER INDEX ... RESUME``."""

    max_duration_minutes: Optional[int] = None

    def validate(self) -> None:
        if self.max_duration_minutes is not None:
            if isinstance(self.max_duration_minutes, bool) or not isinstance(self.max_duration_minutes, int):
                raise TypeError("max_duration_minutes must be an integer")
            if self.max_duration_minutes < 0:
                raise ValueError("max_duration_minutes must be >= 0")

    def to_with_items(self) -> list[str]:
        self.validate()
        items: list[str] = []
        if self.max_duration_minutes is not None:
            items.append(f"MAX_DURATION = {self.max_duration_minutes} MINUTES")
        return items


class SQLServerAlterIndexStatement(BaseExpression):
    """SQL Server ``ALTER INDEX ...`` statement.

    Attributes:
        index_name: Index name, or ``ALL`` to target every index on the table.
        table_name: Table that owns the index.
        action: One of ``REBUILD``, ``REORGANIZE``, ``DISABLE``, ``RESUME``,
            ``PAUSE``, ``ABORT``.
        schema: Optional schema qualifier for the table.
        partition: Optional partition number to maintain a single partition.
        rebuild_options: Typed WITH options for REBUILD.
        reorganize_options: Typed WITH options for REORGANIZE.
        resume_options: Typed WITH options for RESUME.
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
        rebuild_options: Optional[SQLServerAlterIndexRebuildOptions] = None,
        reorganize_options: Optional[SQLServerAlterIndexReorganizeOptions] = None,
        resume_options: Optional[SQLServerAlterIndexResumeOptions] = None,
    ):
        super().__init__(dialect)
        self.index_name = index_name
        self.table_name = table_name
        self.action = action
        self.schema = schema
        self.partition = partition
        self.rebuild_options = rebuild_options
        self.reorganize_options = reorganize_options
        self.resume_options = resume_options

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
            if action in ("DISABLE", "RESUME", "PAUSE", "ABORT"):
                raise ValueError(f"PARTITION is not valid with {action}")
        if action in ("RESUME", "PAUSE", "ABORT"):
            if isinstance(self.index_name, str) and self.index_name.strip().upper() == "ALL":
                raise ValueError(f"ALL is not valid with {action}")
        if self.rebuild_options is not None:
            if action != "REBUILD":
                raise ValueError("rebuild_options are only valid with REBUILD")
            self.rebuild_options.validate()
        if self.reorganize_options is not None:
            if action != "REORGANIZE":
                raise ValueError("reorganize_options are only valid with REORGANIZE")
            self.reorganize_options.validate()
        if self.resume_options is not None:
            if action != "RESUME":
                raise ValueError("resume_options are only valid with RESUME")
            self.resume_options.validate()

    @property
    def format_method(self) -> str:
        """The dialect formatter that formats this ALTER INDEX statement."""
        return "format_alter_index_statement"
