# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/drop_table_suggestion.py
"""SQL Server's DROP TABLE suggestion."""

from __future__ import annotations

from ....expression.objects import Sequence, Table
from ....expression.statements import DropSequenceStatement, DropTableStatement
from ....suggestion import (
    DropTableFallback,
    DropTableRequest,
    DropTableSuggestion,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    dependent_constraint_statements,
    drop_table_steps,
    failure_policy,
    has_plan_facts,
    partition_property_reports,
    sequence_dispositions,
    supplied_properties,
)

__all__ = ["SQLServerDropTableSuggestionMixin"]


class SQLServerDropTableSuggestionMixin:
    """Plan SQL Server's DROP TABLE as the reverse of the create order.

    Inbound foreign keys are dropped first (SQL Server has ``ALTER TABLE ...
    DROP CONSTRAINT``), then the table.  A partition scheme is not a child
    table: it survives the table and is not a drop step.  Sequences are not
    owned by tables, so an owned sequence is reported as kept and only an
    external one gets an explicit drop after the table.
    """

    def suggest_drop_table(self, request) -> DropTableSuggestion:
        # The partition table-drop adapter reuses this method with a
        # PartitionTableDropRequest, which carries no DROP TABLE options.
        table = request.table
        if isinstance(request, DropTableRequest):
            if_exists = request.if_exists
            cascade = request.cascade
            restrict = request.restrict
            purge = request.purge
            owned_sequences = tuple(request.owned_sequences or ())
            external_sequences = tuple(request.external_sequences or ())
            inbound_foreign_keys = tuple(request.inbound_foreign_keys or ())
        else:
            if_exists = cascade = restrict = purge = False
            owned_sequences = external_sequences = inbound_foreign_keys = ()
        statement = (
            DropTableStatement(
                self,
                table,
                if_exists=if_exists,
                cascade=cascade,
                restrict=restrict,
                purge=purge,
            )
            if isinstance(table, Table)
            else None
        )
        supported = statement is not None and self.supports_drop_table()
        partition_names = {str(item) for item in PartitionProperty}
        reports = partition_property_reports(
            request.requested,
            ((PartitionProperty.TABLE,) if table is not None else ())
            + supplied_properties(request),
            {
                name: (
                    "DROP TABLE needs an expression Table reference"
                    if str(name) in partition_names
                    else "the requested DROP TABLE property was not supplied"
                )
                for name in request.requested
            },
        )
        transactional = self.supports_transactional_ddl()
        dispositions = (
            sequence_dispositions(self, owned_sequences, external_sequences)
            if supported
            else ()
        )
        steps = ()
        if supported and has_plan_facts(request):
            dependent = inbound_foreign_keys
            sequences = tuple(
                (name, DropSequenceStatement(self, Sequence(self, name)))
                for name in external_sequences
            )
            steps = drop_table_steps(
                dependent_constraints=dependent,
                dependent_statements=dependent_constraint_statements(self, dependent),
                table_statement=statement,
                sequences=sequences,
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        statements = (
            tuple(step.statement for step in steps if step.statement is not None)
            if steps
            else ((statement,) if supported else ())
        )
        return DropTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED
                if supported
                else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.VALUED if supported else SuggestionValueState.ABSENT,
            alternatives=(
                ()
                if supported
                else (
                    DropTableFallback.CASCADE,
                    DropTableFallback.DROP_DEPENDENTS_FIRST,
                )
            ),
            reason=(
                ""
                if supported
                else "DROP TABLE needs an expression Table reference this backend can drop"
            ),
            statements=statements,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            owned_sequences=owned_sequences,
            external_sequences=external_sequences,
            sequence_dispositions=dispositions,
        )
