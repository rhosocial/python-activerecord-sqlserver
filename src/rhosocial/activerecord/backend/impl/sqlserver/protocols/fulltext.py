# src/rhosocial/activerecord/backend/impl/sqlserver/protocols/fulltext.py
"""SQL Server full-text search capability contract.

The ``format_*`` half is the per-node formatter every statement in
``expression.statements.fulltext`` dispatches through.
"""

from typing import TYPE_CHECKING, Optional, Protocol, Tuple, runtime_checkable

if TYPE_CHECKING:
    from ..expression.statements.fulltext import (
        SQLServerCreateFullTextCatalogStatement,
        SQLServerCreateFullTextIndexStatement,
        SQLServerDropFullTextCatalogStatement,
        SQLServerDropFullTextIndexStatement,
    )


@runtime_checkable
class SQLServerFullTextSearchSupport(Protocol):
    def supports_fulltext_catalog(self) -> bool: ...
    def format_create_full_text_catalog_statement(
        self, expr: "SQLServerCreateFullTextCatalogStatement"
    ) -> Tuple[str, tuple]: ...
    def format_drop_full_text_catalog_statement(
        self, expr: "SQLServerDropFullTextCatalogStatement"
    ) -> Tuple[str, tuple]: ...
    def format_create_full_text_index_statement(
        self, expr: "SQLServerCreateFullTextIndexStatement"
    ) -> Tuple[str, tuple]: ...
    def format_drop_full_text_index_statement(
        self, expr: "SQLServerDropFullTextIndexStatement"
    ) -> Tuple[str, tuple]: ...
    def format_containstable_function(
        self, table: str, column: str, search_string: str, top_n: Optional[int] = None
    ) -> Tuple[str, tuple]: ...