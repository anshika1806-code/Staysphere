-- Run SECOND (before triggers, so history can be loaded freely). Admin user is created by app.py on first start.
USE staysphere;

INSERT INTO room_categories(name,description) VALUES
('Single','Cosy room with one single bed'),('Double','Spacious room with a queen bed'),
('Deluxe','Premium room with city view and lounge'),('Suite','Luxury suite with living area and butler service');

INSERT INTO rooms(room_number,category_id,price_per_night,capacity,description,status) VALUES
('101',1,2000,1,'Garden facing single','Available'),('102',1,2200,1,'Quiet corner single','Available'),
('103',1,2000,1,'Single near lobby','Maintenance'),('201',2,3500,2,'Queen bed, balcony','Available'),
('202',2,3800,2,'Queen bed, courtyard view','Available'),('203',2,3500,3,'Family double with sofa bed','Available'),
('301',3,5500,3,'Deluxe, city view','Available'),('302',3,5800,3,'Deluxe, lounge access','Available'),
('303',3,6000,4,'Deluxe corner room','Available'),('401',4,9500,4,'Executive suite','Available'),
('402',4,12000,5,'Royal suite, private terrace','Occupied'),('403',4,15000,6,'Presidential suite','Available');

INSERT INTO customers(full_name,email,phone,address,id_proof_type,id_proof_number) VALUES
('Aarav Sharma','aarav.sharma@example.com','9810011001','12 MG Road, Delhi','Aadhaar','4521-8890-1123'),
('Priya Verma','priya.verma@example.com','9810011002','45 Park Street, Kolkata','Passport','N1234567'),
('Rohan Mehta','rohan.mehta@example.com','9810011003','7 Marine Drive, Mumbai','Driving License','MH02-2019-77881'),
('Sneha Iyer','sneha.iyer@example.com','9810011004','88 Anna Salai, Chennai','Voter ID','TN/12/345/678901'),
('Vikram Singh','vikram.singh@example.com','9810011005','3 Civil Lines, Jaipur','PAN','ABCPS1234K'),
('Ananya Gupta','ananya.gupta@example.com','9810011006','21 Sector 15, Gurugram','Aadhaar','7788-1200-3344'),
('Karan Malhotra','karan.malhotra@example.com','9810011007','9 Model Town, Ludhiana','Passport','K7654321'),
('Neha Kapoor','neha.kapoor@example.com','9810011008','55 Banjara Hills, Hyderabad','Aadhaar','9911-2233-4455');

INSERT INTO services(name,price,description) VALUES
('Breakfast Buffet',450,'Per person, per day'),('Airport Pickup',1200,'One-way transfer'),
('Laundry',300,'Per bag'),('Spa Session',2500,'60-minute massage'),
('Room Service Meal',600,'Any main course'),('Extra Bed',800,'Per night');

INSERT INTO bookings(booking_id,customer_id,room_id,check_in_date,check_out_date,guests,status,actual_check_in,actual_check_out,room_charges) VALUES
(1,1,4, CURDATE()-INTERVAL 100 DAY,CURDATE()-INTERVAL 97 DAY,2,'Checked-out',NOW()-INTERVAL 100 DAY,NOW()-INTERVAL 97 DAY,10500),
(2,2,7, CURDATE()-INTERVAL 80 DAY, CURDATE()-INTERVAL 77 DAY,2,'Checked-out',NOW()-INTERVAL 80 DAY, NOW()-INTERVAL 77 DAY,16500),
(3,3,10,CURDATE()-INTERVAL 60 DAY, CURDATE()-INTERVAL 58 DAY,3,'Checked-out',NOW()-INTERVAL 60 DAY, NOW()-INTERVAL 58 DAY,19000),
(4,4,1, CURDATE()-INTERVAL 45 DAY, CURDATE()-INTERVAL 43 DAY,1,'Checked-out',NOW()-INTERVAL 45 DAY, NOW()-INTERVAL 43 DAY,4000),
(5,5,5, CURDATE()-INTERVAL 30 DAY, CURDATE()-INTERVAL 27 DAY,2,'Checked-out',NOW()-INTERVAL 30 DAY, NOW()-INTERVAL 27 DAY,11400),
(6,6,8, CURDATE()-INTERVAL 20 DAY, CURDATE()-INTERVAL 18 DAY,2,'Checked-out',NOW()-INTERVAL 20 DAY, NOW()-INTERVAL 18 DAY,11600),
(7,7,2, CURDATE()-INTERVAL 10 DAY, CURDATE()-INTERVAL 8 DAY, 1,'Cancelled',NULL,NULL,4400),
(8,1,11,CURDATE()-INTERVAL 2 DAY,  CURDATE()+INTERVAL 1 DAY, 4,'Checked-in',NOW()-INTERVAL 2 DAY,NULL,36000),
(9,2,6, CURDATE()+INTERVAL 3 DAY,  CURDATE()+INTERVAL 5 DAY, 2,'Confirmed',NULL,NULL,7000),
(10,8,7,CURDATE()+INTERVAL 5 DAY,  CURDATE()+INTERVAL 8 DAY, 2,'Confirmed',NULL,NULL,16500),
(11,3,9,CURDATE()-INTERVAL 5 DAY,  CURDATE()-INTERVAL 3 DAY, 3,'Checked-out',NOW()-INTERVAL 5 DAY, NOW()-INTERVAL 3 DAY,12000);

INSERT INTO booking_services(booking_id,service_id,quantity,unit_price) VALUES
(1,1,3,450),(1,3,2,300),(2,2,1,1200),(2,4,1,2500),(3,1,4,450),(3,4,2,2500),
(5,5,2,600),(6,6,1,800),(8,1,3,450);

-- bills (12% GST) : total = (room + services) * 1.12
INSERT INTO bills(bill_id,booking_id,room_charges,service_charges,tax_amount,total_amount,payment_status) VALUES
(1,1,10500,1950,1494.00,13944.00,'Paid'),(2,2,16500,3700,2424.00,22624.00,'Paid'),
(3,3,19000,6800,3096.00,28896.00,'Paid'),(4,4,4000,0,480.00,4480.00,'Paid'),
(5,5,11400,1200,1512.00,14112.00,'Paid'),(6,6,11600,800,1488.00,13888.00,'Paid'),
(7,8,36000,1350,4482.00,41832.00,'Partially Paid'),(8,9,7000,0,840.00,7840.00,'Pending'),
(9,10,16500,0,1980.00,18480.00,'Partially Paid'),(10,11,12000,0,1440.00,13440.00,'Paid');

INSERT INTO payments(bill_id,amount,method,paid_at) VALUES
(1,13944,'UPI',NOW()-INTERVAL 97 DAY),(2,22624,'Card',NOW()-INTERVAL 77 DAY),
(3,28896,'Card',NOW()-INTERVAL 58 DAY),(4,4480,'Cash',NOW()-INTERVAL 43 DAY),
(5,14112,'UPI',NOW()-INTERVAL 27 DAY),(6,8000,'Cash',NOW()-INTERVAL 20 DAY),
(6,5888,'UPI',NOW()-INTERVAL 18 DAY),(7,20000,'Card',NOW()-INTERVAL 2 DAY),
(9,5000,'UPI',NOW()-INTERVAL 1 DAY),(10,13440,'Cash',NOW()-INTERVAL 3 DAY);
