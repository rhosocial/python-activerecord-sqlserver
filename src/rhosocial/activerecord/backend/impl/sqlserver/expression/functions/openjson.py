# src/rhosocial/activerecord/backend/impl/sqlserver/expression/functions/openjson.py
"""OPENJSON expression, re-exported from the canonical row-source module."""

from ..sources.openjson import OpenJsonColumn, SQLServerOpenJsonExpression

__all__ = [
    "OpenJsonColumn",
    "SQLServerOpenJsonExpression",
]
