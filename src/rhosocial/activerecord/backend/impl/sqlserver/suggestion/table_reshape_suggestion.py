# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/table_reshape_suggestion.py
"""SQL Server's table-reshape plan: shadow create, batched copy, sequential swap.

SQL Server has no single in-place statement that respells a table's column,
index and constraint set.  A reshape therefore creates a staging table from the
caller's full ``CREATE TABLE`` declaration, copies the rows in ``INSERT ...
SELECT`` batches the ActiveRecord layer creates, and swaps the names with two
``sp_rename`` calls:

    EXEC sp_rename N'dbo.t', N't__backup', N'OBJECT'
    EXEC sp_rename N'dbo.t__staging', N't', N'OBJECT'

The two renames open a ``sequential_window``: after the first call the old name
is held by the backup and the staging table is not visible yet, so no reader or
writer may touch the table between them.  ``ALTER TABLE ... REBUILD`` only
rebuilds a memory-optimized table's storage; it cannot apply a new column or
index shape, so a native request is refused rather than faked.  A partition
target is an ``ALTER TABLE ... SWITCH`` statement, and a copy that preserves
generated keys opens ``SET IDENTITY_INSERT`` on the target table.

Every reported step carries the expression that executes it, and every swap or
copy sub-answer carries its own executable payload.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, List

from ....expression import BaseExpression
from ....expression.objects import SchemaObject, Table
from ....expression.operators import RawSQL
from ....expression.statements import (
    ColumnPrimaryKeyConstraint,
    CreateTableStatement,
    IdentityClause,
    TablePrimaryKeyConstraint,
)
from ....suggestion import (
    ChangePointFallback,
    DataCopyRequest,
    DataCopyRoute,
    DataCopySuggestion,
    DependentsPolicy,
    IdentityPolicy,
    ReshapeMode,
    ReshapeRoute,
    ReshapeStep,
    ReshapeStepRole,
    ReshapeStrategy,
    SuggestionAnswerStatus,
    SuggestionValueState,
    SwapStrategy,
    TableReshapeRequest,
    TableReshapeSuggestion,
    TableSwapRequest,
    TableSwapSuggestion,
    dialect_transactional_ddl,
    suggestion_property_reports,
)
from ..expression.query_parts.partition import SQLServerSwitchPartitionExpression
from ..expression.statements.rename import SQLServerRenameObjectStatement

__all__ = ["SQLServerTableReshapeSuggestionMixin"]


def _schema_of(value: Any) -> str:
    """The schema a declared table reference carries, or SQL Server's default."""
    return (value.schema_name if isinstance(value, SchemaObject) else None) or "dbo"


