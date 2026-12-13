from dataclasses import dataclass
from typing import Optional

from rhosocial.activerecord.backend.options import ExecutionOptions


@dataclass
class SQLServerExecutionOptions(ExecutionOptions):
    noscan: Optional[bool] = None


def noscan_of(options: ExecutionOptions) -> Optional[bool]:
    """The SQL Server ``noscan`` flag of an options object, if it carries one.

    ``noscan`` is a SQL Server-only option: core options have no such field,
    so only an instance of :class:`SQLServerExecutionOptions` can answer.
    """
    if isinstance(options, SQLServerExecutionOptions):
        return options.noscan
    return None
