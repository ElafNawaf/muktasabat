import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select, update

from api.config import get_settings
from api.database import (
    Base,
    SessionLocal,
    engine,
    ensure_building_assignee_column,
    ensure_building_extended_columns,
    ensure_building_location_columns,
    ensure_contract_ejar_columns,
    ensure_contract_extended_columns,
    ensure_contract_tenant_nullable,
    ensure_ejar_party_columns,
    ensure_ejar_property_columns,
    ensure_owner_agent_id_column,
    ensure_payment_owner_transfer_columns,
    ensure_payment_report_receipt_columns,
    ensure_tenant_extended_columns,
    migrate_tenant_escorts_to_companions,
    ensure_user_email_verification_columns,
    ensure_user_password_reset_columns,
    ensure_support_ticket_columns,
    ensure_user_profile_columns,
)
from api.logging_config import setup_logging
from api.request_logging import RequestLoggingMiddleware
from api.storage import local_upload_root, uses_local_storage
from api.routers import (
    account,
    agents,
    analytics,
    dashboards,
    auth,
    buildings,
    contracts,
    data_io,
    email_logs,
    employees,
    expenses,
    maintenance,
    renewals,
    approvals,
    collections,
    hr,
    hr_people,
    hr_contracts,
    hr_sites,
    payroll,
    tenant_portal,
    entity_overview,
    people_overview,
    previews,
    forms,
    notifications,
    owner_portal_detail,
    management,
    owners,
    payments,
    roles,
    support,
    tenants,
    translate,
    units,
    workflows,
)
from api.bootstrap_roles import seed_default_roles
from api.cms_seed import migrate_cms, migrate_cms_v2, migrate_cms_v3, migrate_cms_v4, migrate_cms_v5, migrate_cms_v6, seed_cms
from api.routers import cms, exports, files, owner_portal


