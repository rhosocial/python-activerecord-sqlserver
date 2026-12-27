# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/lateral.py
"""SQL Server lateral support: T-SQL spells it as a join form (APPLY).

T-SQL has no ``LATERAL`` table source. The correlated row source is written
as a ``<joined_table>``: ``left { CROSS | OUTER } APPLY right`` (MS docs,
FROM clause plus JOIN, APPLY, PIVOT). APPLY is therefore spelled by the join
clause that places the lateral source on its right side -- never by the
source itself, and never inside a comma list, where a ``table_source`` is
expected.
"""
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts import JoinClause
    from rhosocial.activerecord.backend.expression.sources import LateralExpression


class SQLServerLateralMixin:
    """SQL Server CROSS APPLY / OUTER APPLY (LATERAL) support."""

    #: The group is addressed by the capability the probe names, not by the module spelling.
    __capability_group__ = "lateral_join"
    #: The group's master gate is the probe whose name spells the group.
    __capability_gate__ = True

    def supports_lateral_join(self) -> bool:
        """SQL Server uses CROSS APPLY/OUTER APPLY instead of LATERAL."""
        return True

    def validate_lateral_join_gate(self, expr: object) -> bool:
        """One check: LATERAL (APPLY) joins are available. Returns True or raises."""
        if not self.supports_lateral_join():
            raise UnsupportedFeatureError(
                self.name,  # type: ignore[attr-defined]
                "LATERAL join",
                "Restructure the query with a plain subquery or a CTE instead.",
            )
        return True

    def format_lateral_expression(
        self,
        expr: "LateralExpression",
    ) -> Tuple[str, tuple]:
        """Refuse to render a lateral source on its own.

        The node is a plain row source, and T-SQL has no ``LATERAL`` table
        source for a ``FROM`` list: the correlated source is only legal as the
        right operand of an APPLY join. The join clause around the source
        spells the APPLY -- :meth:`format_join_clause` maps the join type onto
        ``CROSS APPLY`` / ``OUTER APPLY`` -- so a lateral that reaches this
        formatter alone (sole FROM source, or a comma-list item) is refused
        rather than rewritten into SQL the server rejects.
        """
        self.validate_lateral_join_gate(expr)
        raise UnsupportedFeatureError(
            self.name,  # type: ignore[attr-defined]
            "LATERAL table source",
            "SQL Server spells the lateral as a join form: pass the source as "
            "the right side of a JoinClause (CROSS or INNER for CROSS APPLY, "
            "LEFT for OUTER APPLY).",
        )

    def format_join_clause(self, expr: "JoinClause") -> Tuple[str, tuple]:
        """Spell the APPLY around a lateral right side; otherwise join normally.

        A ``JoinClause`` whose right side is a lateral source renders
        ``left CROSS APPLY right`` / ``left OUTER APPLY right`` with the join
        type mapped by member -- CROSS/INNER to CROSS APPLY, LEFT/LEFT_OUTER
        to OUTER APPLY -- and refuses the join forms APPLY has no spelling
        for. Every other right side renders through the generic join
        formatter.
        """
        from rhosocial.activerecord.backend.expression.query_parts.query_parts import JoinType
        from rhosocial.activerecord.backend.expression.sources.query_sources import LateralExpression

        if not isinstance(expr.right_table, LateralExpression):
            return super().format_join_clause(expr)  # type: ignore[misc]

        self.validate_lateral_join_gate(expr)

        if expr.natural:
            raise ValueError(
                f"{self.name}: a NATURAL modifier has no APPLY form; "
                "correlate the applied source to its left relation instead."
            )
        apply_word = {
            JoinType.CROSS: "CROSS APPLY",
            JoinType.INNER: "CROSS APPLY",
            JoinType.JOIN: "CROSS APPLY",
            JoinType.LEFT: "OUTER APPLY",
            JoinType.LEFT_OUTER: "OUTER APPLY",
        }.get(expr.join_type)
        if apply_word is None:
            raise ValueError(
                f"{self.name}: {expr.join_type.name} has no APPLY form; "
                "only CROSS/INNER (CROSS APPLY) and LEFT/LEFT_OUTER (OUTER APPLY) "
                "may place a lateral source."
            )
        if expr.condition is not None or expr.using:
            raise ValueError(
                f"{self.name}: an APPLY join carries no ON/USING clause; "
                "correlate the applied source to its left relation instead."
            )

        all_params: list = []
        left_sql, left_params = expr.left_table.to_sql()
        from rhosocial.activerecord.backend.expression import JoinClause, QueryStatement

        if isinstance(expr.left_table, (QueryStatement, JoinClause)):
            left_sql = f"({left_sql})"
        all_params.extend(left_params)

        # The lateral source itself must not render: T-SQL has no LATERAL
        # table source, so the APPLY operand is spelled here from the node's
        # parts -- the wrapped expression, parenthesised, under the alias the
        # node carries.
        inner_sql, inner_params = expr.right_table.expression.to_sql()
        right_sql = f"({inner_sql})"
        if expr.right_table.alias is not None:
            right_sql += f" AS {self.format_identifier(expr.right_table.alias)}"  # type: ignore[attr-defined]
        all_params.extend(inner_params)

        sql = f"{left_sql} {apply_word} {right_sql}"
        if expr.alias:
            sql = f"({sql}) AS {self.format_identifier(expr.alias)}"  # type: ignore[attr-defined]
        return sql, tuple(all_params)
