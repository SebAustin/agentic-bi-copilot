select count(*)
from {{ ref('fct_sales') }}
where ss_ticket_number is null
   or ss_net_paid is null
having count(*) > 0
