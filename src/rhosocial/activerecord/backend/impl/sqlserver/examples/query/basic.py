"""
Basic SELECT query with WHERE, ORDER BY, and OFFSET FETCH clauses.
"""


def main():
    from rhosocial.activerecord.migration.manager import TableMigrationManager  # noqa: E402
    from rhosocial.activerecord.backend.expression.types import IntegerType  # noqa: E402

    import os

    # ============================================================
    # SECTION: Setup (necessary for execution, reference only)
    # ============================================================
    from rhosocial.activerecord.backend.impl.sqlserver.backend import SQLServerBackend
    from rhosocial.activerecord.backend.impl.sqlserver.config import SQLServerConnectionConfig
    from rhosocial.activerecord.backend.options import ExecutionOptions
    from rhosocial.activerecord.backend.schema import StatementType

    config = SQLServerConnectionConfig(
        host=os.environ.get('SQLSERVER_HOST', 'localhost'),
        port=int(os.environ.get('SQLSERVER_PORT', '11434')),
        database=os.environ.get('SQLSERVER_DATABASE', 'test_db'),
        username=os.environ.get('SQLSERVER_USERNAME', 'sa'),
        password=os.environ.get('SQLSERVER_PASSWORD', ''),
        driver=os.environ.get('SQLSERVER_DRIVER', 'SQL Server'),
        encrypt=os.environ.get('SQLSERVER_ENCRYPT', 'false').lower() == 'true',
        trust_server_certificate=(
            os.environ.get('SQLSERVER_TRUST_SERVER_CERTIFICATE', 'true').lower() == 'true'
        ),
    )
    backend = SQLServerBackend(connection_config=config)
    backend.connect()
    dialect = backend.dialect

    from rhosocial.activerecord.backend.expression import (
        CreateTableStatement,
        InsertStatement,
        ValuesSource,
    )
    from rhosocial.activerecord.backend.expression.value_types.parameter import Parameter
    from rhosocial.activerecord.backend.expression.objects import Table
    from rhosocial.activerecord.backend.expression.statements import (
        ColumnDefinition,
        ColumnConstraint,
        ColumnNotNullConstraint,
        ColumnPrimaryKeyConstraint,
    )

    ddl_options = ExecutionOptions(stmt_type=StatementType.DDL)
    dql_options = ExecutionOptions(stmt_type=StatementType.DQL)

    create_table = CreateTableStatement(
        dialect=dialect,
        table=Table(dialect, 'query_users'),
        columns=[
            ColumnDefinition('id', TableMigrationManager.integer_auto_increment_parts(dialect, IntegerType())[0], constraints=[
                ColumnConstraint(
                    dialect,
                    branch=ColumnPrimaryKeyConstraint(dialect),
                ),
            ], attributes=TableMigrationManager.integer_auto_increment_parts(dialect, IntegerType())[1]),
            ColumnDefinition('name', 'NVARCHAR(100)', constraints=[
                ColumnConstraint(dialect, branch=ColumnNotNullConstraint(dialect)),
            ]),
            ColumnDefinition('age', 'INT'),
            ColumnDefinition('status', 'NVARCHAR(20)'),
        ],
        if_not_exists=True,
    )
    sql, params = create_table.to_sql()
    backend.execute(sql, params, options=ddl_options)

    users = [
        ('Alice', 30, 'active'),
        ('Bob', 25, 'active'),
        ('Charlie', 35, 'inactive'),
    ]
    for row in users:
        insert_expr = InsertStatement(
            dialect=dialect,
            into=Table(dialect, 'query_users'),
            columns=['name', 'age', 'status'],
            source=ValuesSource(dialect, [[Parameter(dialect, v) for v in row]]),
        )
        sql, params = insert_expr.to_sql()
        backend.execute(sql, params)

    # ============================================================
    # SECTION: Business Logic (the pattern to learn)
    # ============================================================
    from rhosocial.activerecord.backend.expression import (
        QueryStatement,
        Column,
        WhereClause,
        OrderByClause,
        LimitOffsetClause,
    )
    from rhosocial.activerecord.backend.expression.predicates import ComparisonPredicate

    query = QueryStatement(
        dialect=dialect,
        select=[
            Column(dialect, 'id'),
            Column(dialect, 'name'),
            Column(dialect, 'age'),
        ],
        from_=Table(dialect, 'query_users'),
        where=WhereClause(
            dialect,
            condition=ComparisonPredicate(
                dialect,
                '=',
                Column(dialect, 'status'),
                Parameter(dialect, 'active'),
            ),
        ),
        order_by=OrderByClause(
            dialect,
            expressions=[(Column(dialect, 'age'), 'ASC')],
        ),
        limit_offset=LimitOffsetClause(dialect, limit=10),
    )

    sql, params = query.to_sql()
    print(f"SQL: {sql}")
    print(f"Params: {params}")

    # ============================================================
    # SECTION: Execution (run the expression)
    # ============================================================
    result = backend.execute(sql, params, options=dql_options)
    print(f"Rows returned: {len(result.data) if result.data else 0}")
    for row in result.data or []:
        print(f" {row}")

    # ============================================================
    # SECTION: Teardown (necessary for execution, reference only)
    # ============================================================
    from rhosocial.activerecord.backend.expression import DropTableStatement

    drop_expr = DropTableStatement(dialect=dialect, table=Table(dialect, 'query_users'), if_exists=True)
    sql, params = drop_expr.to_sql()
    backend.execute(sql, params, options=ddl_options)

    backend.disconnect()


if __name__ == "__main__":
    main()
