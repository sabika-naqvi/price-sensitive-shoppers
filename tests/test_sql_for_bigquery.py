"""The models run on DuckDB in CI. This checks the same SQL also parses as BigQuery SQL."""
import re

import pytest

from pss import config

sqlglot = pytest.importorskip("sqlglot")
MODELS = sorted((config.ROOT / "dbt" / "models").rglob("*.sql"))


def render(path) -> str:
    macro = (config.ROOT / "dbt" / "macros" / "household_features.sql").read_text()
    body = re.search(r"%}(.*){% endmacro %}", macro, re.S).group(1)
    sql = path.read_text()
    sql = re.sub(r"{{ household_features\(.*?\) }}", lambda _: body, sql, flags=re.S)
    sql = re.sub(r"{{ safe_divide\((.*?)\)\s*}}", "safe_divide(1, 1)", sql, flags=re.S)
    sql = re.sub(r"{{ flag\((.*?)\) }}", "(case when true then 1 else 0 end)", sql, flags=re.S)
    sql = re.sub(r"{{ dbt\.dateadd\(.*?\) }}", "timestamp_sub(transaction_timestamp, interval 5 hour)", sql)
    sql = re.sub(r"{{ dbt\.datediff\(.*?\) }}", "date_diff(o.start_date, l.transaction_date, day)", sql)
    sql = sql.replace("{{ dbt.type_int() }}", "int64")
    sql = re.sub(r"{{ ref\('(\w+)'\) }}", r"`p.d.\1`", sql)
    sql = re.sub(r"{{ source\('raw', '(\w+)'\) }}", r"`p.raw.\1`", sql)
    sql = re.sub(r"{{.*?}}", "26", sql)
    return re.sub(r"{#.*?#}", "", sql, flags=re.S)


@pytest.mark.parametrize("path", MODELS, ids=lambda p: p.stem)
def test_parses_as_bigquery(path):
    assert sqlglot.parse_one(render(path), dialect="bigquery") is not None
