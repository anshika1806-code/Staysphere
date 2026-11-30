-- Viva / demo queries.  USE staysphere;
USE staysphere;

-- 1. INNER JOIN : booking with customer, room and category
SELECT b.booking_id, c.full_name, r.room_number, rc.name AS category, b.status
FROM bookings b JOIN customers c USING (customer_id) JOIN rooms r USING (room_id) JOIN room_categories rc USING (category_id);

-- 2. LEFT JOIN : customers who have never booked
SELECT c.full_name FROM customers c LEFT JOIN bookings b ON b.customer_id = c.customer_id WHERE b.booking_id IS NULL;

-- 3. RIGHT JOIN : every room, even those never booked
SELECT r.room_number, COUNT(b.booking_id) AS times_booked
FROM bookings b RIGHT JOIN rooms r ON r.room_id = b.room_id GROUP BY r.room_id, r.room_number ORDER BY times_booked DESC;

-- 4. GROUP BY + aggregate : revenue per payment method
SELECT method, COUNT(*) AS payments, SUM(amount) AS total, AVG(amount) AS average FROM payments GROUP BY method;

-- 5. GROUP BY + HAVING : customers with 2+ bookings
SELECT customer_id, COUNT(*) AS bookings FROM bookings GROUP BY customer_id HAVING COUNT(*) >= 2;

-- 6. Subquery : rooms free for a date range
SELECT room_number FROM rooms WHERE status <> 'Maintenance' AND room_id NOT IN (
  SELECT room_id FROM bookings WHERE status IN ('Confirmed','Checked-in')
  AND check_in_date < CURDATE() + INTERVAL 10 DAY AND check_out_date > CURDATE() + INTERVAL 7 DAY);

-- 7. Correlated subquery : customers who spent more than the average bill
SELECT full_name FROM customers c WHERE (
  SELECT SUM(bl.total_amount) FROM bookings b JOIN bills bl ON bl.booking_id = b.booking_id WHERE b.customer_id = c.customer_id
) > (SELECT AVG(total_amount) FROM bills);

-- 8. Many-to-many : services used per booking
SELECT b.booking_id, s.name, bs.quantity, bs.quantity * bs.unit_price AS amount
FROM booking_services bs JOIN bookings b USING (booking_id) JOIN services s USING (service_id);

-- 9. Views / stored procedures
SELECT * FROM v_booking_details LIMIT 5;
SELECT * FROM v_monthly_revenue;
CALL sp_monthly_revenue(YEAR(CURDATE()));

-- 10. Transaction with ROLLBACK (nothing is saved)
START TRANSACTION;
  UPDATE rooms SET price_per_night = price_per_night * 2;
  SELECT room_number, price_per_night FROM rooms LIMIT 3;
ROLLBACK;

-- 11. Trigger test (should fail with 'Double booking ...')
-- INSERT INTO bookings(customer_id,room_id,check_in_date,check_out_date,guests,room_charges)
-- VALUES (1, 6, CURDATE()+INTERVAL 4 DAY, CURDATE()+INTERVAL 6 DAY, 2, 7000);

-- 12. Index usage
EXPLAIN SELECT booking_id FROM bookings WHERE room_id = 7 AND status IN ('Confirmed','Checked-in');
