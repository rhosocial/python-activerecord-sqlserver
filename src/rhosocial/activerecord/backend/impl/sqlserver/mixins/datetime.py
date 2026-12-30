# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/datetime.py
from typing import Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
from .version_constants import SQL_SERVER_2016

if TYPE_CHECKING:  # pragma: no cover
    from rhosocial.activerecord.backend.expression.functions.datetime import (
        CurrentDateFunction,
        CurrentTimeFunction,
        DateTruncExpression,
        DatetimeAddExpression,
        DatetimeDiffExpression,
        DatetimeSubtractExpression,
        IntervalExpression,
        NowFunction,
        SecondsBetweenExpression,
    )


class SQLServerDateTimeMixin:
    """SQL Server datetime function implementations (DATEADD, DATEDIFF, DATETRUNC)."""

    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def format_now_function(self, expr: "NowFunction") -> Tuple[str, tuple]:
        """``NOW()`` in T-SQL is ``SYSDATETIME()``.

        A precision argument has no spelling here -- ``SYSDATETIME()`` takes
        none -- so it is refused rather than silently dropped.
        """
        if expr.precision is not None:
            raise UnsupportedFeatureError(
                self.name,
                "NOW with a precision",
                "SYSDATETIME() takes no precision argument.",
            )
        return self.apply_alias("SYSDATETIME()", (), expr)

    def format_current_date_function(self, expr: "CurrentDateFunction") -> Tuple[str, tuple]:
        """``CURRENT_DATE`` in T-SQL is ``CAST(GETDATE() AS DATE)``.

        A precision argument has no spelling here, so it is refused rather
        than silently dropped.
        """
        if expr.precision is not None:
            raise UnsupportedFeatureError(
                self.name,
                "CURRENT_DATE with a precision",
                "CAST(GETDATE() AS DATE) takes no precision argument.",
            )
        return self.apply_alias("CAST(GETDATE() AS DATE)", (), expr)

    def format_current_time_function(self, expr: "CurrentTimeFunction") -> Tuple[str, tuple]:
        """``CURRENT_TIME`` in T-SQL is ``CAST(GETDATE() AS TIME)``.

        A precision argument has no spelling here, so it is refused rather
        than silently dropped.
        """
        if expr.precision is not None:
            raise UnsupportedFeatureError(
                self.name,
                "CURRENT_TIME with a precision",
                "CAST(GETDATE() AS TIME) takes no precision argument.",
            )
        return self.apply_alias("CAST(GETDATE() AS TIME)", (), expr)

    def format_date_trunc_expression(self, expr: "DateTruncExpression") -> Tuple[str, tuple]:
        source_sql, source_params = expr.source.to_sql()
        field = expr.field.value.upper()
        if field in {"YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND"}:
            sql = f"DATETRUNC({field}, {source_sql})"
        else:
            raise UnsupportedFeatureError(self.name, f"date_trunc({expr.field.value})")
        return self.apply_alias(sql, source_params, expr)

    def format_interval_expression(self, expr: "IntervalExpression") -> Tuple[str, tuple]:
        raise UnsupportedFeatureError(
            self.name,
            "standalone INTERVAL expression",
            "Use date_add() or date_sub() for SQL Server date arithmetic.",
        )

    def format_datetime_add_expression(self, expr: "DatetimeAddExpression") -> Tuple[str, tuple]:
        source_sql, source_params = expr.source.to_sql()
        unit = expr.interval.unit.value.upper()
        sql = f"DATEADD({unit}, {self.p()}, {source_sql})"
        return self.apply_alias(
            sql, (expr.interval.value,) + source_params, expr
        )

    def format_datetime_subtract_expression(self, expr: "DatetimeSubtractExpression") -> Tuple[str, tuple]:
        source_sql, source_params = expr.source.to_sql()
        unit = expr.interval.unit.value.upper()
        sql = f"DATEADD({unit}, {self.p()}, {source_sql})"
        return self.apply_alias(
            sql, (-expr.interval.value,) + source_params, expr
        )

    def format_datetime_diff_expression(self, expr: "DatetimeDiffExpression") -> Tuple[str, tuple]:
        start_sql, start_params = expr.start.to_sql()
        end_sql, end_params = expr.end.to_sql()
        sql = f"DATEDIFF({expr.unit.value.upper()}, {start_sql}, {end_sql})"
        return self.apply_alias(sql, start_params + end_params, expr)

    def format_seconds_between_expression(self, expr: "SecondsBetweenExpression") -> Tuple[str, tuple]:
        """Format signed seconds as ``DATEDIFF_BIG`` milliseconds over 1000.0.

        ``DATEDIFF_BIG`` counts the millisecond boundaries crossed from the
        first instant to the second, so ``end`` before ``start`` is already a
        negative count and no sign correction is needed. ``BIG`` rather than
        plain ``DATEDIFF`` because a millisecond count overflows ``int`` after
        roughly 24 days, and a span between two timestamps is routinely longer;
        it has been available since SQL Server 2016.

        Dividing by ``1000.0`` keeps the millisecond part rather than truncating
        to whole seconds. A second is stored with sub-millisecond precision in
        ``datetime2``, but ``DATEDIFF_BIG`` counts milliseconds, so the formatted
        value is exact to a millisecond and the finer part is the engine's
        rounding, not this node's.

        The SQL writes ``start`` before ``end`` -- that is the argument order
        ``DATEDIFF_BIG`` takes -- so the parameters are collected in that order.
        """
        if self.version < SQL_SERVER_2016:
            raise UnsupportedFeatureError(
                self.name,
                "seconds_between(start, end)",
                "DATEDIFF_BIG requires SQL Server 2016 or later.",
            )
        start_sql, start_params = expr.start.to_sql()
        end_sql, end_params = expr.end.to_sql()
        sql = f"DATEDIFF_BIG(MILLISECOND, {start_sql}, {end_sql}) / 1000.0"
        return self.apply_alias(sql, start_params + end_params, expr)
