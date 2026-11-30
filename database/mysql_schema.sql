-- StaySphere : MySQL 8.x schema (3NF).  Run FIRST.
DROP DATABASE IF EXISTS staysphere;
CREATE DATABASE staysphere CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE staysphere;

CREATE TABLE admins (
  admin_id      INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(50)  NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  full_name     VARCHAR(100) NOT NULL,
  created_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- customer_id is the COMMON IDENTIFIER also stored in every MongoDB customer document
CREATE TABLE customers (
  customer_id     INT AUTO_INCREMENT PRIMARY KEY,
  full_name       VARCHAR(100) NOT NULL,
  email           VARCHAR(120) NOT NULL UNIQUE,
  phone           VARCHAR(20)  NOT NULL,
  address         VARCHAR(255),
  id_proof_type   ENUM('Aadhaar','Passport','Driving License','Voter ID','PAN') NOT NULL,
  id_proof_number VARCHAR(40)  NOT NULL,
  created_at      TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_id_proof (id_proof_type, id_proof_number),
  CONSTRAINT chk_phone_len CHECK (CHAR_LENGTH(phone) >= 7)
) ENGINE=InnoDB;

CREATE TABLE room_categories (            -- 1 category -> many rooms (one-to-many)
  category_id INT AUTO_INCREMENT PRIMARY KEY,
  name        ENUM('Single','Double','Deluxe','Suite') NOT NULL UNIQUE,
  description VARCHAR(255)
) ENGINE=InnoDB;

CREATE TABLE rooms (
  room_id        INT AUTO_INCREMENT PRIMARY KEY,
  room_number    VARCHAR(10)  NOT NULL UNIQUE,
  category_id    INT NOT NULL,
  price_per_night DECIMAL(10,2) NOT NULL,
  capacity       INT NOT NULL,
  description    VARCHAR(255),
  status         ENUM('Available','Occupied','Maintenance') NOT NULL DEFAULT 'Available',
  CONSTRAINT fk_room_cat FOREIGN KEY (category_id) REFERENCES room_categories(category_id),
  CONSTRAINT chk_price CHECK (price_per_night > 0),
  CONSTRAINT chk_capacity CHECK (capacity BETWEEN 1 AND 10),
  INDEX idx_rooms_status (status),
  INDEX idx_rooms_category (category_id)
) ENGINE=InnoDB;

CREATE TABLE bookings (                   -- customer 1->M bookings, room 1->M bookings
  booking_id       INT AUTO_INCREMENT PRIMARY KEY,
  customer_id      INT NOT NULL,
  room_id          INT NOT NULL,
  check_in_date    DATE NOT NULL,
  check_out_date   DATE NOT NULL,
  guests           INT NOT NULL DEFAULT 1,
  status           ENUM('Confirmed','Checked-in','Checked-out','Cancelled') NOT NULL DEFAULT 'Confirmed',
  actual_check_in  DATETIME NULL,
  actual_check_out DATETIME NULL,
  room_charges     DECIMAL(10,2) NOT NULL,   -- snapshot of price at booking time (price may change later)
  created_at       TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_bk_cust FOREIGN KEY (customer_id) REFERENCES customers(customer_id),
  CONSTRAINT fk_bk_room FOREIGN KEY (room_id) REFERENCES rooms(room_id),
  CONSTRAINT chk_dates CHECK (check_out_date > check_in_date),
  CONSTRAINT chk_guests CHECK (guests >= 1),
  INDEX idx_bk_overlap (room_id, status, check_in_date, check_out_date),
  INDEX idx_bk_customer (customer_id)
) ENGINE=InnoDB;

CREATE TABLE bills (                      -- booking 1 <-> 1 bill (UNIQUE FK => one-to-one)
  bill_id         INT AUTO_INCREMENT PRIMARY KEY,
  booking_id      INT NOT NULL UNIQUE,
  room_charges    DECIMAL(10,2) NOT NULL,
  service_charges DECIMAL(10,2) NOT NULL DEFAULT 0,
  tax_amount      DECIMAL(10,2) NOT NULL DEFAULT 0,
  total_amount    DECIMAL(10,2) NOT NULL,
  payment_status  ENUM('Pending','Partially Paid','Paid') NOT NULL DEFAULT 'Pending',
  generated_at    TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_bill_bk FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE payments (                   -- bill 1 -> M payments (instalments)
  payment_id INT AUTO_INCREMENT PRIMARY KEY,
  bill_id    INT NOT NULL,
  amount     DECIMAL(10,2) NOT NULL,
  method     ENUM('Cash','Card','UPI') NOT NULL,
  paid_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_pay_bill FOREIGN KEY (bill_id) REFERENCES bills(bill_id),
  CONSTRAINT chk_amount CHECK (amount > 0),
  INDEX idx_pay_date (paid_at)
) ENGINE=InnoDB;

CREATE TABLE services (
  service_id  INT AUTO_INCREMENT PRIMARY KEY,
  name        VARCHAR(80) NOT NULL UNIQUE,
  price       DECIMAL(10,2) NOT NULL,
  description VARCHAR(255),
  CONSTRAINT chk_service_price CHECK (price >= 0)
) ENGINE=InnoDB;

CREATE TABLE booking_services (           -- MANY-TO-MANY: bookings <-> services
  booking_id INT NOT NULL,
  service_id INT NOT NULL,
  quantity   INT NOT NULL DEFAULT 1,
  unit_price DECIMAL(10,2) NOT NULL,      -- historical price snapshot
  added_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (booking_id, service_id),
  CONSTRAINT fk_bs_bk FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE,
  CONSTRAINT fk_bs_sv FOREIGN KEY (service_id) REFERENCES services(service_id),
  CONSTRAINT chk_qty CHECK (quantity > 0)
) ENGINE=InnoDB;

-- Outbox used for MySQL -> MongoDB compensation / retry (see README "Synchronisation")
CREATE TABLE sync_outbox (
  outbox_id    INT AUTO_INCREMENT PRIMARY KEY,
  kind         VARCHAR(40) NOT NULL,
  payload      TEXT NOT NULL,
  status       ENUM('Pending','Done') NOT NULL DEFAULT 'Pending',
  attempts     INT NOT NULL DEFAULT 0,
  created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  processed_at DATETIME NULL,
  INDEX idx_outbox_status (status)
) ENGINE=InnoDB;
