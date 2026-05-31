#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../dbt_project"
echo "Running dbt..."
dbt deps --profiles-dir .
dbt run --profiles-dir .
dbt test --profiles-dir .
echo "dbt complete."
