# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/dql.py
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from .version_constants import SQL_SERVER_2012

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts import LimitOffsetClause

from rhosocial.activerecord.backend.expression import (
    Parameter,
    OrderByClause,
    Subquery,
)
from rhosocial.activerecord.backend.expression.statements import QueryStatement


class SQLServerDQLMixin:
    """SQL Server SELECT / LIMIT / OFFSET formatting."""

    def supports_having_without_group_by(self) -> bool:
        """SQL Server allows HAVING without GROUP BY (one implicit aggregated group)."""
        return True

    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def supports_fetch_with_ties(self) -> bool:
        """SQL Server supports WITH TIES only with TOP, not OFFSET FETCH."""
        return False

    def supports_nulls_first_last(self) -> bool:
        """SQL Server does not support explicit NULLS FIRST/LAST ordering."""
        return False

    def default_nulls_order(self, direction):
        """SQL Server treats NULL as the lowest value (ASC -> FIRST, DESC -> LAST)."""
        from rhosocial.activerecord.backend.expression.query_parts.query_parts import NullsOrder, SortDirection

        direction = SortDirection(direction) if isinstance(direction, str) else direction
        return NullsOrder.LAST if direction == SortDirection.DESC else NullsOrder.FIRST

    def format_limit_offset_clause(self, expr: "LimitOffsetClause") -> Tuple[str, tuple]:
        """Format LIMIT/OFFSET clause for SQL Server using OFFSET FETCH syntax."""
        if expr.with_ties:
            raise UnsupportedFeatureError(
                self.name, "FETCH NEXT ... ROWS WITH TIES",
                "SQL Server supports WITH TIES only with TOP, not OFFSET FETCH."
            )

        if expr.limit is None and expr.offset is None:
            return "", ()

        if self.version < SQL_SERVER_2012:
            raise UnsupportedFeatureError(
                self.name,
                "OFFSET FETCH pagination",
                "SQL Server 2012+ required for OFFSET FETCH. Use ROW_NUMBER() for older versions."
            )

        parts = []

        offset_val = expr.offset if expr.offset is not None else 0
        parts.append(f"OFFSET {offset_val} ROWS")

        if expr.limit is not None:
            parts.append(f"FETCH NEXT {expr.limit} ROWS ONLY")

        return " ".join(parts), ()

    def format_query_statement(self, expr: "QueryStatement") -> Tuple[str, tuple]:
        """Format a complete SELECT query.

        SQL Server refuses OFFSET/FETCH on a query without an ORDER BY. The
        preamble is synthesized as an ``ORDER BY`` *expression* and formatted by
        the generic formatter -- the produced SQL is never patched afterwards,
        because a formatter only concatenates what the clause objects return.
        """
        from ..expression.operators.dml import SQLServerSelectIntoExpression

        # SELECT INTO has no generic node kind: the SQL Server node carries an
        # extra ``select_into_table`` field. Dispatch to its own formatter here
        # so the INTO clause is emitted by the same formatter for both direct
        # calls and ``to_sql()`` on the node.
        if isinstance(expr, SQLServerSelectIntoExpression) and expr.select_into_table:
            return self.format_select_into_statement(expr)
        if expr.limit_offset is None or expr.order_by is not None:
            return super().format_query_statement(expr)
        preamble = OrderByClause(
            self,
            expressions=[
                (
                    Subquery(
                        self, QueryStatement(self, select=[Parameter(self, None)])
                    ),
                    "ASC",
                )
            ],
        )
        ordered = QueryStatement(
            self,
            select=expr.select,
            from_=expr.from_,
            where=expr.where,
            group_by_having=expr.group_by_having,
            order_by=preamble,
            qualify=expr.qualify,
            limit_offset=expr.limit_offset,
            for_update=expr.for_update,
            select_modifier=expr.select_modifier,
        )
        return super().format_query_statement(ordered)
