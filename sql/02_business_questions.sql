-- Tables: orders, refunds (cleaned); raw_orders, stores, experiment, rider_cost, costs (loaded by src/run_questions.py)

-- name: setup
CREATE OR REPLACE VIEW delivered AS SELECT * FROM orders WHERE status = 'DELIVERED';
CREATE OR REPLACE VIEW launch AS SELECT * FROM delivered WHERE since_launch;

-- Every night-enabled store x every night since launch, including nights with no orders
CREATE OR REPLACE VIEW store_nights AS
SELECT s.store_id, s.city, d.order_date_ist
FROM stores s
CROSS JOIN (SELECT strftime(x, '%Y-%m-%d') AS order_date_ist
            FROM range(DATE '2026-09-28', DATE '2026-11-23', INTERVAL 1 DAY) t(x)) d
WHERE s.night_enabled;

-- Order margin BEFORE night store cost
CREATE OR REPLACE VIEW margin AS
SELECT o.*,
       c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee
       - r.rider_cost_per_order - c.packaging_cost_per_order AS pre_store_margin
FROM launch o
JOIN rider_cost r ON r.hour = o.hour_ist
CROSS JOIN costs c;

CREATE OR REPLACE VIEW city_night AS
WITH store_cost AS (
  SELECT city, SUM(c.night_store_cost_per_store_per_night_inr) AS store_cost
  FROM store_nights CROSS JOIN costs c GROUP BY city),
m AS (
  SELECT city, COUNT(*) AS orders, SUM(pre_store_margin) AS pre_margin, SUM(refund_amount) AS refunded
  FROM margin WHERE is_night GROUP BY city)
SELECT * FROM m JOIN store_cost USING (city);

-- name: Q1 | Delivered orders after cleaning
SELECT COUNT(*) AS delivered_orders FROM delivered;

-- name: Q2 | Net GMV by city since launch
SELECT RANK() OVER (ORDER BY SUM(gmv - refund_amount) DESC) AS city_rank, city,
       ROUND(SUM(gmv - refund_amount), 2) AS net_gmv
FROM launch GROUP BY city ORDER BY city_rank;

-- name: Q3 | Night share of orders since launch (%)
SELECT ROUND(100.0 * AVG(is_night::INT), 2) AS night_share_pct FROM launch;

-- name: Q4 | Average order value since launch
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period, ROUND(AVG(gmv), 2) AS aov
FROM launch GROUP BY period ORDER BY period DESC;

-- name: Q5 | On-time delivery since launch (%)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0 * AVG((delivered_minutes <= promised_minutes)::INT), 2) AS on_time_pct
FROM launch GROUP BY period ORDER BY period DESC;

-- name: Q6 | Contribution margin per order since launch
SELECT 'night' AS period,
       ROUND((SUM(pre_margin) - SUM(store_cost)) / SUM(orders), 2) AS cm_per_order,
       ROUND((SUM(pre_margin) - SUM(store_cost) - SUM(refunded)) / SUM(orders), 2) AS cm_if_refunds_deducted
FROM city_night
UNION ALL
SELECT 'day', ROUND(AVG(pre_store_margin), 2), ROUND(AVG(pre_store_margin - refund_amount), 2)
FROM margin WHERE NOT is_night;

-- name: Q7 | Night contribution margin per order by city (worst first)
SELECT city, ROUND((pre_margin - store_cost) / orders, 2) AS cm_per_night_order
FROM city_night ORDER BY cm_per_night_order;

-- name: Q8 | Night repeat rate (%)
SELECT COUNT(*) AS night_customers,
       COUNT(*) FILTER (WHERE n >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE n >= 2) / COUNT(*), 2) AS repeat_rate_pct
FROM (SELECT customer_id, COUNT(*) AS n FROM launch WHERE is_night GROUP BY customer_id);

-- name: Q9 | Refund rate since launch (% of GMV)
SELECT CASE WHEN is_night THEN 'night' ELSE 'day' END AS period,
       ROUND(100.0 * SUM(refund_amount) / SUM(gmv), 2) AS refund_rate_pct
FROM launch GROUP BY period ORDER BY period DESC;

-- name: Q10 | Duplicate order rows removed
SELECT COUNT(*) - COUNT(DISTINCT order_id) AS duplicate_rows FROM raw_orders;

-- name: Q11 | Raw rows stamped in UTC
SELECT COUNT(*) AS utc_rows FROM raw_orders WHERE created_at LIKE '%Z';

-- name: Q12 | Night orders per assigned user since launch
WITH per_user AS (
  SELECT e.experiment_group, e.customer_id, COUNT(o.order_id) AS night_orders
  FROM experiment e
  LEFT JOIN launch o ON o.customer_id = e.customer_id AND o.is_night
  GROUP BY ALL),
g AS (
  SELECT experiment_group, COUNT(*) AS assigned_users, SUM(night_orders) AS night_orders,
         AVG(night_orders) AS per_user
  FROM per_user GROUP BY experiment_group)
SELECT experiment_group, assigned_users, night_orders, ROUND(per_user, 4) AS night_orders_per_user,
       ROUND(100 * (per_user / MAX(per_user) FILTER (WHERE experiment_group = 'control') OVER () - 1), 2) AS lift_pct
FROM g ORDER BY experiment_group;
