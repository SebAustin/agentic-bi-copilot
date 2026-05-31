# TPC-DS Schema Reference

All tables live in `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL` (10 TB scale factor).

## STORE_SALES

Primary fact table. One row per line item in a store transaction.

| Column | Type | Description |
|---|---|---|
| `ss_sold_date_sk` | INTEGER | FK to DATE_DIM.d_date_sk |
| `ss_sold_time_sk` | INTEGER | FK to TIME_DIM.t_time_sk |
| `ss_item_sk` | INTEGER | FK to ITEM.i_item_sk |
| `ss_customer_sk` | INTEGER | FK to CUSTOMER.c_customer_sk (nullable) |
| `ss_cdemo_sk` | INTEGER | FK to CUSTOMER_DEMOGRAPHICS |
| `ss_hdemo_sk` | INTEGER | FK to HOUSEHOLD_DEMOGRAPHICS |
| `ss_addr_sk` | INTEGER | FK to CUSTOMER_ADDRESS |
| `ss_store_sk` | INTEGER | FK to STORE.s_store_sk |
| `ss_promo_sk` | INTEGER | FK to PROMOTION |
| `ss_ticket_number` | BIGINT | Transaction (basket) identifier |
| `ss_quantity` | INTEGER | Units sold |
| `ss_wholesale_cost` | DECIMAL(7,2) | Cost to the retailer |
| `ss_list_price` | DECIMAL(7,2) | Catalogue list price |
| `ss_sales_price` | DECIMAL(7,2) | Actual selling price |
| `ss_ext_discount_amt` | DECIMAL(7,2) | Extended discount |
| `ss_ext_sales_price` | DECIMAL(7,2) | `ss_sales_price * ss_quantity` |
| `ss_ext_wholesale_cost` | DECIMAL(7,2) | `ss_wholesale_cost * ss_quantity` |
| `ss_ext_list_price` | DECIMAL(7,2) | `ss_list_price * ss_quantity` |
| `ss_ext_tax` | DECIMAL(7,2) | Tax charged |
| `ss_coupon_amt` | DECIMAL(7,2) | Coupon value applied |
| `ss_net_paid` | DECIMAL(7,2) | Amount paid after discounts and coupons |
| `ss_net_paid_inc_tax` | DECIMAL(7,2) | `ss_net_paid + ss_ext_tax` |
| `ss_net_profit` | DECIMAL(7,2) | `ss_net_paid - ss_ext_wholesale_cost` |

**Common aggregations:** `SUM(ss_net_paid)` for revenue, `AVG(ss_net_paid / NULLIF(ss_quantity,0))` for average unit price, `COUNT(DISTINCT ss_ticket_number)` for transaction count.

---

## STORE_RETURNS

One row per returned line item. Joined to STORE_SALES on `(sr_item_sk, sr_ticket_number)`.

| Column | Type | Description |
|---|---|---|
| `sr_returned_date_sk` | INTEGER | FK to DATE_DIM |
| `sr_return_time_sk` | INTEGER | FK to TIME_DIM |
| `sr_item_sk` | INTEGER | FK to ITEM |
| `sr_customer_sk` | INTEGER | FK to CUSTOMER (nullable) |
| `sr_cdemo_sk` | INTEGER | FK to CUSTOMER_DEMOGRAPHICS |
| `sr_hdemo_sk` | INTEGER | FK to HOUSEHOLD_DEMOGRAPHICS |
| `sr_addr_sk` | INTEGER | FK to CUSTOMER_ADDRESS |
| `sr_store_sk` | INTEGER | FK to STORE |
| `sr_reason_sk` | INTEGER | FK to REASON |
| `sr_ticket_number` | BIGINT | Original transaction identifier |
| `sr_return_quantity` | INTEGER | Units returned |
| `sr_return_amt` | DECIMAL(7,2) | Refund amount |
| `sr_return_tax` | DECIMAL(7,2) | Tax refunded |
| `sr_return_amt_inc_tax` | DECIMAL(7,2) | `sr_return_amt + sr_return_tax` |
| `sr_fee` | DECIMAL(7,2) | Restocking or processing fee |
| `sr_return_ship_cost` | DECIMAL(7,2) | Return shipping cost |
| `sr_refunded_cash` | DECIMAL(7,2) | Cash portion of refund |
| `sr_reversed_charge` | DECIMAL(7,2) | Credit card reversal amount |
| `sr_store_credit` | DECIMAL(7,2) | Store credit issued |
| `sr_net_loss` | DECIMAL(7,2) | Net loss to the store |

