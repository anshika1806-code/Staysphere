-- Run FOURTH.
USE staysphere;
DELIMITER $$

-- DB-level safety net against double booking (the app also checks inside a locked transaction)
DROP TRIGGER IF EXISTS trg_booking_no_overlap$$
CREATE TRIGGER trg_booking_no_overlap BEFORE INSERT ON bookings FOR EACH ROW
BEGIN
  IF NEW.status IN ('Confirmed','Checked-in') AND EXISTS (
       SELECT 1 FROM bookings WHERE room_id = NEW.room_id AND status IN ('Confirmed','Checked-in')
          AND check_in_date < NEW.check_out_date AND check_out_date > NEW.check_in_date) THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Double booking: room already reserved for these dates';
  END IF;
END$$

-- Finished bookings are final
DROP TRIGGER IF EXISTS trg_booking_status_guard$$
CREATE TRIGGER trg_booking_status_guard BEFORE UPDATE ON bookings FOR EACH ROW
BEGIN
  IF OLD.status IN ('Checked-out','Cancelled') AND NEW.status <> OLD.status THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Checked-out or cancelled bookings cannot change status';
  END IF;
END$$

-- Keeps room availability in sync with check-in / check-out
DROP TRIGGER IF EXISTS trg_booking_room_status$$
CREATE TRIGGER trg_booking_room_status AFTER UPDATE ON bookings FOR EACH ROW
BEGIN
  IF NEW.status <> OLD.status THEN
    IF NEW.status = 'Checked-in' THEN
      UPDATE rooms SET status = 'Occupied' WHERE room_id = NEW.room_id;
    ELSEIF NEW.status IN ('Checked-out','Cancelled') AND OLD.status = 'Checked-in' THEN
      UPDATE rooms SET status = 'Available' WHERE room_id = NEW.room_id;
    END IF;
  END IF;
END$$

-- Reject overpayment
DROP TRIGGER IF EXISTS trg_payment_no_overpay$$
CREATE TRIGGER trg_payment_no_overpay BEFORE INSERT ON payments FOR EACH ROW
BEGIN
  DECLARE v_total DECIMAL(10,2);
  DECLARE v_paid  DECIMAL(10,2);
  SELECT total_amount INTO v_total FROM bills WHERE bill_id = NEW.bill_id;
  SELECT COALESCE(SUM(amount), 0) INTO v_paid FROM payments WHERE bill_id = NEW.bill_id;
  IF v_paid + NEW.amount > v_total THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT = 'Payment exceeds the outstanding bill amount';
  END IF;
END$$

-- Re-derives bill payment status after each payment
DROP TRIGGER IF EXISTS trg_payment_update_bill$$
CREATE TRIGGER trg_payment_update_bill AFTER INSERT ON payments FOR EACH ROW
BEGIN
  UPDATE bills
     SET payment_status = CASE WHEN (SELECT SUM(amount) FROM payments WHERE bill_id = NEW.bill_id) >= total_amount
                               THEN 'Paid' ELSE 'Partially Paid' END
   WHERE bill_id = NEW.bill_id;
END$$

DELIMITER ;
