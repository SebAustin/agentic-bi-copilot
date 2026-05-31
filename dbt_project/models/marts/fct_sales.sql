select
    ss.ss_ticket_number,
    ss.ss_net_paid,
    ss.ss_quantity,
    c.c_customer_sk,
    c.c_first_name || ' ' || c.c_last_name as customer_name,
    i.i_category,
    i.i_brand,
    i.i_current_price,
    s.s_store_sk,
    s.s_store_name,
    s.s_city,
    s.s_state,
    d.d_year,
    d.d_quarter_name,
    d.d_date
from {{ ref('stg_store_sales') }} ss
left join {{ ref('stg_customer') }} c on ss.ss_customer_sk = c.c_customer_sk
left join {{ ref('stg_item') }} i on ss.ss_item_sk = i.i_item_sk
left join {{ ref('stg_store') }} s on ss.ss_store_sk = s.s_store_sk
left join {{ ref('stg_date_dim') }} d on ss.ss_sold_date_sk = d.d_date_sk
where ss.ss_net_paid > 0
