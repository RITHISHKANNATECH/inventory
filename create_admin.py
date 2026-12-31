from werkzeug.security import generate_password_hash
from db import get_db_connection
import getpass

username = input("Enter admin username: ").strip()
password = getpass.getpass("Enter admin password: ")

if not username or not password:
    print("Username and password cannot be empty.")
    raise SystemExit

connection = get_db_connection()

if connection is None:
    print("Database connection failed.")
    raise SystemExit

cursor = connection.cursor()

try:
    cursor.execute(
        "SELECT user_id FROM users WHERE username = %s",
        (username,)
    )

    if cursor.fetchone():
        print("Username already exists.")
    else:
        hashed_password = generate_password_hash(password)

        cursor.execute(
            """
            INSERT INTO users (username, password, role)
            VALUES (%s, %s, %s)
            """,
            (username, hashed_password, "admin")
        )

        connection.commit()
        print("Admin account created successfully!")

except Exception as e:
    connection.rollback()
    print("Error:", e)

finally:
    cursor.close()
    connection.close()