**Common aggregation:** `SUM(sr_return_amt) / NULLIF(SUM(ss_net_paid), 0)` for return rate.

---

## CUSTOMER

One row per customer. Slowly-changing dimension (Type 2), use `c_customer_sk` as surrogate key.

| Column | Type | Description |
|---|---|---|
| `c_customer_sk` | INTEGER | Surrogate key |
| `c_customer_id` | CHAR(16) | Natural / business key |
| `c_current_cdemo_sk` | INTEGER | FK to CUSTOMER_DEMOGRAPHICS |
| `c_current_hdemo_sk` | INTEGER | FK to HOUSEHOLD_DEMOGRAPHICS |
| `c_current_addr_sk` | INTEGER | FK to CUSTOMER_ADDRESS |
| `c_first_shipto_date_sk` | INTEGER | FK to DATE_DIM (first shipment date) |
| `c_first_sales_date_sk` | INTEGER | FK to DATE_DIM (first purchase date) |
| `c_salutation` | CHAR(10) | Mr, Mrs, Dr, etc. |
| `c_first_name` | CHAR(20) | |
| `c_last_name` | CHAR(30) | |
| `c_preferred_cust_flag` | CHAR(1) | `Y` / `N` |
| `c_birth_day` | INTEGER | Day of birth (1–31) |
| `c_birth_month` | INTEGER | Month of birth (1–12) |
| `c_birth_year` | INTEGER | Four-digit birth year |
| `c_birth_country` | VARCHAR(20) | Country of birth |
| `c_login` | CHAR(13) | Login handle |
| `c_email_address` | CHAR(50) | |
| `c_last_review_date` | CHAR(10) | Date of last product review |

---

## ITEM

One row per item/SKU version. Slowly-changing dimension (Type 2).

| Column | Type | Description |
|---|---|---|
| `i_item_sk` | INTEGER | Surrogate key |
| `i_item_id` | CHAR(16) | Natural key |
| `i_rec_start_date` | DATE | SCD effective start |
| `i_rec_end_date` | DATE | SCD effective end (NULL = current) |
| `i_item_desc` | VARCHAR(200) | Long description |
| `i_current_price` | DECIMAL(7,2) | Current list price |
| `i_wholesale_cost` | DECIMAL(7,2) | Wholesale cost |
| `i_brand_id` | INTEGER | Brand identifier |
| `i_brand` | CHAR(50) | Brand name |
| `i_class_id` | INTEGER | Class identifier |
| `i_class` | CHAR(50) | Class name |
| `i_category_id` | INTEGER | Category identifier |
| `i_category` | CHAR(50) | Category name (Books, Electronics, Home, etc.) |
| `i_manufact_id` | INTEGER | Manufacturer identifier |
| `i_manufact` | CHAR(50) | Manufacturer name |
| `i_size` | CHAR(20) | Size descriptor |
| `i_formulation` | CHAR(20) | Formulation or flavour |
| `i_color` | CHAR(20) | Color |
| `i_units` | CHAR(10) | Unit of measure |
| `i_container` | CHAR(10) | Packaging type |
| `i_manager_id` | INTEGER | Manager responsible for category |
| `i_product_name` | CHAR(50) | Product name |

**Common filters:** `i_category IN ('Books','Electronics','Home','Music','Sports')`.

---

## STORE

One row per store version (SCD Type 2). Use `s_store_sk` as the surrogate key for joins to fact tables.

