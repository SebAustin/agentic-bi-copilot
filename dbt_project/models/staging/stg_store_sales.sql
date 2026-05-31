select
    ss_ticket_number,
    ss_item_sk,
    ss_customer_sk,
    ss_store_sk,
    ss_sold_date_sk,
    ss_net_paid,
    ss_net_profit,
    ss_quantity
from {{ source('tpcds', 'store_sales') }}
