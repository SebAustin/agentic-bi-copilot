select
    sr_ticket_number,
    sr_item_sk,
    sr_customer_sk,
    sr_store_sk,
    sr_returned_date_sk,
    sr_return_amt,
    sr_net_loss,
    sr_return_quantity
from {{ source('tpcds', 'store_returns') }}
