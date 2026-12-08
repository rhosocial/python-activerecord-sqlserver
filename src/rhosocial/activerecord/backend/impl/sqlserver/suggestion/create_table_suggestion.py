# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/create_table_suggestion.py
"""SQL Server's CREATE TABLE declaration suggestion."""

from __future__ import annotations

from ....expression.objects import Table
from ....suggestion import (
    CreateTableSuggestion,
    PartitionProperty,
    SuggestionAnswerStatus,
    SuggestionValueState,
    TableStepRole,
    chain_advisories,
    comment_statements,
    create_index_statements,
    create_table_steps,
    failure_policy,
    generated_key_object,
    has_plan_facts,
    partition_property_reports,
    supplied_properties,
)
from ....suggestion.protocols import GeneratedKeySuggestionSupport

__all__ = ["SQLServerCreateTableSuggestionMixin"]


class SQLServerCreateTableSuggestionMixin:
    """Plan SQL Server's CREATE TABLE declaration.

    The declaration carries the primary key, unique, check and foreign-key
    constraints inline; indexes and extended-property comments are split out
    by the layout answer.  A partitioning scheme is a clause of the table
    (``ON <scheme>``), not a set of child tables, so the plan never has a
    ``PARTITION_CHILD`` step.  ``IDENTITY`` is an inline column property; only
    a requested ``SEQUENCE`` can need an object before the table.
    """

    def suggest_create_table(self, request) -> CreateTableSuggestion:
        table = request.table
        supported = isinstance(table, Table) and self.supports_create_table()
        partition_names = {str(item) for item in PartitionProperty}
        reports = partition_property_reports(
            request.requested,
            ((PartitionProperty.TABLE,) if isinstance(table, Table) else ())
            + supplied_properties(request),
            {
                name: (
                    "CREATE TABLE needs an expression Table reference"
                    if str(name) in partition_names
                    else "the requested CREATE TABLE property was not supplied"
                )
                for name in request.requested
            },
        )
        transactional = self.supports_transactional_ddl()
        steps = ()
        layout = None
        generated_key = None
        if supported and has_plan_facts(request):
            layout = self.suggest_create_table_layout()
            generated_key_request = getattr(request, "generated_key", None)
            if (
                generated_key_request is not None
                and isinstance(self, GeneratedKeySuggestionSupport)
            ):
                generated_key = self.suggest_generated_key(generated_key_request)
            comments = getattr(request, "comments", None)
            indexes = tuple(getattr(request, "indexes", ()) or ())
            steps = create_table_steps(
                inline_index=layout.inline_index,
                inline_comment=layout.inline_comment,
                index_count=len(indexes),
                comment_count=(
                    (1 if getattr(comments, "table", False) else 0)
                    + len(getattr(comments, "columns", ()))
                ),
                generated_key_object=generated_key_object(self, generated_key),
                index_statements=create_index_statements(self, table, indexes),
                comment_statements=comment_statements(self, table, comments),
            )
        step_count = len(steps) if steps else 1
        single_table_step = len(steps) == 1 and steps[0].role is TableStepRole.TABLE
        return CreateTableSuggestion(
            status=(
                SuggestionAnswerStatus.SATISFIED
                if supported
                else SuggestionAnswerStatus.REFUSED
            ),
            state=SuggestionValueState.ABSORBED if supported else SuggestionValueState.ABSENT,
            inline=supported and (not steps or single_table_step),
            transactional_ddl=transactional,
            property_reports=reports,
            steps=steps,
            failure_policy=failure_policy(transactional, step_count),
            advisories=chain_advisories(transactional, step_count),
            layout=layout,
            generated_key=generated_key,
            partition=getattr(request, "partition", None),
        )
