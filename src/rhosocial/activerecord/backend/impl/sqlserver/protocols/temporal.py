# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/temporal.py
from typing import Protocol, runtime_checkable


@runtime_checkable
class SQLServerTemporalTableSupport(Protocol):
    def supports_system_versioning(self) -> bool: ...