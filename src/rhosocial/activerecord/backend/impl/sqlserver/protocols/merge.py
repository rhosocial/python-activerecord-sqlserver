# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/merge.py
from typing import Protocol, runtime_checkable


@runtime_checkable
class SQLServerMergeSupport(Protocol):
    def supports_merge_output(self) -> bool: ...
    def supports_merge_holdlock(self) -> bool: ...