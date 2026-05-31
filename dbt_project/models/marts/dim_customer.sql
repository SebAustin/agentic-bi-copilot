select
    c_customer_sk,
    c_first_name,
    c_last_name,
    c_first_name || ' ' || c_last_name as full_name,
    c_email_address,
    c_birth_year
from {{ ref('stg_customer') }}
