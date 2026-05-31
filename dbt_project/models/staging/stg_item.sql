select
    i_item_sk,
    i_item_id,
    i_item_desc,
    i_category,
    i_class,
    i_brand,
    i_current_price
from {{ source('tpcds', 'item') }}
