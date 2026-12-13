# src/rhosocial/activerecord/backend/impl/sqlserver/functions/datetime.py
"""
SQL Server datetime function factories.

Functions: eomonth, datefromparts, datetime2fromparts, datediff_big
"""

from typing import Union, Any, Optional, TYPE_CHECKING

from rhosocial.activerecord.backend.expression import bases
from rhosocial.activerecord.backend.expression.column_types import Column
from rhosocial.activerecord.backend.expression.functions import FunctionCall
from rhosocial.activerecord.backend.expression.value_types import Parameter

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.dialect import SQLDialectBase
    from ..dialect import SQLServerDialect


def _convert_to_expression(
    dialect: "SQLDialectBase",
    expr: Union[str, "bases.BaseExpression"],
    handle_numeric_literals: bool = True,
) -> "bases.BaseExpression":
    """Convert an input value to a BaseExpression."""
    if isinstance(expr, bases.BaseExpression):
        return expr
    elif handle_numeric_literals and isinstance(expr, (int, float)):
        return Parameter(dialect, expr)
    else:
        return Column(dialect, expr)


def eomonth(
    dialect: "SQLServerDialect",
    date: Union[str, "bases.BaseExpression"],
    month_offset: Optional[int] = None,
) -> "FunctionCall":
    """Creates an EOMONTH function call (SQL Server 2012+)."""
    date_expr = _convert_to_expression(dialect, date)
    
    if month_offset is not None:
        offset = Parameter(dialect, month_offset)
        return FunctionCall(dialect, "EOMONTH", [date_expr, offset])
    
    return FunctionCall(dialect, "EOMONTH", [date_expr])


def datefromparts(
    dialect: "SQLServerDialect",
    year: int,
    month: int,
    day: int,
) -> "FunctionCall":
    """Creates a DATEFROMPARTS function call (SQL Server 2012+)."""
    return FunctionCall(
        dialect,
        "DATEFROMPARTS",
        [Parameter(dialect, year), Parameter(dialect, month), Parameter(dialect, day)],
    )


def datetime2fromparts(
    dialect: "SQLServerDialect",
    year: int,
    month: int,
    day: int,
    hour: int,
    minute: int,
    second: int,
    fractions: int = 0,
    precision: Optional[int] = None,
) -> "FunctionCall":
    """Creates a DATETIME2FROMPARTS function call (SQL Server 2012+)."""
    args = [
        Parameter(dialect, year),
        Parameter(dialect, month),
        Parameter(dialect, day),
        Parameter(dialect, hour),
        Parameter(dialect, minute),
        Parameter(dialect, second),
        Parameter(dialect, fractions),
    ]
    
    if precision is not None:
        args.append(Parameter(dialect, precision))
    
    return FunctionCall(dialect, "DATETIME2FROMPARTS", args)


def timefromparts(
    dialect: "SQLServerDialect",
    hour: int,
    minute: int,
    second: int,
    fractions: int = 0,
    precision: Optional[int] = None,
) -> "FunctionCall":
    """Creates a TIMEFROMPARTS function call (SQL Server 2012+)."""
    args = [
        Parameter(dialect, hour),
        Parameter(dialect, minute),
        Parameter(dialect, second),
        Parameter(dialect, fractions),
    ]
    
    if precision is not None:
        args.append(Parameter(dialect, precision))
    
    return FunctionCall(dialect, "TIMEFROMPARTS", args)


def datediff_big(
    dialect: "SQLServerDialect",
    start_date: Union[str, "bases.BaseExpression"],
    end_date: Union[str, "bases.BaseExpression"],
    datepart: str,
) -> "FunctionCall":
    """Creates a DATEDIFF_BIG function call (SQL Server 2016+)."""
    start_expr = _convert_to_expression(dialect, start_date)
    end_expr = _convert_to_expression(dialect, end_date)
    part = Parameter(dialect, datepart)
    
    return FunctionCall(dialect, "DATEDIFF_BIG", [part, start_expr, end_expr])