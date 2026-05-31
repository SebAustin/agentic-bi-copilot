select
    s_store_sk,
    s_store_id,
    s_store_name,
    s_city,
    s_state,
    s_country
from {{ source('tpcds', 'store') }}
