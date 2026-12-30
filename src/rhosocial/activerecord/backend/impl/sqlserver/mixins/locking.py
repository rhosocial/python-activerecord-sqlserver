# src/rhosocial/activerecord/backend/impl/sqlserver/mixins/locking.py
from typing import Tuple, TYPE_CHECKING

from .version_constants import SQL_SERVER_2019

if TYPE_CHECKING:
    from rhosocial.activerecord.backend.expression.query_parts import ForUpdateClause
    from ..expression.query_parts.locking import SQLServerTableHintClause


class SQLServerLockingMixin:
    """SQL Server locking (table hints) capability and formatting."""

    #: No group-level master gate: each member probe answers its own question.
    __capability_gate__ = False

    def supports_for_update(self) -> bool:
        """SQL Server supports FOR UPDATE via table hints."""
        return True

    def supports_for_update_skip_locked(self) -> bool:
        """SQL Server 2019+ supports READPAST with UPDLOCK."""
        return self.version_at_least(SQL_SERVER_2019)

    def supports_for_update_nowait(self) -> bool:
        """SQL Server has no ``FOR UPDATE NOWAIT``; the flag is refused.

        Locking is formatted as table hints. The backend does not translate the
        flag to the ``NOWAIT`` table hint, so answering ``True`` here would
        promise a statement this formatter never formats -- the flag would be
        dropped and the caller would wait exactly when they asked not to.
        """
        return False

    def supports_for_update_of(self) -> bool:
        """SQL Server has no ``FOR UPDATE OF`` clause.

        The dialect has no place to name locked columns, so a column list is
        refused rather than silently dropped: dropping it would widen the lock
        to every row the statement selects.
        """
        return False

    def format_for_update_clause(self, expr: "ForUpdateClause") -> Tuple[str, tuple]:
        """Format FOR UPDATE for SQL Server using table hints.

        SQL Server does not support FOR UPDATE syntax. Instead, locking
        is achieved through table hints: WITH (UPDLOCK, ROWLOCK) etc.

        Every modifier the clause carries is gated on its own probe: a flag the
        caller set either appears in the formatted hints or is refused here. None
        is dropped silently, because a dropped ``NOWAIT`` waits and a dropped
        ``OF`` lock list locks more rows than the caller asked for.
        """
        from rhosocial.activerecord.backend.dialect.exceptions import UnsupportedFeatureError
        from rhosocial.activerecord.backend.expression import LockStrength

        if expr.strength != LockStrength.UPDATE:
            # The phrase, not the artifact word: a refusal names what SQL would
            # have said, and the artifact word is a serialization detail that
            # means nothing to whoever reads the error.
            raise UnsupportedFeatureError(
                self.name, f"{expr.strength.phrase} (unsupported lock strength)"
            )

        if expr.nowait and not self.supports_for_update_nowait():
            raise UnsupportedFeatureError(self.name, "FOR UPDATE NOWAIT")

        if expr.of_columns and not self.supports_for_update_of():
            raise UnsupportedFeatureError(self.name, "FOR UPDATE OF")

        all_params: list = []

        sql_parts = ["WITH (UPDLOCK, ROWLOCK)"]

        if expr.skip_locked:
            if not self.supports_for_update_skip_locked():
                raise UnsupportedFeatureError(self.name, "FOR UPDATE SKIP LOCKED")
            sql_parts[0] = "WITH (UPDLOCK, ROWLOCK, READPAST)"

        return " ".join(sql_parts), tuple(all_params)

    def format_sqlserver_table_hint_clause(
        self, expr: "SQLServerTableHintClause"
    ) -> Tuple[str, tuple]:
        """Format a ``WITH (hint, ...)`` table hint clause.

        The clause holds hint *values* -- each is a word, not a node -- so the
        formatter reads ``name`` off each one rather than asking it to format
        itself.

        An empty clause formats as the empty string: the clause is a suffix on a
        table reference, and "no hints" means there is nothing to append.
        """
        if not expr.hints:
            return "", ()
        return f"WITH ({', '.join(hint.name for hint in expr.hints)})", ()