class SQLServerTableReshapeSuggestionMixin:
    """Answer reshape, swap and copy for SQL Server's shadow route."""

    def suggest_table_swap(self, request: TableSwapRequest) -> TableSwapSuggestion:
        if request.table is not None and not isinstance(request.table, Table):
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="a replace swap needs an expression Table reference for the old table",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        final_name = request.resolved_final_name
        if final_name == request.staging_name:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="the staging and final names must differ; sp_rename cannot rename a table onto itself",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        transactional = dialect_transactional_ddl(self)
        if request.require_atomic and not transactional:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason=(
                    "this server cannot roll back a pair of sp_rename calls, and the "
                    "request requires an atomic swap"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
            )

        if request.table is None:
            statement = SQLServerRenameObjectStatement(
                self,
                f"dbo.{request.staging_name}",
                final_name,
                "OBJECT",
            )
            rollback = SQLServerRenameObjectStatement(
                self,
                f"dbo.{final_name}",
                request.staging_name,
                "OBJECT",
            )
            step = ReshapeStep(ReshapeStepRole.SWAP_AFTER, statement, target=final_name)
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                strategy=SwapStrategy.SEQUENTIAL_WINDOW,
                atomic=transactional,
                window=(
                    "the single sp_rename publishes the staging table under its final "
                    "name; before it commits the final name resolves to nothing"
                ),
                steps=(step,),
                statements=(statement,),
                rollback_statements=(rollback,),
            )

        table = request.table
        schema = _schema_of(table)
        if final_name != table.name and table.name in (request.staging_name, request.backup_name):
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason=(
                    "the staging or backup name collides with the old table name a "
                    "final rename must free"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        names = {request.staging_name, request.backup_name, final_name}
        if len(names) != 3:
            return TableSwapSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                strategy=SwapStrategy.UNSUPPORTED,
                reason="staging, backup and the final table must all have distinct names",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )

        to_backup = SQLServerRenameObjectStatement(
            self,
            f"{schema}.{table.name}",
            request.backup_name,
            "OBJECT",
        )
        to_final = SQLServerRenameObjectStatement(
            self,
            f"{schema}.{request.staging_name}",
            final_name,
            "OBJECT",
        )
        back_to_staging = SQLServerRenameObjectStatement(
            self,
            f"{schema}.{final_name}",
            request.staging_name,
            "OBJECT",
        )
        backup_to_old = SQLServerRenameObjectStatement(
            self,
            f"{schema}.{request.backup_name}",
            table.name,
            "OBJECT",
        )
        before = ReshapeStep(ReshapeStepRole.SWAP_BEFORE, to_backup, target=request.backup_name)
        after = ReshapeStep(ReshapeStepRole.SWAP_AFTER, to_final, target=final_name)
        return TableSwapSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            strategy=SwapStrategy.SEQUENTIAL_WINDOW,
            atomic=transactional,
            window=(
                "the window spans the two sp_rename calls: after the first the old "
                "name is held by the backup and the staging table is not visible; no "
                "reader, writer or dependent DDL may run until the second completes"
            ),
            steps=(before, after),
            statements=(to_backup, to_final),
            rollback_statements=(back_to_staging, backup_to_old),
        )

    def suggest_data_copy(self, request: DataCopyRequest) -> DataCopySuggestion:
        if not isinstance(request.source, Table) or not isinstance(request.target, Table):
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason="a copy needs expression Table references on both sides",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
            )
        if request.online:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "SQL Server has no change-capture stream that keeps a table "
                    "writable while its rows move into a staging table"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
            )
        if request.target_partition is not None:
            if not self.supports_table_partitioning() or not self.supports_exchange_partition():
                return DataCopySuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    route=DataCopyRoute.UNSUPPORTED,
                    reason=(
                        "this server edition has no ALTER TABLE ... SWITCH PARTITION; "
                        "a partition target cannot be exchanged"
                    ),
                    alternatives=(
                        ChangePointFallback.OTHER_CLAUSE,
                        ChangePointFallback.MIGRATION,
                    ),
                )
            if request.source.name == request.target.name:
                return DataCopySuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    route=DataCopyRoute.UNSUPPORTED,
                    reason="SWITCH cannot move a table's storage onto itself",
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                )
            source_partition = None
            target_partition = None
            if isinstance(request.target_partition, int):
                target_partition = request.target_partition
            elif isinstance(request.target_partition, Mapping):
                source_partition = request.target_partition.get("source_partition")
                target_partition = request.target_partition.get("target_partition")
                if target_partition is None:
                    target_partition = request.target_partition.get("partition")
            else:
                params = (
                    request.target_partition.get_params()
                    if isinstance(request.target_partition, BaseExpression)
                    else {}
                )
                source_partition = params.get("source_partition")
                target_partition = params.get("target_partition")
                if target_partition is None:
                    target_partition = params.get("partition")
            for label, value in (
                ("source_partition", source_partition),
                ("target_partition", target_partition),
            ):
                if value is not None and (not isinstance(value, int) or value < 1):
                    return DataCopySuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        route=DataCopyRoute.UNSUPPORTED,
                        reason=f"the partition target names a {label} that is not a positive integer",
                        alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    )
            if target_partition is None:
                return DataCopySuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    route=DataCopyRoute.UNSUPPORTED,
                    reason=(
                        "a SWITCH copy needs the target partition number; the request "
                        "names no positive target partition"
                    ),
                    alternatives=(
                        ChangePointFallback.SUPPLY_DECLARATION,
                        ChangePointFallback.SUPPLY_FIELD,
                    ),
                )
            switch = SQLServerSwitchPartitionExpression(
                self,
                request.source.name,
                request.target.name,
                source_partition=source_partition,
                target_partition=target_partition,
                schema=_schema_of(request.source),
                target_schema=_schema_of(request.target),
            )
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.SATISFIED,
                state=SuggestionValueState.VALUED,
                route=DataCopyRoute.PARTITION_EXCHANGE,
                chunk_key=(),
                order_key=(),
                identity_policy=IdentityPolicy.PRESERVE,
                copy_statements=(switch,),
                requires_quiesce=True,
                requires_data=True,
                reason=(
                    "SWITCH moves the partition's storage without copying rows; the "
                    "target partition must be empty and structurally identical"
                ),
            )

        if not request.chunk_key:
            return DataCopySuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                route=DataCopyRoute.UNSUPPORTED,
                reason=(
                    "an INSERT ... SELECT copy needs a chunk key; the caller supplies "
                    "one that identifies each batch"
                ),
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
            )
        copy_statements = ()
        post_copy_statements = ()
        identity_policy = IdentityPolicy.RESET
        if request.preserve_identity:
            schema = _schema_of(request.target)
            target_sql = Table(self, request.target.name, schema_name=schema).to_sql()[0]
            copy_statements = (RawSQL(self, f"SET IDENTITY_INSERT {target_sql} ON"),)
            post_copy_statements = (RawSQL(self, f"SET IDENTITY_INSERT {target_sql} OFF"),)
            identity_policy = IdentityPolicy.SET_IDENTITY_INSERT
        return DataCopySuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            route=DataCopyRoute.INSERT_SELECT,
            chunk_key=request.chunk_key,
            batch_limit=request.batch_size,
            order_key=request.order_key or request.chunk_key,
            source_filter=(
                request.source_filter
                if isinstance(request.source_filter, BaseExpression)
                else None
            ),
            identity_policy=identity_policy,
            copy_statements=copy_statements,
            post_copy_statements=post_copy_statements,
            requires_quiesce=True,
            requires_data=True,
        )

    def suggest_table_reshape(self, request: TableReshapeRequest) -> TableReshapeSuggestion:
        requested = tuple(str(item) for item in request.requested)
        route = (
            ReshapeRoute.SHADOW if request.mode is ReshapeMode.RESHAPE else ReshapeRoute.SPLIT_MERGE
        )

        if not all(isinstance(item, Table) for item in request.sources) or not all(
            isinstance(item, Table) for item in request.targets
        ):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a reshape needs expression Table references for sources and targets",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        if request.strategy is ReshapeStrategy.NATIVE:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=ReshapeRoute.NATIVE,
                reason=(
                    "SQL Server has no native statement that applies a new column, "
                    "index and constraint set in place; ALTER TABLE ... REBUILD only "
                    "rebuilds a memory-optimized table's storage"
                ),
                alternatives=(
                    ChangePointFallback.REBUILD,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(
                    requested,
                    (),
                    {name: "the native route was not taken" for name in requested},
                ),
            )
        if request.online:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "SQL Server cannot keep a table writable while a shadow copy runs "
                    "without a change-capture stream"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(
                    requested,
                    (),
                    {name: "the online route was not taken" for name in requested},
                ),
            )
        if request.dependents:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                dependents_policy=DependentsPolicy.BLOCK,
                reason=(
                    f"the reshape names {len(request.dependents)} dependent object(s); "
                    "sp_rename does not follow schema-bound views and the shadow route "
                    "re-creates no dependents, so they must be handled first"
                ),
                alternatives=(
                    ChangePointFallback.AUTHORISED_PLAN,
                    ChangePointFallback.SEPARATE_STATEMENT,
                ),
                property_reports=suggestion_property_reports(
                    requested,
                    ("dependents",),
                    {
                        name: "the reshape was blocked by the dependents policy"
                        for name in requested
                    },
                ),
            )
        if not request.staging_names or len(request.staging_names) != len(request.targets):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="the shadow route needs one staging name per target",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        if not request.backup_names or len(request.backup_names) != len(request.sources):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="the shadow route needs one backup name per source",
                alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        if request.mode is ReshapeMode.SPLIT and not request.split_rules:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a split needs the per-target split rules that select each target's rows",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        if request.mode is ReshapeMode.MERGE and not request.merge_rules:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a merge needs the per-source merge rules that map each source's rows",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        if len(request.target_declarations) != len(request.targets):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason="a SQL Server shadow table needs a full CREATE TABLE declaration per target",
                alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                property_reports=suggestion_property_reports(requested, ()),
            )
        for declaration in request.target_declarations:
            if not isinstance(declaration, CreateTableStatement):
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=route,
                    reason=(
                        "the target declaration must be a CreateTableStatement expression "
                        "so the staging table can be created exactly"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_DECLARATION,),
                    property_reports=suggestion_property_reports(requested, ()),
                )
        if request.mode is not ReshapeMode.MERGE:
            source_schema = _schema_of(request.sources[0])
            for target in request.targets:
                if _schema_of(target) != source_schema:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=route,
                        reason=(
                            "the swap's sp_rename address carries the source schema; a "
                            "target in another schema needs a schema-aware swap the "
                            "request does not carry"
                        ),
                        alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                        property_reports=suggestion_property_reports(requested, ()),
                    )
        if request.target_partition is not None and request.mode is not ReshapeMode.RESHAPE:
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "SWITCH moves one source table's storage into one partition; a split "
                    "or merge cannot express its rows through a single partition target"
                ),
                alternatives=(
                    ChangePointFallback.OTHER_CLAUSE,
                    ChangePointFallback.MIGRATION,
                ),
                property_reports=suggestion_property_reports(requested, ()),
            )

        chunk_keys: List[tuple] = []
        identity_flags: List[bool] = []
        for declaration in request.target_declarations:
            key: tuple = ()
            has_identity = False
            for column in declaration.columns:
                for constraint in column.constraints or ():
                    if isinstance(constraint.branch, ColumnPrimaryKeyConstraint):
                        key = (column.name,)
                        break
                if key:
                    break
            if not key:
                for constraint in declaration.table_constraints:
                    branch = constraint.branch
                    if isinstance(branch, TablePrimaryKeyConstraint):
                        key = tuple(branch.columns)
                        break
            for column in declaration.columns:
                for attribute in column.attributes or ():
                    if isinstance(attribute, IdentityClause):
                        has_identity = True
                        break
                if has_identity:
                    break
            chunk_keys.append(key)
            identity_flags.append(has_identity)
        if any(not key for key in chunk_keys):
            return TableReshapeSuggestion(
                status=SuggestionAnswerStatus.REFUSED,
                state=SuggestionValueState.ABSENT,
                mode=request.mode,
                route=route,
                reason=(
                    "an INSERT ... SELECT copy needs a declared primary key to use as the "
                    "chunk key; supply the target declaration with a primary key"
                ),
                alternatives=(
                    ChangePointFallback.SUPPLY_DECLARATION,
                    ChangePointFallback.SUPPLY_FIELD,
                ),
                property_reports=suggestion_property_reports(
                    requested,
                    (),
                    {name: "the copy route has no chunk key" for name in requested},
                ),
            )

        staging_tables: List[Table] = []
        create_steps: List[ReshapeStep] = []
        create_statements: List[CreateTableStatement] = []
        for position, target in enumerate(request.targets):
            staging = Table(
                self,
                request.staging_names[position],
                schema_name=target.schema_name if isinstance(target, SchemaObject) else None,
            )
            staging_tables.append(staging)
            declaration = request.target_declarations[position]
            statement = CreateTableStatement(
                self,
                staging,
                declaration.columns,
                indexes=declaration.indexes,
                table_constraints=declaration.table_constraints,
                temporary=declaration.temporary,
                if_not_exists=False,
                inherits=declaration.inherits,
                tablespace=declaration.tablespace,
                storage_options=declaration.storage_options,
                partition=declaration.partition,
                table_options=declaration.table_options,
            )
            create_steps.append(
                ReshapeStep(ReshapeStepRole.CREATE_STAGING, statement, target=staging.name)
            )
            create_statements.append(statement)

        copies: List[DataCopySuggestion] = []
        for target_position in range(len(request.targets)):
            staging = staging_tables[target_position]
            if request.mode is ReshapeMode.MERGE:
                source_set = tuple(enumerate(request.sources))
            else:
                source_set = ((0, request.sources[0]),)
            for source_position, source in source_set:
                columns = (
                    request.column_mappings[target_position] if request.column_mappings else ()
                )
                rule = None
                if request.mode is ReshapeMode.SPLIT and request.split_rules:
                    rule = request.split_rules[target_position]
                elif request.mode is ReshapeMode.MERGE and request.merge_rules:
                    rule = request.merge_rules[source_position]
                copy = self.suggest_data_copy(
                    DataCopyRequest(
                        source=source,
                        target=staging,
                        columns=columns,
                        chunk_key=chunk_keys[target_position],
                        order_key=chunk_keys[target_position],
                        source_filter=(
                            rule if isinstance(rule, BaseExpression) else None
                        ),
                        target_partition=request.target_partition,
                        preserve_identity=identity_flags[target_position],
                    )
                )
                if not copy.is_actionable:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=route,
                        reason=copy.reason,
                        alternatives=copy.alternatives or (ChangePointFallback.SUPPLY_FIELD,),
                        property_reports=suggestion_property_reports(
                            requested,
                            (),
                            {name: "the copy route was refused" for name in requested},
                        ),
                    )
                copies.append(copy)

        swaps: List[TableSwapSuggestion] = []
        if request.mode is ReshapeMode.MERGE:
            staging = staging_tables[0]
            target = request.targets[0]
            schema = _schema_of(target)
            backup_set = set(request.backup_names)
            source_names = {source.name for source in request.sources}
            if (
                len(backup_set) != len(request.backup_names)
                or backup_set & {staging.name, target.name}
                or backup_set & source_names
                or staging.name in source_names
                or staging.name == target.name
            ):
                return TableReshapeSuggestion(
                    status=SuggestionAnswerStatus.REFUSED,
                    state=SuggestionValueState.ABSENT,
                    mode=request.mode,
                    route=route,
                    reason=(
                        "merge needs distinct source, backup, staging and target names; "
                        "one of the reported names would collide"
                    ),
                    alternatives=(ChangePointFallback.SUPPLY_FIELD,),
                    property_reports=suggestion_property_reports(requested, ()),
                )
            merge_steps: List[ReshapeStep] = []
            merge_statements: List[Any] = []
            for position, source in enumerate(request.sources):
                rename = SQLServerRenameObjectStatement(
                    self,
                    f"{_schema_of(source)}.{source.name}",
                    request.backup_names[position],
                    "OBJECT",
                )
                merge_steps.append(
                    ReshapeStep(
                        ReshapeStepRole.SWAP_BEFORE,
                        rename,
                        target=request.backup_names[position],
                    )
                )
                merge_statements.append(rename)
            to_target = SQLServerRenameObjectStatement(
                self,
                f"{schema}.{staging.name}",
                target.name,
                "OBJECT",
            )
            merge_steps.append(
                ReshapeStep(ReshapeStepRole.SWAP_AFTER, to_target, target=target.name)
            )
            merge_statements.append(to_target)
            merge_rollback: List[Any] = [
                SQLServerRenameObjectStatement(
                    self,
                    f"{schema}.{target.name}",
                    staging.name,
                    "OBJECT",
                )
            ]
            for source, backup in reversed(list(zip(request.sources, request.backup_names))):
                merge_rollback.append(
                    SQLServerRenameObjectStatement(
                        self,
                        f"{_schema_of(source)}.{backup}",
                        source.name,
                        "OBJECT",
                    )
                )
            swaps.append(
                TableSwapSuggestion(
                    status=SuggestionAnswerStatus.SATISFIED,
                    state=SuggestionValueState.VALUED,
                    strategy=SwapStrategy.SEQUENTIAL_WINDOW,
                    atomic=dialect_transactional_ddl(self),
                    window=(
                        "one sequential window spans every sp_rename: each source is "
                        "held by its backup before the staging table takes the target "
                        "name, and no reader or writer may run inside it"
                    ),
                    steps=tuple(merge_steps),
                    statements=tuple(merge_statements),
                    rollback_statements=tuple(merge_rollback),
                )
            )
        else:
            for position, target in enumerate(request.targets):
                if position == 0:
                    swap_request = TableSwapRequest(
                        staging_name=request.staging_names[position],
                        final_name=(
                            target.name if target.name != request.sources[0].name else None
                        ),
                        table=request.sources[0],
                        backup_name=request.backup_names[0],
                    )
                else:
                    swap_request = TableSwapRequest(
                        staging_name=request.staging_names[position],
                        final_name=target.name,
                    )
                swap = self.suggest_table_swap(swap_request)
                if not swap.is_actionable:
                    return TableReshapeSuggestion(
                        status=SuggestionAnswerStatus.REFUSED,
                        state=SuggestionValueState.ABSENT,
                        mode=request.mode,
                        route=route,
                        reason=swap.reason,
                        alternatives=swap.alternatives or (ChangePointFallback.SUPPLY_FIELD,),
                        property_reports=suggestion_property_reports(
                            requested,
                            (),
                            {name: "the swap route was refused" for name in requested},
                        ),
                    )
                swaps.append(swap)

        steps = tuple(create_steps + [step for swap in swaps for step in swap.steps])
        statements = tuple(
            create_statements + [statement for swap in swaps for statement in swap.statements]
        )
        rollback_statements: List[Any] = []
        for swap in reversed(swaps):
            rollback_statements.extend(swap.rollback_statements)
        if request.mode is ReshapeMode.RESHAPE and request.target_partition is not None:
            route = ReshapeRoute.PARTITION_EXCHANGE
        honoured = {"route", "swap", "copy", "identity"}
        return TableReshapeSuggestion(
            status=SuggestionAnswerStatus.SATISFIED,
            state=SuggestionValueState.VALUED,
            mode=request.mode,
            route=route,
            swaps=tuple(swaps),
            copies=tuple(copies),
            steps=steps,
            statements=statements,
            window=(
                "every swap is a sequential_window; the reshape also copies rows before "
                "the first window opens, so both phases require quiesce"
            ),
            rollback_statements=tuple(rollback_statements),
            requires_quiesce=True,
            requires_data=True,
            dependents_policy=DependentsPolicy.UNKNOWN,
            property_reports=suggestion_property_reports(
                requested,
                honoured,
                {
                    "native": "the shadow route was taken instead of a native rewrite",
                    "validation": (
                        "the copies carry no validation statement; verify the row count "
                        "before dropping the backup"
                    ),
                    "dependents": "no dependent objects were reported with the request",
                },
            ),
        )
