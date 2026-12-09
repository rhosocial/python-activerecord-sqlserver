# src/rhosocial/activerecord/backend/impl/sqlserver/examples/partition_cli_regression.ps1
<#
.SYNOPSIS
    Live CLI regression for SQL Server partition maintenance.

.DESCRIPTION
    Walks through the real backend CLI
    (``python -m rhosocial.activerecord.backend.impl.sqlserver partition ...``)
    against a scratch partition function, partition scheme and table, printing
    every command before its output. It is the command-line counterpart of
    ``partition_maintenance_regression.py`` and doubles as a walkthrough of the
    CLI.

    The default is a dry run: the scratch objects are created, the read-only
    commands (status, list, function-list, scheme-list, table-list, range,
    boundary, plan) run, and the objects are dropped. ``-Apply`` also runs the
    DDL-bearing commands (apply, next-used, function/scheme create and drop)
    against those scratch objects. Every command's exit code is checked
    against the expected one: 0 for an action, 1 for a refusal, 3 for a
    structurally absent operation and 4 for a usage error.

    Connection settings come from the same ``SQLSERVER_*`` environment
    variables the CLI reads, so the printed commands never carry credentials.

.EXAMPLE
    $env:SQLSERVER_HOST='127.0.0.1'; $env:SQLSERVER_PORT='1433'
    $env:SQLSERVER_DATABASE='ar_partition_regression'
    $env:SQLSERVER_USER='sa'; $env:SQLSERVER_PASSWORD='password'
    ./partition_cli_regression.ps1 -Apply
#>
[CmdletBinding()]
param(
    [switch]$Apply
)

$ErrorActionPreference = 'Stop'

$module = 'rhosocial.activerecord.backend.impl.sqlserver'
$scratch = 'ar_partition_cli_regression'
$partitionFunction = 'ar_partition_cli_regression_fn'
$partitionScheme = 'ar_partition_cli_regression_ps'
$python = if ($env:PYTHON) { $env:PYTHON } else { 'python' }

$script:passed = 0
$script:skipped = 0
$script:failed = @()

function Write-Command {
    param([string[]]$Arguments)
    Write-Host ''
    Write-Host ('$ python -m {0} {1}' -f $module, ($Arguments -join ' ')) -ForegroundColor Cyan
}

function Invoke-Cli {
    param(
        [string[]]$Arguments,
        [int]$Expect = 0,
        [switch]$ApplyOnly
    )
    if ($ApplyOnly -and -not $Apply) {
        Write-Command -Arguments (@('partition') + $Arguments)
        Write-Host '# skipped (pass -Apply to run it)' -ForegroundColor DarkGray
        $script:skipped++
        return
    }
    $full = @('partition') + $Arguments
    Write-Command -Arguments $full
    & $python -m $module @full
    $code = $LASTEXITCODE
    if ($code -eq $Expect) {
        $script:passed++
    }
    else {
        $script:failed += ('{0} -> {1} (expected {2})' -f ($full -join ' '), $code, $Expect)
        Write-Host ('!! exit {0}, expected {1}' -f $code, $Expect) -ForegroundColor Red
    }
}

function Invoke-Sql {
    param([string]$Sql)
    Write-Host ''
    Write-Host ('$ python -m {0} query {1}' -f $module, $Sql) -ForegroundColor DarkCyan
    & $python -m $module query $Sql
    if ($LASTEXITCODE -ne 0) { throw "setup query failed with exit $LASTEXITCODE" }
}

function Clear-Scratch {
    # SQL Server has no DROP ... IF EXISTS for partition schemes/functions, so
    # each object is dropped only when the catalogue says it exists.
    & $python -m $module query "IF OBJECT_ID('$scratch', 'U') IS NOT NULL DROP TABLE $scratch" | Out-Null
    & $python -m $module query "IF EXISTS (SELECT 1 FROM sys.partition_schemes WHERE name = '$partitionScheme') DROP PARTITION SCHEME $partitionScheme" | Out-Null
    & $python -m $module query "IF EXISTS (SELECT 1 FROM sys.partition_functions WHERE name = '$partitionFunction') DROP PARTITION FUNCTION $partitionFunction" | Out-Null
}

Write-Host "CLI regression for $module" -ForegroundColor Green
Write-Host 'connection comes from the SQLSERVER_* environment variables'

Clear-Scratch
Invoke-Sql "CREATE PARTITION FUNCTION $partitionFunction (DATE) AS RANGE RIGHT FOR VALUES ('2026-02-01', '2026-03-01')"
Invoke-Sql "CREATE PARTITION SCHEME $partitionScheme AS PARTITION $partitionFunction ALL TO ([PRIMARY])"
Invoke-Sql @"
CREATE TABLE $scratch (
  id BIGINT NOT NULL,
  created_at DATE NOT NULL,
  payload NVARCHAR(255)
) ON $partitionScheme(created_at)
"@

