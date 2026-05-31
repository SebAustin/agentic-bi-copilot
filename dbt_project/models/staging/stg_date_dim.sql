select
    d_date_sk,
    d_date,
    d_year,
    d_qoy,
    d_quarter_name,
    d_month_seq
from {{ source('tpcds', 'date_dim') }}
