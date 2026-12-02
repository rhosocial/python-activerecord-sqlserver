# Supported Versions

| Item | Value |
|------|-------|
| SQL Server | **2017, 2019, 2022, 2025** (tested in CI) |
| Python | **3.9+** (see `pyproject.toml`) |
| Driver | `pyodbc >= 5.3.0`; ODBC Driver **17+** (18 recommended) |
| Core library | `rhosocial-activerecord >= 1.0.0.dev30, < 2.0.0` |

Version detection happens at connect time. `backend.introspect_and_adapt()`
refreshes the detected version so version-gated probes answer for the server
actually reached, rather than for a construction-time assumption. The backend's
internal floor constants reach back to 2005 for a few legacy capabilities, but
the releases this repository tests against are 2017–2025, all of which are past
the relevant gates. The capability chapter lists the floors that matter in
practice.
