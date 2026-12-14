from rhosocial.activerecord.backend.impl.sqlserver.dialect import SQLServerDialect

SQL_SERVER_2012 = (11, 0, 0)
SQL_SERVER_2014 = (12, 0, 0)
SQL_SERVER_2016 = (13, 0, 0)
SQL_SERVER_2017 = (14, 0, 0)
SQL_SERVER_2019 = (15, 0, 0)
SQL_SERVER_2022 = (16, 0, 0)


class TestFunctionSupportBasic:
    def test_suggest_functions_returns_catalog(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect.suggest_functions().functions
        assert isinstance(result, frozenset)
        assert len(result) > 0

    def test_suggest_functions_state_is_valued(self):
        from rhosocial.activerecord.backend.suggestion import SuggestionValueState

        dialect = SQLServerDialect(SQL_SERVER_2022)
        assert dialect.suggest_functions().state is SuggestionValueState.VALUED

    def test_suggest_functions_names_are_strings(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect.suggest_functions().functions
        for func_name in result:
            assert isinstance(func_name, str), f"{func_name!r} is not a string"

    def test_core_functions_always_supported(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect.suggest_functions().functions
        core_functions = ["count", "sum_", "avg", "min_", "max_", "coalesce", "nullif"]
        for func in core_functions:
            assert func in result, f"Core function {func} not in result"


class TestFunctionSupportVersionDependent:
    def test_json_functions_require_sqlserver_2016(self):
        json_functions = ["json_value", "json_query", "json_modify", "isjson", "openjson"]

        dialect_old = SQLServerDialect(SQL_SERVER_2014)
        result_old = dialect_old.suggest_functions().functions
        for func in json_functions:
            assert func not in result_old, f"{func} should not be supported pre-2016"

        dialect_new = SQLServerDialect(SQL_SERVER_2016)
        result_new = dialect_new.suggest_functions().functions
        for func in json_functions:
            assert func in result_new, f"{func} should be supported on 2016+"

    def test_string_agg_requires_sqlserver_2017(self):
        dialect_old = SQLServerDialect(SQL_SERVER_2016)
        result_old = dialect_old.suggest_functions().functions
        assert "string_agg" not in result_old

        dialect_new = SQLServerDialect(SQL_SERVER_2017)
        result_new = dialect_new.suggest_functions().functions
        assert "string_agg" in result_new

    def test_concat_ws_and_trim_require_sqlserver_2017(self):
        functions = ["concat_ws", "trim"]

        dialect_old = SQLServerDialect(SQL_SERVER_2016)
        result_old = dialect_old.suggest_functions().functions
        for func in functions:
            assert func not in result_old

        dialect_new = SQLServerDialect(SQL_SERVER_2017)
        result_new = dialect_new.suggest_functions().functions
        for func in functions:
            assert func in result_new

    def test_approx_count_distinct_requires_sqlserver_2019(self):
        dialect_old = SQLServerDialect(SQL_SERVER_2017)
        result_old = dialect_old.suggest_functions().functions
        assert "approx_count_distinct" not in result_old

        dialect_new = SQLServerDialect(SQL_SERVER_2019)
        result_new = dialect_new.suggest_functions().functions
        assert "approx_count_distinct" in result_new

    def test_latest_json_functions_require_sqlserver_2022(self):
        json_functions_2022 = ["json_path_exists", "json_object", "json_array"]

        dialect_old = SQLServerDialect(SQL_SERVER_2019)
        result_old = dialect_old.suggest_functions().functions
        for func in json_functions_2022:
            assert func not in result_old, f"{func} should not be supported pre-2022"

        dialect_new = SQLServerDialect(SQL_SERVER_2022)
        result_new = dialect_new.suggest_functions().functions
        for func in json_functions_2022:
            assert func in result_new, f"{func} should be supported on 2022+"

    def test_always_available_functions(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect.suggest_functions().functions
        always_available = [
            "iif", "choose", "try_cast", "try_convert", "try_parse",
            "eomonth", "datefromparts", "datetime2fromparts",
            "datetimeoffsetfromparts", "timefromparts",
        ]
        for func in always_available:
            assert func in result, f"{func} should be always available"

    def test_datediff_big_requires_sqlserver_2016(self):
        dialect_old = SQLServerDialect(SQL_SERVER_2014)
        result_old = dialect_old.suggest_functions().functions
        assert "datediff_big" not in result_old

        dialect_new = SQLServerDialect(SQL_SERVER_2016)
        result_new = dialect_new.suggest_functions().functions
        assert "datediff_big" in result_new


class TestFunctionSupportPrivateMethod:
    def test_unknown_function_returns_true(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect._is_sqlserver_function_supported("unknown_function_xyz")
        assert result is True

    def test_version_restricted_function_below_minimum(self):
        dialect = SQLServerDialect(SQL_SERVER_2014)
        result = dialect._is_sqlserver_function_supported("json_value")
        assert result is False

    def test_version_restricted_function_at_minimum(self):
        dialect = SQLServerDialect(SQL_SERVER_2016)
        result = dialect._is_sqlserver_function_supported("json_value")
        assert result is True

    def test_version_restricted_function_above_minimum(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect._is_sqlserver_function_supported("json_value")
        assert result is True


class TestFunctionSupportIntegration:
    def test_function_set_contains_both_core_and_backend_functions(self):
        dialect = SQLServerDialect(SQL_SERVER_2022)
        result = dialect.suggest_functions().functions
        assert any(func in result for func in ["count", "sum_", "avg"])
        assert any(func in result for func in ["json_value", "string_agg", "iif"])

    def test_function_support_changes_with_version(self):
        old_dialect = SQLServerDialect(SQL_SERVER_2014)
        new_dialect = SQLServerDialect(SQL_SERVER_2022)
        old_result = old_dialect.suggest_functions().functions
        new_result = new_dialect.suggest_functions().functions
        assert "openjson" not in old_result
        assert "openjson" in new_result
        assert "string_agg" not in old_result
        assert "string_agg" in new_result
