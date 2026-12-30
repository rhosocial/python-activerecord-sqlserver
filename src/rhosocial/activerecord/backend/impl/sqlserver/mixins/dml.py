# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/dml.py
from typing import Any, List, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.objects import Table

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.statements import (
        InsertStatement,
        UpdateStatement,
        DeleteStatement,
    )


class SQLServerDMLMixin:
    """SQL Server INSERT / UPDATE / DELETE statement formatting."""

    #: This module aggregates statement kinds; it answers no single question.
    __capability_kind__ = "container"

    def format_insert_statement(self, expr: "InsertStatement") -> Tuple[str, tuple]:
        """
        Format INSERT statement with SQL Server-specific options.

        SQL Server supports:
        - OUTPUT clause for returning inserted rows
        - INSERT TOP (n) for limiting rows
        - DEFAULT VALUES

        Raises:
            TypeError: ``expr.into`` is not a Table. A view or a sequence handed
                here would format as a well-formed ``INSERT INTO`` over that
                object's name.
        """
        if not isinstance(expr.into, Table):
            raise TypeError(
                f"InsertStatement.into must be a Table, "
                f"got {type(expr.into).__name__}"
            )
        if expr.on_conflict:
            # SQL Server has no ON CONFLICT clause; upsert is MERGE. Go through
            # the shared clause formatter so the refusal is the gate's reason,
            # not a silently dropped clause.
            self.format_on_conflict_clauses(expr)
        if self.strict_validation:
            expr.validate(strict=True)

        all_params: List[Any] = []

        table_sql, table_params = expr.into.to_sql()
        all_params.extend(table_params)

        parts = ["INSERT INTO", table_sql]

        if expr.columns:
            columns_sql = "(" + ", ".join([self.format_identifier(c) for c in expr.columns]) + ")"
            parts.append(columns_sql)

        # Add OUTPUT clause before VALUES/SELECT (SQL Server requirement)
        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            parts.append(returning_sql)
            all_params.extend(returning_params)

        from rhosocial.activerecord.backend.expression.statements import (
            DefaultValuesSource,
            ValuesSource,
            SelectSource,
        )

        if isinstance(expr.source, DefaultValuesSource):
            parts.append("DEFAULT VALUES")
        elif isinstance(expr.source, ValuesSource):
            # The core owns the per-cell decision an INSERT's VALUES list
            # turns on: an expression formats through its own to_sql(), a
            # bare host value becomes a bind parameter directly (core
            # 8e2e4d82). Re-implementing the loop here is what used to make
            # a bare scalar cell fail instead of bind.
            values_sql, values_params = self.format_insert_values_source(expr.source)
            parts.append(values_sql)
            all_params.extend(values_params)
        elif isinstance(expr.source, SelectSource):
            s_sql, s_params = expr.source.select_query.to_sql()
            parts.append(s_sql)
            all_params.extend(s_params)

        sql = " ".join(parts)

        return sql, tuple(all_params)

    def format_update_statement(self, expr: "UpdateStatement") -> Tuple[str, tuple]:
        """Format UPDATE statement with OUTPUT clause support.

        Raises:
            TypeError: ``expr.table`` is not a Table. A view handed here would
                format as a well-formed ``UPDATE`` over that view's name.
        """
        if not isinstance(expr.table, Table):
            raise TypeError(
                f"UpdateStatement.table must be a Table, "
                f"got {type(expr.table).__name__}"
            )
        if self.strict_validation:
            expr.validate(strict=True)

        all_params: List[Any] = []

        table_sql, table_params = expr.table.to_sql()
        all_params.extend(table_params)

        parts = ["UPDATE", table_sql]

        set_parts = []
        for col, val in expr.assignments.items():
            col_sql = self.format_identifier(col)
            val_sql, val_params = val.to_sql()
            set_parts.append(f"{col_sql} = {val_sql}")
            all_params.extend(val_params)
        parts.append("SET " + ", ".join(set_parts))

        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(expr.returning)
            parts.append(returning_sql)
            all_params.extend(returning_params)

        if expr.where:
            where_sql, where_params = expr.where.to_sql()
            parts.append(where_sql)
            all_params.extend(where_params)

        return " ".join(parts), tuple(all_params)

    def format_delete_statement(self, expr: "DeleteStatement") -> Tuple[str, tuple]:
        """Format DELETE statement with OUTPUT clause support.

        Raises:
            TypeError: An entry of ``expr.tables`` is not a Table. Any other
                object kind would have its own name formatted as a delete
                target.
        """
        for _table in expr.tables or ():
            if not isinstance(_table, Table):
                raise TypeError(
                    f"DeleteStatement.tables must hold Table instances, "
                    f"got {type(_table).__name__}"
                )
        if self.strict_validation:
            expr.validate(strict=True)

        all_params: List[Any] = []

        # DeleteStatement has .tables (list), not .table
        if expr.tables:
            table_refs = []
            for tbl in expr.tables:
                tbl_sql, tbl_params = tbl.to_sql()
                table_refs.append(tbl_sql)
                all_params.extend(tbl_params)
            table_sql = ", ".join(table_refs)
        else:
            table_sql = ""

        parts = ["DELETE FROM", table_sql]

        if expr.returning:
            returning_sql, returning_params = self.format_returning_clause(
                expr.returning, "DELETED"
            )
            parts.append(returning_sql)
            all_params.extend(returning_params)

        if expr.where:
            where_sql, where_params = expr.where.to_sql()
            parts.append(where_sql)
            all_params.extend(where_params)

        return " ".join(parts), tuple(all_params)
