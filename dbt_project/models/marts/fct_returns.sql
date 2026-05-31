select
    sr.sr_ticket_number,
    sr.sr_return_amt,
    sr.sr_net_loss,
    sr.sr_return_quantity,
    c.c_customer_sk,
    c.c_first_name || ' ' || c.c_last_name as customer_name,
    i.i_category,
    i.i_brand,
    s.s_store_sk,
    s.s_store_name,
    s.s_city,
    s.s_state,
    d.d_year,
    d.d_quarter_name,
    d.d_date
from {{ ref('stg_store_returns') }} sr
left join {{ ref('stg_customer') }} c on sr.sr_customer_sk = c.c_customer_sk
left join {{ ref('stg_item') }} i on sr.sr_item_sk = i.i_item_sk
left join {{ ref('stg_store') }} s on sr.sr_store_sk = s.s_store_sk
left join {{ ref('stg_date_dim') }} d on sr.sr_returned_date_sk = d.d_date_sk