try {
    Invoke-Cli @('status')
    Invoke-Cli @('list', '--table', $scratch)
    Invoke-Cli @('function-list', '--name', $partitionFunction)
    Invoke-Cli @('scheme-list', '--name', $partitionScheme)
    Invoke-Cli @('table-list', '--table', $scratch)
    Invoke-Cli @('range', '--table', $scratch)
    Invoke-Cli @('boundary', '--function', $partitionFunction, '--data-type', 'DATE', '--boundary', '2026-02-01')
    Invoke-Cli @('boundary', '--function', $partitionFunction, '--data-type', 'DATE', '--boundary', '2026-05-01')

    # SQL Server's suggestion readers take an opaque plan; the CLI parses it
    # from NAME=VALUE fields (several per argument, separated by ';').
    $plan = "function=$partitionFunction; scheme=$partitionScheme; filegroups=PRIMARY"
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'add', '--definition', "$plan; boundaries=2026-04-01")
    # split/merge/drop/retention read the function, scheme and boundaries from a
    # plan; --plan-field puts that plan in the slot the shared CLI otherwise
    # fills with a Table reference.
    $layout = "function=$partitionFunction; scheme=$partitionScheme; data_type=date; filegroups=PRIMARY"
    Invoke-Cli @('plan', '--table', $scratch, '--plan-field', $layout, '--op', 'split', '--source', '2026-03-01')
    Invoke-Cli @('plan', '--table', $scratch, '--plan-field', $layout, '--op', 'merge', '--source', '2026-02-01')
    Invoke-Cli @('plan', '--table', $scratch, '--plan-field', $layout, '--op', 'drop', '--name', '2026-03-01')
    Invoke-Cli @('plan', '--table', $scratch, '--plan-field', "$layout; boundaries=2026-02-01,2026-03-01", '--op', 'retention', '--cutoff', '2026-02-15')

    # The table-lifecycle pair. ``build`` is the CREATE-time partition clause;
    # ``table_drop`` is the DROP TABLE plan (there is no separate create-table
    # operation -- the table is created by the ``query`` calls above).
    Invoke-Cli @('status', '--table', $scratch)
    Invoke-Cli @('plan', '--table', $scratch, '--strategy', 'RANGE', '--op', 'build', '--definition', "$plan; data_type=DATE; boundaries=2026-02-01", '--key', 'created_at')
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'table_drop', '--format', 'json')
    Invoke-Cli -Expect 4 @('apply', '--table', $scratch, '--op', 'table_drop')

    Invoke-Cli -Expect 1 @('plan', '--table', $scratch, '--op', 'remove_partitioning')
    Invoke-Cli -Expect 3 @('plan', '--table', $scratch, '--op', 'truncate')
    Invoke-Cli @('plan', '--table', $scratch, '--op', 'table_drop')

    # Usage checks: DDL verbs print their statement and stop without --yes.
    Invoke-Cli -Expect 4 @('apply', '--table', $scratch, '--op', 'table_drop')
    Invoke-Cli -Expect 4 @('function-create', '--name', $partitionFunction, '--data-type', 'DATE', '--boundary', '2026-01-01')
    Invoke-Cli -Expect 4 @('next-used', '--scheme', $partitionScheme, '--filegroup', 'PRIMARY')

    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'add', '--definition', "$plan; boundaries=2026-04-01", '--yes')
    Invoke-Cli @('range', '--table', $scratch)
    Invoke-Cli -ApplyOnly @('next-used', '--scheme', $partitionScheme, '--filegroup', 'PRIMARY', '--yes')
    Invoke-Cli -ApplyOnly @('apply', '--table', $scratch, '--op', 'table_drop', '--yes')
    Invoke-Cli -ApplyOnly @('scheme-drop', '--name', $partitionScheme, '--yes')
    Invoke-Cli -ApplyOnly @('function-drop', '--name', $partitionFunction, '--yes')
    Invoke-Cli -ApplyOnly @('function-create', '--name', $partitionFunction, '--data-type', 'DATE', '--boundary', '2026-01-01', '--yes')
    Invoke-Cli -ApplyOnly @('scheme-create', '--name', $partitionScheme, '--function', $partitionFunction, '--all-filegroup', 'PRIMARY', '--yes')
}
finally {
    Clear-Scratch
}

Write-Host ''
Write-Host ('summary: passed={0} skipped={1} failed={2}' -f $script:passed, $script:skipped, $script:failed.Count)
foreach ($failure in $script:failed) {
    Write-Host "  failure: $failure" -ForegroundColor Red
}
if ($script:failed.Count -gt 0) { exit 1 }
