# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/indexed_view.py
from typing import Protocol, runtime_checkable


@runtime_checkable
class SQLServerIndexedViewSupport(Protocol):
    def supports_indexed_view(self) -> bool: ...