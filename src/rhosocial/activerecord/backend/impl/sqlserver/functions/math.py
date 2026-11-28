# src/rhosocial/activerecord/backend/impl/sqlserver/functions/math.py
"""
SQL Server math function factories.

Functions: round_, pow, power, sqrt, mod, ceil, floor, trunc
"""

from typing import Union, Optional, TYPE_CHECKING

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


def round_(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
    digits: Optional[int] = None,
) -> "FunctionCall":
    """Creates a ROUND function call."""
    args = [_convert_to_expression(dialect, value)]
    if digits is not None:
        args.append(Parameter(dialect, digits))
    return FunctionCall(dialect, "ROUND", args)


def pow(
    dialect: "SQLServerDialect",
    base: Union[str, "bases.BaseExpression"],
    exponent: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a POWER function call (SQL Server equivalent of POW)."""
    return FunctionCall(
        dialect,
        "POWER",
        [_convert_to_expression(dialect, base), _convert_to_expression(dialect, exponent)],
    )


def power(
    dialect: "SQLServerDialect",
    base: Union[str, "bases.BaseExpression"],
    exponent: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a POWER function call."""
    return FunctionCall(
        dialect,
        "POWER",
        [_convert_to_expression(dialect, base), _convert_to_expression(dialect, exponent)],
    )


def sqrt(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a SQRT function call."""
    return FunctionCall(dialect, "SQRT", [_convert_to_expression(dialect, value)])


def mod(
    dialect: "SQLServerDialect",
    dividend: Union[str, "bases.BaseExpression"],
    divisor: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a MOD function call (SQL Server uses the % operator)."""
    return FunctionCall(
        dialect,
        "MOD",
        [_convert_to_expression(dialect, dividend), _convert_to_expression(dialect, divisor)],
    )


def ceil(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a CEILING function call (SQL Server equivalent of CEIL)."""
    return FunctionCall(dialect, "CEILING", [_convert_to_expression(dialect, value)])


def floor(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
) -> "FunctionCall":
    """Creates a FLOOR function call."""
    return FunctionCall(dialect, "FLOOR", [_convert_to_expression(dialect, value)])


def trunc(
    dialect: "SQLServerDialect",
    value: Union[str, "bases.BaseExpression"],
    digits: Optional[int] = None,
) -> "FunctionCall":
    """Creates a TRUNC function call (approximation; SQL Server has no TRUNC)."""
    args = [_convert_to_expression(dialect, value)]
    if digits is not None:
        args.append(Parameter(dialect, digits))
    return FunctionCall(dialect, "TRUNC", args)
