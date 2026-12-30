# src/rhosocial/activerecord/backend/impl/sqlserver/expression/statements/rename.py
"""SQL Server object rename through ``sp_rename``.

T-SQL has no ``ALTER TABLE ... RENAME COLUMN`` and no ``ALTER TABLE ... RENAME
TO``. Both renames are the ``sp_rename`` stored procedure:

    EXEC sp_rename N'[dbo].[T1].[old_col]', N'new_col', N'COLUMN'
    EXEC sp_rename N'[dbo].[T1]', N'T2', N'OBJECT'

That is a procedure call rather than a DDL clause, which is why this backend
answers ``supports_rename_column`` / ``supports_rename_table`` with ``False``
(core's action vocabulary spells the clauses this server does not have) and
models the real mechanism as this proprietary statement instead. Nothing here
is re-exported from core.

The address of the object being renamed is a value object, not a spelling: the
constructor settles which parts the address has -- three for a column, one for
every other kind, because ``sp_rename`` resolves a column through its table --
and every part is required. The formatter therefore formats fields; it never
reads the address back out of its text.
"""

from typing import Optional, Sequence, Tuple, TYPE_CHECKING

from rhosocial.activerecord.backend.expression.bases.bases import BaseExpression

if TYPE_CHECKING:  # pragma: no cover
    from ...dialect import SQLServerDialect

__all__ = ["RENAME_OBJECT_KINDS", "SQLServerObjectAddress", "SQLServerRenameObjectStatement"]

#: The object kinds Microsoft documents for ``sp_rename``'s third argument.
RENAME_OBJECT_KINDS = ("COLUMN", "OBJECT", "INDEX", "USERDATATYPE", "STATISTICS")

#: The kind whose address is the three-part ``schema.table.column`` form,
#: because ``sp_rename`` reaches a column through the table that holds it.
COLUMN_KIND = "COLUMN"

#: A column address has this many parts, and all of them are required.
COLUMN_ADDRESS_PARTS = ("schema", "table", "column")


class SQLServerObjectAddress:
    """The address ``sp_rename`` resolves the old object through.

    A column is addressed as ``schema.table.column``; every other kind is
    addressed by one opaque name (``schema.table`` for a table, which the
    procedure reads as a name and not as a hierarchy of parts). Which of the
    two an address is follows from the statement's kind and is settled when the
    address is created, so a formatter joins the parts it is handed instead of
    counting separators in text.

    Args:
        parts: The address' parts, in the order they are written.

    Raises:
        ValueError: If no part is supplied, or if any part is not a non-empty
            string.
    """

    def __init__(self, parts: Sequence[str]):
        if not parts:
            raise ValueError("an object address needs at least one part")
        for part in parts:
            if not isinstance(part, str) or not part.strip():
                raise ValueError("every part of an object address must be a non-empty string")
        self.parts: Tuple[str, ...] = tuple(parts)

    @classmethod
    def name(cls, text: str) -> "SQLServerObjectAddress":
        """Address an object by the one name ``sp_rename`` takes for it."""
        return cls((cls.named_part(text, "old_name"),))

    @classmethod
    def column(cls, text: str) -> "SQLServerObjectAddress":
        """Address a column from its documented ``schema.table.column`` spelling."""
        text = cls.named_part(text, "old_name")
        parts = text.split(".")
        if len(parts) != len(COLUMN_ADDRESS_PARTS) or not all(part.strip() for part in parts):
            raise ValueError(
                "sp_rename renames a column through its table: pass the dotted "
                "address 'schema.table.column' as old_name"
            )
        return cls(parts)

    @classmethod
    def for_kind(cls, text: str, kind: str) -> "SQLServerObjectAddress":
        """Address the old object from the spelling and the statement's kind."""
        if kind == COLUMN_KIND:
            return cls.column(text)
        return cls.name(text)

    @staticmethod
    def named_part(value: object, field: str) -> str:
        """Return one name that ``sp_rename`` may be given as an argument."""
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"sp_rename {field} must be a non-empty string")
        return value

    @property
    def dotted(self) -> str:
        """The address as the single argument ``sp_rename`` takes."""
        return ".".join(self.parts)


class SQLServerRenameObjectStatement(BaseExpression):
    """``EXEC sp_rename N'<old>', N'<new>', N'<kind>'``.

    Args:
        dialect: The dialect this statement is bound to; ``None`` is accepted
            and the tree can be formatted later through ``to_sql(dialect)``.
        old_name: The object's current address. ``sp_rename`` wants the full
            dotted address for a column (``schema.table.column``) and just
            ``schema.table`` for a table. It is read into an
            :class:`SQLServerObjectAddress` here, so a misspelled address is
            refused where the statement is created.
        new_name: The new leaf name (not a dotted address).
        kind: ``"COLUMN"`` / ``"OBJECT"`` (and the other documented kinds).
            The word is checked here, in either case, and kept upper-case.

    Raises:
        ValueError: If the kind is not one of :data:`RENAME_OBJECT_KINDS`, if a
            name is not a non-empty string, or if a column rename's old name is
            not the required three-part address.
    """

    KIND_RESERVED = ("SQLServer",)

    def __init__(
        self,
        dialect: Optional["SQLServerDialect"],
        old_name: str,
        new_name: str,
        kind: str = "OBJECT",
    ):
        super().__init__(dialect)
        self.kind = self.checked_kind(kind)
        self.old_address = SQLServerObjectAddress.for_kind(old_name, self.kind)
        self.new_name = SQLServerObjectAddress.named_part(new_name, "new_name")

    @staticmethod
    def checked_kind(kind: object) -> str:
        """Settle the object-kind word, in either case, from the vocabulary."""
        word = kind.upper() if isinstance(kind, str) else kind
        if word not in RENAME_OBJECT_KINDS:
            raise ValueError(
                f"unknown sp_rename object kind {kind!r}; expected one of {RENAME_OBJECT_KINDS}"
            )
        return word

    @property
    def old_name(self) -> str:
        """The old address as ``sp_rename`` takes it."""
        return self.old_address.dotted

    @property
    def format_method(self) -> str:
        """The dialect formatting method that formats this statement."""
        return "format_rename_object_statement"
