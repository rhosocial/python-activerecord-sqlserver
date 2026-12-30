# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/returning.py
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import ReturningClause
    from ..expression.operators.output import (
        SQLServerOutputDeletedExpression,
        SQLServerOutputInsertedExpression,
    )


class SQLServerReturningMixin:
    """SQL Server OUTPUT clause support for RETURNING."""

    #: This module aggregates the OUTPUT/RETURNING statement options; it answers no single question.
    __capability_kind__ = "container"

    def supports_returning_insert(self) -> bool:
        """SQL Server supports OUTPUT clause for INSERT."""
        return True

    def supports_returning_update(self) -> bool:
        """SQL Server supports OUTPUT clause for UPDATE."""
        return True

    def supports_returning_delete(self) -> bool:
        """SQL Server supports OUTPUT clause for DELETE."""
        return True

    def supports_returning_alias(self) -> bool:
        """SQL Server OUTPUT does not support a clause-level ``AS`` alias."""
        return False

    def supports_returning_wildcard(self) -> bool:
        """SQL Server OUTPUT requires explicit column references."""
        return False

    def supports_returning_into(self) -> bool:
        """SQL Server supports ``OUTPUT ... INTO``."""
        return True

    def format_returning_clause(self, expr: "ReturningClause") -> Tuple[str, tuple]:
        """Render a ReturningClause node as a SQL Server OUTPUT clause.

        The virtual-table prefix defaults to ``INSERTED``. Callers that need
        to choose the prefix explicitly use ``render_returning_clause``.
        """
        return self.render_returning_clause(expr)

    def render_returning_clause(
        self, clause: "ReturningClause", default_table: str = "INSERTED"
    ) -> Tuple[str, tuple]:
        """
        Format RETURNING as OUTPUT clause for SQL Server.

        SQL Server OUTPUT syntax:
        - INSERT: OUTPUT INSERTED.column, INSERTED.column2
        - UPDATE: OUTPUT DELETED.old_column, INSERTED.new_column
        - DELETE: OUTPUT DELETED.column

        Only INSERTED/DELETED virtual-table column references (and raw SQL
        escape hatches) are legal in an OUTPUT list. The prefix for each item
        comes from the expression's own ``table`` attribute when set
        (e.g. ``Column(dialect, "name", table="DELETED")``), otherwise the
        ``default_table`` is used.

        Args:
            clause: The ReturningClause with expressions to output.
            default_table: The default virtual table prefix ("INSERTED" for
                INSERT/UPDATE, "DELETED" for DELETE).

        Raises:
            UnsupportedFeatureError: If the clause requests an alias, a
                wildcard (``AllColumnsWildcard``), or contains a non-column
                expression.
        """
        from rhosocial.activerecord.backend.expression.column_types import ColumnBase
        from rhosocial.activerecord.backend.expression.value_types import (
            AllColumnsWildcard,
            RowCountWildcard,
        )

        # 安全警示（显式边界）：RawSQL 是不安全的转义节点——文本原样嵌入，
        # 无能力门、无序列化往返。这里仅接受调用方显式担保并传入的实例，
        # 本模块绝不构造它，也不把它用作任何默认/夹具表达式。
        # 按宽松入参约定，不要在下面加 isinstance 拒绝；调用方需自行担保文本。
        from rhosocial.activerecord.backend.expression.operators import RawSQL

        if clause.alias:
            raise UnsupportedFeatureError(
                self.name,
                "alias in OUTPUT",
                "SQL Server OUTPUT does not support a clause-level alias.",
            )

        all_params = []
        expr_parts = []

        for expr in clause.expressions:
            # The RETURNING position's wildcard is core's ``AllColumnsWildcard``
            # (spec 4.10.1); ``RowCountWildcard`` belongs to COUNT's argument and
            # has no business in an OUTPUT list either. ``OUTPUT inserted.*``
            # would be this backend's own spelling, but OUTPUT takes explicit
            # column references only, so both classes are refused by name rather
            # than left to fall through to the generic refusal below, which would
            # name neither.
            if isinstance(expr, (AllColumnsWildcard, RowCountWildcard)):
                raise UnsupportedFeatureError(
                    self.name,
                    "wildcard in OUTPUT",
                    "SQL Server OUTPUT requires explicit column references; '*' "
                    "is not supported.",
                )
            if isinstance(expr, ColumnBase):
                prefix = expr.table.upper() if expr.table else default_table
                col_sql = self.format_identifier(expr.name, expr.name_need_quote)
                expr_parts.append(f"{prefix}.{col_sql}")
            elif isinstance(expr, RawSQL):
                # 保留边界：调用方传入的节点，仅拼接其已渲染文本，不引入库内 SQL 文本。
                expr_sql, expr_params = expr.to_sql()
                expr_parts.append(f"{default_table}.{expr_sql}")
                all_params.extend(expr_params)
            else:
                raise UnsupportedFeatureError(
                    self.name,
                    "expressions in OUTPUT",
                    "SQL Server OUTPUT only supports INSERTED/DELETED column "
                    "references.",
                )

        output_sql = f"OUTPUT {', '.join(expr_parts)}"

        if clause.output_into is not None:
            from rhosocial.activerecord.backend.expression.objects import Table

            if isinstance(clause.output_into, Table):
                target_sql, target_params = clause.output_into.to_sql()
            else:
                target_sql, target_params = ", ".join(clause.output_into), ()
            output_sql += f" INTO {target_sql}"
            all_params.extend(target_params)

        return output_sql, tuple(all_params)

    def format_sqlserver_output_inserted_expression(
        self, expr: "SQLServerOutputInsertedExpression"
    ) -> Tuple[str, tuple]:
        """Format an ``INSERTED.column`` reference for an OUTPUT list."""
        return f"INSERTED.{self.format_identifier(expr.column)}", ()

    def format_sqlserver_output_deleted_expression(
        self, expr: "SQLServerOutputDeletedExpression"
    ) -> Tuple[str, tuple]:
        """Format a ``DELETED.column`` reference for an OUTPUT list."""
        return f"DELETED.{self.format_identifier(expr.column)}", ()
