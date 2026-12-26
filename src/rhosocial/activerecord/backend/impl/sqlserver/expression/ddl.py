# src/rhosocial/activerecord/backend/impl/sqlserver/expression/ddl.py
"""SQL Server migration-facing DDL surface.

Re-exports base DDL statements/actions and SQL Server-specific DDL statements.
Import migration DDL from this module so migrations stay bound to the SQL Server
backend's own expression namespace.
"""

from rhosocial.activerecord.backend.expression.statements.ddl_table import (
    CreateTableStatement,
    DropTableStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_alter import (
    AlterTableStatement,
    AlterTableAction,
    AlterTableActionType,
    AddColumnAction,
    DropColumnAction,
    AlterColumnAction,
    AddTableConstraintAction,
    DropTableConstraintAction,
    AlterConstraintAction,
    RenameTableAction,
    RenameColumnAction,
    AddIndexAction,
    DropIndexAction,
    ColumnAlterOperation,
)
from rhosocial.activerecord.backend.expression.statements.ddl_index import (
    CreateIndexStatement,
    DropIndexStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_view import (
    CreateViewStatement,
    DropViewStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_schema import (
    CreateSchemaStatement,
    DropSchemaStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_sequence import (
    CreateSequenceStatement,
    DropSequenceStatement,
    AlterSequenceStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_trigger import (
    CreateTriggerStatement,
    DropTriggerStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_function import (
    CreateFunctionStatement,
    DropFunctionStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_database import (
    CreateDatabaseStatement,
    DropDatabaseStatement,
    AlterDatabaseStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_truncate import (
    TruncateStatement,
)
from rhosocial.activerecord.backend.expression.statements.ddl_type import (
    CreateTypeStatement,
    DropTypeStatement,
)

from .statements.create_table import SQLServerCreateTableStatement
from .statements.create_index import (
    SQLServerCreateIndexOptions,
    SQLServerCreateIndexStatement,
)
from .statements.table_options import SQLServerCreateTableOptions
from .statements.rename import SQLServerRenameObjectStatement
from .statements.columnstore import SQLServerColumnstoreIndexStatement
from .statements.alter_index import (
    ALTER_INDEX_ACTIONS,
    SQLServerAlterIndexRebuildOptions,
    SQLServerAlterIndexReorganizeOptions,
    SQLServerAlterIndexResumeOptions,
    SQLServerAlterIndexStatement,
)
from .statements.fulltext import (
    SQLServerCreateFullTextCatalogStatement,
    SQLServerDropFullTextCatalogStatement,
    SQLServerCreateFullTextIndexStatement,
    SQLServerDropFullTextIndexStatement,
)
from .statements.schema import (
    ALTER_SCHEMA_TRANSFER_ENTITY_TYPES,
    SQLServerAlterSchemaTransferStatement,
)
from .functions.spatial import SQLServerCreateSpatialIndexStatement
from .statements.extended_property import SQLServerExtendedPropertyWriteStatement
from .statements.constraint_state import (
    SQLServerCheckConstraintStatement,
    SQLServerNocheckConstraintStatement,
)
from .statements.ddl.routine import (
    SQLServerCreateProcedureStatement,
    SQLServerCreateFunctionStatement,
    SQLServerDropRoutineStatement,
)
from .statements.ddl.trigger import (
    SQLServerCreateTriggerStatement,
    SQLServerDropTriggerStatement,
)
from .statements.ddl.type import (
    SQLServerAliasTypeDefinition,
    SQLServerTableTypeDefinition,
    SQLServerClrTypeDefinition,
    SQLServerDropTypeExpression,
    SQLServerRenameTypeStatement,
)
from .statements.ddl.graph import (
    SQLServerGraphTableKind,
    SQLServerAsGraphTableExpression,
    SQLServerEdgeConstraint,
)
from .operators.alter_column import SQLServerAlterColumn
from .operators.default_constraint import SQLServerAddDefaultConstraintAction
from .objects.index import SQLServerIndexDefinition
from .query_parts.partition import (
    SQLServerPartitionByRangeClause,
    SQLServerPartitionFunctionExpression,
    SQLServerPartitionSchemeExpression,
    SQLServerPartitionFunctionSplitExpression,
    SQLServerPartitionFunctionMergeExpression,
    SQLServerPartitionSchemeNextUsedExpression,
    SQLServerSwitchPartitionExpression,
    SQLServerDropPartitionFunctionExpression,
    SQLServerDropPartitionSchemeExpression,
    SQLServerPartitionRangeDirection,
)

__all__ = [
    "CreateTableStatement",
    "DropTableStatement",
    "TruncateStatement",
    "AlterTableStatement",
    "AlterTableAction",
    "AlterTableActionType",
    "AddColumnAction",
    "DropColumnAction",
    "AlterColumnAction",
    "AddTableConstraintAction",
    "DropTableConstraintAction",
    "AlterConstraintAction",
    "RenameTableAction",
    "RenameColumnAction",
    "AddIndexAction",
    "DropIndexAction",
    "ColumnAlterOperation",
    "CreateIndexStatement",
    "DropIndexStatement",
    "SQLServerCreateIndexOptions",
    "SQLServerCreateIndexStatement",
    "ALTER_INDEX_ACTIONS",
    "SQLServerAlterIndexRebuildOptions",
    "SQLServerAlterIndexReorganizeOptions",
    "SQLServerAlterIndexResumeOptions",
    "SQLServerAlterIndexStatement",
    "CreateViewStatement",
    "DropViewStatement",
    "CreateSchemaStatement",
    "DropSchemaStatement",
    "ALTER_SCHEMA_TRANSFER_ENTITY_TYPES",
    "SQLServerAlterSchemaTransferStatement",
    "CreateSequenceStatement",
    "DropSequenceStatement",
    "AlterSequenceStatement",
    "CreateTriggerStatement",
    "DropTriggerStatement",
    "CreateFunctionStatement",
    "DropFunctionStatement",
    "CreateDatabaseStatement",
    "DropDatabaseStatement",
    "AlterDatabaseStatement",
    "CreateTypeStatement",
    "DropTypeStatement",
    "SQLServerCreateTableStatement",
    "SQLServerCreateTableOptions",
    "SQLServerRenameObjectStatement",
    "SQLServerColumnstoreIndexStatement",
    "SQLServerCreateFullTextCatalogStatement",
    "SQLServerDropFullTextCatalogStatement",
    "SQLServerCreateFullTextIndexStatement",
    "SQLServerDropFullTextIndexStatement",
    "SQLServerCreateSpatialIndexStatement",
    "SQLServerExtendedPropertyWriteStatement",
    "SQLServerCheckConstraintStatement",
    "SQLServerNocheckConstraintStatement",
    "SQLServerCreateProcedureStatement",
    "SQLServerCreateFunctionStatement",
    "SQLServerDropRoutineStatement",
    "SQLServerCreateTriggerStatement",
    "SQLServerDropTriggerStatement",
    "SQLServerAliasTypeDefinition",
    "SQLServerTableTypeDefinition",
    "SQLServerClrTypeDefinition",
    "SQLServerDropTypeExpression",
    "SQLServerRenameTypeStatement",
    "SQLServerGraphTableKind",
    "SQLServerAsGraphTableExpression",
    "SQLServerEdgeConstraint",
    "SQLServerAlterColumn",
    "SQLServerAddDefaultConstraintAction",
    "SQLServerIndexDefinition",
    "SQLServerPartitionByRangeClause",
    "SQLServerPartitionFunctionExpression",
    "SQLServerPartitionSchemeExpression",
    "SQLServerPartitionFunctionSplitExpression",
    "SQLServerPartitionFunctionMergeExpression",
    "SQLServerPartitionSchemeNextUsedExpression",
    "SQLServerSwitchPartitionExpression",
    "SQLServerDropPartitionFunctionExpression",
    "SQLServerDropPartitionSchemeExpression",
    "SQLServerPartitionRangeDirection",
]


