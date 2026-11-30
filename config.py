import os


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "change-this-secret-in-production")
    # ---- MySQL ----
    MYSQL_HOST = os.getenv("MYSQL_HOST", "localhost")
    MYSQL_PORT = int(os.getenv("MYSQL_PORT", 3306))
    MYSQL_USER = os.getenv("MYSQL_USER", "root")
    MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD", "Teen@s123")   # <-- change to your MySQL password
    MYSQL_DB = os.getenv("MYSQL_DB", "staysphere")
    # ---- MongoDB ----
    MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    MONGO_DB = os.getenv("MONGO_DB", "staysphere")
    # ---- Default admin (created on first start if the admins table is empty) ----
    DEFAULT_ADMIN_USER = os.getenv("ADMIN_USER", "admin")
    DEFAULT_ADMIN_PASS = os.getenv("ADMIN_PASS", "admin123")
