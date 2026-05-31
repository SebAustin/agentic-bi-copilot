select c_customer_sk, count(*)
from {{ ref('dim_customer') }}
group by c_customer_sk
having count(*) > 1
