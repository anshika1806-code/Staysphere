-- Run FIFTH.
USE staysphere;

CREATE OR REPLACE VIEW v_booking_details AS
SELECT b.booking_id, b.customer_id, c.full_name AS customer_name, b.room_id, r.room_number,
       rc.name AS category, b.check_in_date, b.check_out_date,
       DATEDIFF(b.check_out_date, b.check_in_date) AS nights, b.guests, b.status,
       b.actual_check_in, b.actual_check_out, b.room_charges, bl.total_amount, bl.payment_status
FROM bookings b
JOIN customers c        ON c.customer_id = b.customer_id
JOIN rooms r            ON r.room_id = b.room_id
JOIN room_categories rc ON rc.category_id = r.category_id
LEFT JOIN bills bl      ON bl.booking_id = b.booking_id;

CREATE OR REPLACE VIEW v_bill_summary AS
SELECT bl.bill_id, bl.booking_id, c.full_name AS customer_name, r.room_number, b.status AS booking_status,
       bl.room_charges, bl.service_charges, bl.tax_amount, bl.total_amount,
       COALESCE(SUM(p.amount), 0) AS paid_amount,
       bl.total_amount - COALESCE(SUM(p.amount), 0) AS balance,
       bl.payment_status
FROM bills bl
JOIN bookings b  ON b.booking_id = bl.booking_id
JOIN customers c ON c.customer_id = b.customer_id
JOIN rooms r     ON r.room_id = b.room_id
LEFT JOIN payments p ON p.bill_id = bl.bill_id
GROUP BY bl.bill_id, bl.booking_id, c.full_name, r.room_number, b.status, bl.room_charges,
         bl.service_charges, bl.tax_amount, bl.total_amount, bl.payment_status;

CREATE OR REPLACE VIEW v_monthly_revenue AS
SELECT DATE_FORMAT(paid_at, '%Y-%m') AS month, SUM(amount) AS revenue, COUNT(*) AS payments
FROM payments GROUP BY DATE_FORMAT(paid_at, '%Y-%m');

CREATE OR REPLACE VIEW v_customer_booking_summary AS
SELECT c.customer_id, c.full_name, c.email, COUNT(b.booking_id) AS total_bookings,
       COALESCE(SUM(b.status = 'Cancelled'), 0) AS cancelled,
       COALESCE(SUM(CASE WHEN b.status <> 'Cancelled' THEN bl.total_amount END), 0) AS total_billed
FROM customers c
LEFT JOIN bookings b ON b.customer_id = c.customer_id
LEFT JOIN bills bl   ON bl.booking_id = b.booking_id
GROUP BY c.customer_id, c.full_name, c.email;
