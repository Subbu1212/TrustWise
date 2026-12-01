from sqlalchemy import select

from app.core.auth import hash_password, record_audit_log
from app.core.database import AsyncSessionLocal
from app.models.trust import ComplianceRecord, Trust, TrustUser


async def seed_default_trust_and_admin() -> None:
    async with AsyncSessionLocal() as db:
        existing_trust = await db.scalar(select(Trust).limit(1))
        if existing_trust is not None:
            return

        trust = Trust(
            code="SEVA-001",
            name="Seva Charitable & Educational Trust",
            registration_number="E-12345/MUM",
            pan_number="AAATS1234E",
            section_12a_number="AAATS1234E20214",
            section_80g_number="AAATS1234E20215",
        )
        db.add(trust)
        await db.flush()

        admin = TrustUser(
            trust_id=trust.id,
            full_name="Shubham Prakash",
            email="admin@sevatrust.org",
            password_hash=hash_password("Admin@123"),
            role="TRUST_ADMIN",
            is_active=True,
        )
        db.add(admin)
        await db.flush()

        db.add(
            ComplianceRecord(
                trust_id=trust.id,
                fiscal_year="2025-26",
                filing_type="AUDIT_10B",
                status="PENDING",
                notes="Annual statutory audit form 10B due before 30 Sep",
            )
        )

        await record_audit_log(
            db=db,
            trust_id=trust.id,
            actor=admin,
            action="TRUST_INITIALIZED",
            entity_type="Trust",
            entity_id=trust.id,
            details="Initialized Seva Charitable & Educational Trust (SEVA-001) with default Trust Admin",
        )
        await db.commit()

