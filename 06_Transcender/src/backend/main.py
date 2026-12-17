"""FastAPI application entry point and resource lifecycle management."""

import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from fastapi.openapi.docs import get_redoc_html
from starlette.middleware.sessions import SessionMiddleware

from threading import Event, Thread
from sqlmodel import select

from services.core.config import settings, prepare_storage_directories
from services.core.routes import healthy_router, auth_router, users_router, documents_router, chat_router, invoices_router, notes_router, backups_router, settings_router
from services.core.openapi import build_openapi_schema

from services.users.bootstrap_admin import BootstrapAdmin
from services.auth.public_api import public_api_dependencies
from services.documents.managment import DocumentDeleteService

from repository.database import init_db, close_db, create_session
from repository.db_models import DocumentDeletionModel

from infra.security.vault import vault
from infra.security.encryption import encryption_service
from infra.auth.oauth import google_oauth_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

logger = logging.getLogger(__name__)


def _initialize_application() -> None:
    """Load secrets and initialize the application dependencies."""

    # 1. Load mandatory secrets before initializing dependent resources.
    logger.info("Loading secrets from Vault...")
    if not vault.load_secrets():
        raise RuntimeError("The application cannot be started: not all mandatory secrets from Vault could be loaded.")
    
    settings.validate_after_vault()
    encryption_service.validate_key()

    # 2. Configure Google OAuth while keeping it optional.
    logger.info("Configuring Google OAuth...")
    google_oauth_service.configure()

    # 3. Prepare the configured storage directories.
    prepare_storage_directories()

    # 4. Initialize the database engine and check the connection.
    logger.info("Initializing PostgreSQL engine with Vault credentials and checking connection...")
    init_db()

    # 5. Check or create the initial administrator.
    logger.info("Checking initial administrator...")
    with create_session() as session:
        BootstrapAdmin.execute(session)

    logger.info("Mandatory services initialized successfully.")

def retry_document_deletions(stop: Event) -> None:
    """Retry pending cleanup immediately and every 60 seconds."""

    while not stop.is_set():
        try:
            # Close the listing session before processing individual files.
            with create_session() as session:
                statement = (select(DocumentDeletionModel.document_id)
                    .where(DocumentDeletionModel.attempts < DocumentDeleteService.MAX_CLEANUP_ATTEMPTS)
                    .order_by(DocumentDeletionModel.created_at))
                
                pending_ids = list(session.exec(statement).all())

            for file_id in pending_ids:
                if stop.is_set():
                    break

                # Each cleanup attempt has its own transaction.
                with create_session() as session:
                    completed = DocumentDeleteService.cleanup_file(session, file_id)

                if completed:
                    logger.info(f"Document cleanup completed. file_id={file_id}")

        except Exception:
            logger.exception("Could not process pending document deletions.")

        # Unlike sleep(), this wait ends immediately when shutdown is requested.
        stop.wait(60)

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Initialize resources and stop cleanup before closing the database."""

    logger.info(f"Starting {settings.APP_NAME}...")

    stop = Event()
    cleanup_thread = None

    try:
        _initialize_application()
        cleanup_thread = Thread(target=retry_document_deletions, args=(stop,), name="document-deletion-cleanup", daemon=True)
        cleanup_thread.start()
        yield

    finally:
        # Stop new attempts and wait for any active cleanup to finish.
        stop.set()
        
        if cleanup_thread is not None:
            cleanup_thread.join()

        # Close database resources only after the cleanup thread stops.
        close_db()
        vault.secrets.clear()
        logger.info("Application shutdown completed. Volatile secrets cleared.")


# APPLICATION CONFIGURATION
app = FastAPI(
    title=settings.APP_NAME,
    description=settings.DESCRIPTION,
    version=settings.VERSION,
    debug=settings.DEBUG,
    docs_url="/api/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
    redoc_url=None,
)

# SESSION MIDDLEWARE
app.add_middleware(SessionMiddleware,
    secret_key		= settings.OAUTH_SESSION_SECRET,
    session_cookie	= "io_moon_session",
    max_age			= 3600,	# Session duration: one hour.
    same_site		= "lax",
    https_only		= True
)

# ROUTER REGISTRATION
app.include_router(healthy_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(users_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(documents_router, prefix="/api")

app.include_router(invoices_router, prefix="/api")
app.include_router(notes_router, prefix="/api")
app.include_router(backups_router, prefix="/api")
app.include_router(settings_router, prefix="/api")

## PUBLIC API
app.include_router(invoices_router, prefix="/api/public", dependencies=public_api_dependencies)
app.include_router(notes_router, prefix="/api/public", dependencies=public_api_dependencies)

# OPENAPI DOCUMENTATION ->  Use the centralized OpenAPI schema builder.
app.openapi = partial(build_openapi_schema, app)

# Serve ReDoc only in debug mode (disabled in production)
if settings.DEBUG:
    @app.get("/redoc", include_in_schema=False)
    async def redoc_docs():
        return get_redoc_html(
            openapi_url=app.openapi_url,
            title=f"{app.title} - ReDoc",
            redoc_js_url="https://cdn.jsdelivr.net/npm/redoc@2.5.1/bundles/redoc.standalone.js",
        )
