
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.security import hash_password
from app.database.session import SessionLocal
from app.models.enums import UserRole
from app.models.user import User


def main() -> None:
    print("\n=== Accommodation Management: Admin Setup ===\n")

    email = input("Enter admin email: ").strip().lower()
    full_name = input("Enter admin full name: ").strip()

    if not email or not full_name:
        print("Email and full name are required.")
        sys.exit(1)

    password = getpass.getpass("Enter admin password: ")
    confirm_password = getpass.getpass("Confirm admin password: ")

    if password != confirm_password:
        print("Passwords do not match.")
        sys.exit(1)

    if len(password) < 12 or len(password) > 128:
        print("Password must contain between 12 and 128 characters.")
        sys.exit(1)

    if (
        not any(c.islower() for c in password)
        or not any(c.isupper() for c in password)
        or not any(c.isdigit() for c in password)
        or not any(not c.isalnum() for c in password)
    ):
        print(
            "Password must contain lowercase, uppercase, "
            "numeric, and special characters."
        )
        sys.exit(1)

    try:
        with SessionLocal() as db:
            existing_admin = db.scalar(
                select(User).where(User.role == UserRole.ADMIN)
            )

            if existing_admin:
                print(
                    f"A primary Admin account already exists ({existing_admin.email})."
                )
                print("Only one primary Admin account is allowed.")
                sys.exit(1)

            existing_user = db.scalar(
                select(User).where(
                    func.lower(User.email) == email
                )
            )

            if existing_user:
                print("An account with this email already exists.")
                print("No account was modified.")
                sys.exit(1)

            admin = User(
                email=email,
                full_name=full_name,
                password_hash=hash_password(password),
                role=UserRole.ADMIN,
                is_active=True,
            )

            db.add(admin)
            db.commit()
            db.refresh(admin)

            print("\nAdmin account created successfully!")
            print(f"Email: {admin.email}")
            print(f"Role: {admin.role.value}")
            print(f"User ID: {admin.id}")

    except SQLAlchemyError:
        print("Database error. Admin account was not created.")
        sys.exit(1)


if __name__ == "__main__":
    main()