# Configure JSON logging before anything else grabs a handler.
setup_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create database tables on startup (same schema as api.models). For production, use managed migrations."""
    # Fewer request workers (default 40) than database connections (30), so a request
    # never waits on a connection that only another waiting worker could release.
    import anyio.to_thread

    anyio.to_thread.current_default_thread_limiter().total_tokens = 20
    import api.models  # noqa: F401 — register ORM mappers with Base.metadata
    import api.cms_models  # noqa: F401 — public-website CMS tables
    import api.workflow_models  # noqa: F401 — approval workflow policies & steps
    from api.models import User

    Base.metadata.create_all(bind=engine)
    _s = get_settings()
    if not _s.database_url.startswith("sqlite") and (_s.secret_key == "dev-secret-change-me" or len(_s.secret_key) < 32):
        logger.critical("SECRET_KEY is the development default or shorter than 32 characters — set a long random SECRET_KEY")
    ensure_user_password_reset_columns(engine)
    ensure_user_email_verification_columns(engine)
    ensure_user_profile_columns(engine)
    ensure_support_ticket_columns(engine)
    ensure_building_assignee_column(engine)
    from api.database import ensure_role_data_scope_column

    ensure_role_data_scope_column(engine)
    ensure_building_location_columns(engine)
    ensure_building_extended_columns(engine)
    ensure_contract_extended_columns(engine)
    ensure_contract_tenant_nullable(engine)
    ensure_tenant_extended_columns(engine)
    migrate_tenant_escorts_to_companions(engine)
    ensure_owner_agent_id_column(engine)
    # Ejar (منصة إيجار) — party identity, property identifiers and the
    # management-contract link the platform requires on every submission.
    ensure_ejar_party_columns(engine)
    ensure_ejar_property_columns(engine)
    ensure_contract_ejar_columns(engine)
    ensure_payment_owner_transfer_columns(engine)
    ensure_payment_report_receipt_columns(engine)
    from api.database import ensure_expense_approval_columns

    ensure_expense_approval_columns(engine)
    from api.database import ensure_hr_location_columns

    ensure_hr_location_columns(engine)
    from api.bank_accounts import backfill as backfill_bank_accounts

    backfill_bank_accounts(engine)
    from api.routers.hr_people import seed_companies

    from api.services.hr_contract_docs import seed_templates

    with SessionLocal() as db:
        seed_companies(db)
        seed_templates(db)
        from api.routers.hr import seed_sites

        seed_sites(db)

    with SessionLocal() as db:
        seed_default_roles(db)

    # Public website: fill an empty CMS with starter content (no-op afterwards).
    with SessionLocal() as db:
        seed_cms(db)
        migrate_cms(db)
        migrate_cms_v2(db)
        migrate_cms_v3(db)
        migrate_cms_v4(db)
        from api.bootstrap_roles import fix_rbac_defaults_v1

        fix_rbac_defaults_v1(db)
        migrate_cms_v5(db)
        migrate_cms_v6(db)

    # Pydantic EmailStr rejects .local; fix legacy bootstrap row so /auth/login can return UserRead.
    with SessionLocal() as db:
        db.execute(
            update(User)
            .where(User.email == "admin@muktasbat.local")
            .values(email="admin@muktasbat.app")
        )
        db.commit()

    # Ensure at least one administrator (role=admin) for local/dev when bootstrap is enabled.
    if os.environ.get("DISABLE_BOOTSTRAP_ADMIN", "").lower() not in ("1", "true", "yes"):
        with SessionLocal() as db:
            n = db.scalar(select(func.count()).select_from(User))
            admin_count = db.scalar(
                select(func.count()).select_from(User).where(User.role == "admin")
            )
            if n == 0:
                admin = User(
                    username="admin",
                    email="admin@muktasbat.app",
                    role="admin",
                )
                admin.set_password("admin123")
                db.add(admin)
                db.commit()
                logger.warning(
                    "Created default admin user (username=admin). "
                    "Set DISABLE_BOOTSTRAP_ADMIN=1 after creating real users, "
                    "and change this password in production."
                )
            elif admin_count == 0:
                by_name = db.scalar(select(User).where(User.username == "admin"))
                if by_name is not None:
                    by_name.role = "admin"
                    db.commit()
                    logger.warning(
                        "Promoted user 'admin' to administrator role (no admin existed). "
                        "Change password if this account was not meant to be privileged."
                    )
                else:
                    email = "admin@muktasbat.app"
                    if db.scalar(select(User).where(User.email == email)):
                        email = "bootstrap-admin@muktasbat.app"
                    admin = User(username="admin", email=email, role="admin")
                    admin.set_password("admin123")
                    db.add(admin)
                    db.commit()
                    logger.warning(
                        "Created default admin user (username=admin) because no administrator "
                        "was present. Set DISABLE_BOOTSTRAP_ADMIN=1 in production when appropriate."
                    )

    # Background jobs — payment-timeline alerts (hourly), HR attendance monitor
    # (5 min), approval escalations (15 min). With several API containers only
    # the advisory-lock leader runs them; see api/leader.py.
    from api.leader import run_as_leader
    from api.services.hr_monitor import monitor_loop
    from api.services.payment_alerts import alert_loop
    from api.services.workflows import escalation_loop

    jobs_task = asyncio.create_task(run_as_leader([alert_loop, monitor_loop, escalation_loop]))
    try:
        yield
    finally:
        jobs_task.cancel()


from api.services import expense_scope

expense_scope.install()

settings = get_settings()

app = FastAPI(
    title="Muktasabat API",
    description="Real estate property management API for Saudi market",
    version="0.1.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
# Outermost middleware runs last on the way in, first on the way out — wrap with
# request logging AFTER CORS so the JSON log line includes the final status code.
app.add_middleware(RequestLoggingMiddleware)


@app.get("/api/health", tags=["meta"])
def health():
    return {"status": "ok"}


API_V1 = "/api/v1"
# Before buildings/tenants: /buildings/summary must not match /buildings/{id}.
app.include_router(entity_overview.router, prefix=API_V1)
app.include_router(people_overview.router, prefix=API_V1)
app.include_router(previews.router, prefix=API_V1)
app.include_router(forms.router, prefix=API_V1)
app.include_router(notifications.router, prefix=API_V1)
app.include_router(exports.router, prefix=API_V1)
app.include_router(auth.router, prefix=API_V1)
# Self-service profile / credentials / sessions + support tickets
app.include_router(account.router, prefix=API_V1)
app.include_router(support.router, prefix=API_V1)
# Super-admin e-mail log
app.include_router(email_logs.router, prefix=API_V1)
app.include_router(owners.router, prefix=API_V1)
app.include_router(agents.router, prefix=API_V1)
app.include_router(buildings.router, prefix=API_V1)
app.include_router(units.router, prefix=API_V1)
app.include_router(tenants.router, prefix=API_V1)
app.include_router(contracts.router, prefix=API_V1)
app.include_router(management.router, prefix=API_V1)
app.include_router(payments.router, prefix=API_V1)
app.include_router(employees.router, prefix=API_V1)
app.include_router(expenses.router, prefix=API_V1)
app.include_router(maintenance.router, prefix=API_V1)
app.include_router(maintenance.owner_router, prefix=API_V1)
app.include_router(maintenance.tenant_router, prefix=API_V1)
app.include_router(renewals.router, prefix=API_V1)
app.include_router(renewals.owner_router, prefix=API_V1)
app.include_router(approvals.router, prefix=API_V1)
app.include_router(collections.router, prefix=API_V1)
app.include_router(hr.router, prefix=API_V1)
app.include_router(hr_people.router, prefix=API_V1)
app.include_router(hr_contracts.router, prefix=API_V1)
app.include_router(hr_sites.router, prefix=API_V1)
app.include_router(payroll.router, prefix=API_V1)
app.include_router(payroll.me_router, prefix=API_V1)
app.include_router(tenant_portal.router, prefix=API_V1)
app.include_router(owner_portal_detail.router, prefix=API_V1)
app.include_router(analytics.router, prefix=API_V1)
app.include_router(dashboards.router, prefix=API_V1)
app.include_router(roles.router, prefix=API_V1)
app.include_router(workflows.router, prefix=API_V1)
app.include_router(translate.router, prefix=API_V1)
# Admin bulk data management — Excel export / validate / import
app.include_router(data_io.router, prefix=API_V1)
# Public website CMS — /api/v1/cms/public/* (anonymous) and /api/v1/cms/admin/*
app.include_router(cms.public, prefix=API_V1)
app.include_router(cms.admin, prefix=API_V1)
# Owner portal — owner-scoped reporting + staff invite management
app.include_router(owner_portal.router, prefix=API_V1)
from api.routers import bulk as _bulk  # noqa: E402

app.include_router(_bulk.router, prefix=API_V1)

# Uploaded files: local volume first, then the private S3 bucket (api/routers/files.py).
app.include_router(files.router)