| Column | Type | Description |
|---|---|---|
| `s_store_sk` | INTEGER | Surrogate key |
| `s_store_id` | CHAR(16) | Natural key |
| `s_rec_start_date` | DATE | SCD effective start |
| `s_rec_end_date` | DATE | SCD effective end |
| `s_closed_date_sk` | INTEGER | FK to DATE_DIM (store closure date, nullable) |
| `s_store_name` | VARCHAR(50) | Store display name |
| `s_number_employees` | INTEGER | Headcount |
| `s_floor_space` | INTEGER | Floor area in sq ft |
| `s_hours` | CHAR(20) | Trading hours (e.g. `8AM-12AM`) |
| `s_manager` | VARCHAR(40) | Store manager name |
| `s_market_id` | INTEGER | Market region identifier |
| `s_geography_class` | VARCHAR(100) | Geographic classification |
| `s_market_desc` | VARCHAR(100) | Market description |
| `s_market_manager` | VARCHAR(40) | Regional manager |
| `s_division_id` | INTEGER | Division identifier |
| `s_division_name` | VARCHAR(50) | Division name |
| `s_company_id` | INTEGER | Company identifier |
| `s_company_name` | VARCHAR(50) | Company name |
| `s_street_number` | VARCHAR(10) | Street number |
| `s_street_name` | VARCHAR(60) | Street name |
| `s_street_type` | CHAR(15) | Street type (Ave, Blvd, etc.) |
| `s_suite_number` | CHAR(10) | Suite or unit |
| `s_city` | VARCHAR(60) | City |
| `s_county` | VARCHAR(30) | County |
| `s_state` | CHAR(2) | Two-letter state code |
| `s_zip` | CHAR(10) | Postal code |
| `s_country` | VARCHAR(20) | Country |
| `s_gmt_offset` | DECIMAL(5,2) | UTC offset |
| `s_tax_precentage` | DECIMAL(5,2) | Local sales tax rate (note: column name typo is in TPC-DS spec) |

---

## DATE_DIM

Standard date dimension. One row per calendar day.

| Column | Type | Description |
|---|---|---|
| `d_date_sk` | INTEGER | Surrogate key — join target for all fact `*_date_sk` FKs |
| `d_date_id` | CHAR(16) | Natural key |
| `d_date` | DATE | Calendar date |
| `d_month_seq` | INTEGER | Sequential month number (months since epoch) |
| `d_week_seq` | INTEGER | Sequential week number |
| `d_quarter_seq` | INTEGER | Sequential quarter number |
| `d_year` | INTEGER | Four-digit year (e.g. `2003`) |
| `d_dow` | INTEGER | Day of week (0 = Sunday) |
| `d_moy` | INTEGER | Month of year (1–12) |
| `d_dom` | INTEGER | Day of month (1–31) |
| `d_qoy` | INTEGER | Quarter of year (1–4) |
| `d_fy_year` | INTEGER | Fiscal year |
| `d_fy_quarter_seq` | INTEGER | Fiscal quarter sequence |
| `d_fy_week_seq` | INTEGER | Fiscal week sequence |
| `d_day_name` | CHAR(9) | Full day name (Monday, Tuesday, …) |
| `d_quarter_name` | CHAR(6) | E.g. `2003Q4` — use for quarter filtering |
| `d_holiday` | CHAR(1) | `Y` if public holiday |
| `d_weekend` | CHAR(1) | `Y` if Saturday or Sunday |
| `d_following_holiday` | CHAR(1) | `Y` if day after a holiday |
| `d_first_dom` | INTEGER | `d_date_sk` of the first day of the month |
| `d_last_dom` | INTEGER | `d_date_sk` of the last day of the month |
| `d_same_day_ly` | INTEGER | `d_date_sk` of the same date last year |
| `d_same_day_lq` | INTEGER | `d_date_sk` of the same date last quarter |
| `d_current_day` | CHAR(1) | `Y` if this row represents today |
| `d_current_week` | CHAR(1) | `Y` if this row is in the current week |
| `d_current_month` | CHAR(1) | |
| `d_current_quarter` | CHAR(1) | |
| `d_current_year` | CHAR(1) | |

**Common patterns:**
- Filter by year: `WHERE d.d_year = 2003`
- Filter by quarter: `WHERE d.d_quarter_name = '2003Q4'`
- Year-over-year: join DATE_DIM twice on `d_same_day_ly`
