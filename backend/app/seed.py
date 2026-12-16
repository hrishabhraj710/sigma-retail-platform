"""Idempotent local development seed script for SIGMA Phase 1 (synthetic data only)."""
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.tenant import Outlet, Tenant, User


def run_seed() -> None:
    settings = get_settings()
    if settings.APP_ENV.lower() == "production":
        raise RuntimeError("Refusing to run demo seed script in production environment.")
    db = SessionLocal()
    try:
        existing = db.query(User).filter(User.email == "demo.owner@example.com").first()
        if existing:
            print("Seed data already exists.")
            return

        tenant = Tenant(
            business_name="SIGMA Demo Supermart (Synthetic)",
            business_type="supermarket",
        )
        db.add(tenant)
        db.flush()

        user = User(
            tenant_id=tenant.id,
            name="Demo Owner",
            email="demo.owner@example.com",
            password_hash=hash_password("SigmaDemo123!"),
            role="owner",
            is_active=True,
        )
        db.add(user)

        outlets = [
            Outlet(
                tenant_id=tenant.id,
                outlet_name="Andheri West Store",
                outlet_code="STR-01",
                city="Mumbai",
                status="active",
            ),
            Outlet(
                tenant_id=tenant.id,
                outlet_name="Bandra Linking Store",
                outlet_code="STR-02",
                city="Mumbai",
                status="active",
            ),
        ]
        db.add_all(outlets)
        db.commit()
        print("Seeded synthetic SIGMA demo workspace: demo.owner@example.com / SigmaDemo123!")
    finally:
        db.close()


if __name__ == "__main__":
    run_seed()
