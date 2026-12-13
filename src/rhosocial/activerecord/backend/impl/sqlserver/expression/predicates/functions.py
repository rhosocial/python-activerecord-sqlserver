# src/rhosocial/activerecord/backend/impl/sqlserver/expression/predicates/functions.py
"""Full-text predicates, re-exported from the canonical function module."""

from ..functions.functions import SQLServerContainsPredicate, SQLServerFreetextPredicate

__all__ = [
    "SQLServerContainsPredicate",
    "SQLServerFreetextPredicate",
]
