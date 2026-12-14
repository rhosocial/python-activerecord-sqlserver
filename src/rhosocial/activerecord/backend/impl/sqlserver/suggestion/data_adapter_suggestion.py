# src/rhosocial/activerecord/backend/impl/sqlserver/suggestion/data_adapter_suggestion.py
"""SQL Server's suggested **value adapters**: how a Python value crosses the wire.

The adapter suggestion is a value answer, not an expression, so it lives beside
the other suggestions rather than in the backend mixin. The registry itself
belongs to the backend instance; this mixin only reads it. The merged table is
cached on the backend, and each call returns a fresh copy of it.
"""

import logging
from typing import Any, Dict, Optional

from rhosocial.activerecord.backend.adapters.portable import PORTABLE_TYPE_MAPPINGS
from rhosocial.activerecord.backend.base.type_adaption import (
    merge_adapter_suggestions,
)
from rhosocial.activerecord.backend.suggestion.definitions import (
    DataAdapterEntry,
    DataAdapterRequest,
    DataAdapterSuggestion,
    data_adapter_answer,
)
from rhosocial.activerecord.backend.suggestion.definitions.type_suggestion import (
    type_property_reports,
)



#: One immutable default: the request is frozen, so sharing it as a parameter
#: default is safe and the signature stays free of a call.
_DEFAULT_DATA_ADAPTER_REQUEST = DataAdapterRequest()

class SQLServerDataAdapterSuggestionMixin:
    """Provides SQL Server's type-adapter suggestions."""

    #: The merged table, cached across calls; the concrete backend starts it
    #: empty and this mixin fills it on the first suggestion.
    _default_suggestions_cache: Optional[Dict[Any, Any]] = None

    def suggest_data_adapters(
        self, request: DataAdapterRequest = _DEFAULT_DATA_ADAPTER_REQUEST
    ) -> DataAdapterSuggestion:
        """Provide SQL Server's type-adapter suggestions.

        Core declares no default table; this backend reuses the portable scalar
        baseline and merges its own pairs on top, because it knows what pyodbc
        accepts better than the framework does.  A pair is suggested only when
        this backend registered an adapter for it, so the merged table never
        names an adapter this backend does not provide.

        The neutral families have no SQL Server column type of their own.  They
        are carried as text -- WKT for geometry, a JSON array for vectors,
        bit-string text for ``BitString``, range JSON for ``Range`` /
        ``Multirange``, canonical lowercase colon text for MAC addresses, and
        canonical text for ``IPAddress`` -- so each one is merged with a plain
        ``str`` target.  A fresh copy of the table is returned per call.

        A key absent from the table means the driver binds that value natively;
        a present key always carries a real ``(adapter, driver type)`` pair.
        """
        if self._default_suggestions_cache is not None:
            suggestions = dict(self._default_suggestions_cache)
        else:
            from datetime import date, datetime, time
            from decimal import Decimal
            from uuid import UUID

            from rhosocial.activerecord.backend.adapters.bitstring import BitString
            from rhosocial.activerecord.backend.adapters.geometry import Geometry
            from rhosocial.activerecord.backend.adapters.network import IPAddress, MacAddress
            from rhosocial.activerecord.backend.adapters.range import Multirange, Range
            from rhosocial.activerecord.backend.adapters.vector import Vector

            type_mappings = [
                (bool, bool), (int, int), (float, float),
                (str, str), (bytes, bytes),
                (datetime, datetime), (date, date), (time, time),
                (Decimal, Decimal), (UUID, str), (dict, str), (list, str),
                # Neutral families carried as text on SQL Server.
                (Geometry, str),
                (Vector, str),
                (BitString, str),
                (Range, str),
                (Multirange, str),
                (MacAddress, str),
                (IPAddress, str),
            ]

            overrides = list(PORTABLE_TYPE_MAPPINGS) + type_mappings
            suggestions = merge_adapter_suggestions({}, overrides, self.adapter_registry)
            for py_type, db_type in overrides:
                if py_type not in suggestions:
                    self.log(
                        logging.DEBUG,
                        f"No adapter found for ({py_type.__name__}, {db_type.__name__}). "
                        "Suggestion will not be provided for this type.",
                    )

            self._default_suggestions_cache = suggestions

        entries = {
            python_type: DataAdapterEntry.valued(*pair)
            for python_type, pair in suggestions.items()
        }
        reports = type_property_reports(request.requested, request.requested)
        return data_adapter_answer(entries, request, DataAdapterSuggestion, reports)


__all__ = ["SQLServerDataAdapterSuggestionMixin"]
