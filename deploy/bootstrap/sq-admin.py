import os

from sqlalchemy import select

from backend.app.core.database import SessionLocal
from backend.app.core.security import hash_password
from backend.app.models import User

username = os.getenv("ADMIN_USERNAME", "admin")
password = os.getenv("ADMIN_PASSWORD", "")

if not password:
    raise SystemExit("ADMIN_PASSWORD is required")

db = SessionLocal()
try:
    user = db.scalar(select(User).where(User.username == username))
    if user is None:
        user = User(username=username, password_hash=hash_password(password), role="admin")
        db.add(user)
        print(f"created admin: {username}")
    else:
        user.password_hash = hash_password(password)
        user.role = "admin"
        print(f"updated admin: {username}")
    db.commit()
finally:
    db.close()
