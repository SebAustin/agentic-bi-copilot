"""Verify Snowflake TPC-DS access."""
from __future__ import annotations

import sys


def main() -> None:
    import snowflake.connector  # type: ignore[import-untyped]

    from agentic_bi.config import get_settings

    settings = get_settings()
    conn = snowflake.connector.connect(
        account=settings.snowflake_account,
        user=settings.snowflake_user,
        password=settings.snowflake_password,
        warehouse=settings.snowflake_warehouse,
        database=settings.snowflake_database,
        schema=settings.snowflake_schema,
        role=settings.snowflake_role,
    )
    try:
        cursor = conn.cursor()
        tables = ["STORE_SALES", "STORE_RETURNS", "CUSTOMER", "ITEM", "STORE", "DATE_DIM"]
        for table in tables:
            cursor.execute(
                f"SELECT COUNT(*) FROM SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL.{table}"  # noqa: S608
            )
            count = cursor.fetchone()[0]
            print(f"{table}: {count:,} rows")
            if count == 0:
                print(f"ERROR: {table} is empty", file=sys.stderr)
                sys.exit(1)
        print("\nTPC-DS verified. All tables have data.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
