-- Run THIRD.  (Workbench: run the whole script.  CLI: mysql -u root -p < file)
USE staysphere;
DELIMITER $$

-- Creates or refreshes the bill of a booking (room + services + 12% tax) and re-derives payment status.
-- USED BY THE FLASK APP after booking creation, adding a service and check-out.
DROP PROCEDURE IF EXISTS sp_generate_bill$$
CREATE PROCEDURE sp_generate_bill(IN p_booking_id INT)
BEGIN
  DECLARE v_room  DECIMAL(10,2);
  DECLARE v_serv  DECIMAL(10,2);
  DECLARE v_tax   DECIMAL(10,2);
  DECLARE v_total DECIMAL(10,2);
  DECLARE v_paid  DECIMAL(10,2) DEFAULT 0;
  DECLARE v_bill  INT;

  SELECT room_charges INTO v_room FROM bookings WHERE booking_id = p_booking_id;
  IF v_room IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Booking not found';
  END IF;
  SELECT COALESCE(SUM(quantity * unit_price), 0) INTO v_serv FROM booking_services WHERE booking_id = p_booking_id;
  SET v_tax   = ROUND((v_room + v_serv) * 0.12, 2);
  SET v_total = v_room + v_serv + v_tax;

  INSERT INTO bills(booking_id, room_charges, service_charges, tax_amount, total_amount)
  VALUES (p_booking_id, v_room, v_serv, v_tax, v_total)
  ON DUPLICATE KEY UPDATE room_charges = v_room, service_charges = v_serv,
                          tax_amount = v_tax, total_amount = v_total;

  SELECT bill_id INTO v_bill FROM bills WHERE booking_id = p_booking_id;
  SELECT COALESCE(SUM(amount), 0) INTO v_paid FROM payments WHERE bill_id = v_bill;
  UPDATE bills SET payment_status = CASE WHEN v_paid >= v_total THEN 'Paid'
                                         WHEN v_paid > 0 THEN 'Partially Paid' ELSE 'Pending' END
  WHERE bill_id = v_bill;
END$$

-- Pure-SQL version of the booking transaction (the Flask app does the same with Python + FOR UPDATE).
-- Demo: CALL sp_create_booking(1, 12, CURDATE()+INTERVAL 20 DAY, CURDATE()+INTERVAL 22 DAY, 2, @id); SELECT @id;
DROP PROCEDURE IF EXISTS sp_create_booking$$
CREATE PROCEDURE sp_create_booking(IN p_customer INT, IN p_room INT, IN p_in DATE, IN p_out DATE,
                                   IN p_guests INT, OUT p_booking_id INT)
BEGIN
  DECLARE v_price DECIMAL(10,2);
  DECLARE v_conflict INT DEFAULT 0;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    ROLLBACK;
    RESIGNAL;
  END;

  START TRANSACTION;
  SELECT price_per_night INTO v_price FROM rooms WHERE room_id = p_room FOR UPDATE;   -- row lock = concurrency safe
  IF v_price IS NULL THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Room not found';
  END IF;
  SELECT COUNT(*) INTO v_conflict FROM bookings
   WHERE room_id = p_room AND status IN ('Confirmed','Checked-in')
     AND check_in_date < p_out AND check_out_date > p_in;
  IF v_conflict > 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Room already booked for the selected dates';
  END IF;
  INSERT INTO bookings(customer_id, room_id, check_in_date, check_out_date, guests, room_charges)
  VALUES (p_customer, p_room, p_in, p_out, p_guests, v_price * DATEDIFF(p_out, p_in));
  SET p_booking_id = LAST_INSERT_ID();
  CALL sp_generate_bill(p_booking_id);
  COMMIT;
END$$

DROP PROCEDURE IF EXISTS sp_cancel_booking$$
CREATE PROCEDURE sp_cancel_booking(IN p_booking_id INT)
BEGIN
  UPDATE bookings SET status = 'Cancelled' WHERE booking_id = p_booking_id AND status = 'Confirmed';
  IF ROW_COUNT() = 0 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Only confirmed bookings can be cancelled';
  END IF;
END$$

DROP PROCEDURE IF EXISTS sp_monthly_revenue$$
CREATE PROCEDURE sp_monthly_revenue(IN p_year INT)
BEGIN
  SELECT MONTHNAME(paid_at) AS month_name, MONTH(paid_at) AS m, SUM(amount) AS revenue, COUNT(*) AS payments
  FROM payments WHERE YEAR(paid_at) = p_year
  GROUP BY MONTH(paid_at), MONTHNAME(paid_at) ORDER BY m;
END$$

DELIMITER ;
