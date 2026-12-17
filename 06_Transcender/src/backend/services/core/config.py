"""Define explicit environment settings and deferred Vault-backed configuration."""

import os

from pydantic import BaseModel, ConfigDict, Field

from infra.security.vault import vault


class Settings(BaseModel):
    """Validate environment settings and read service credentials from Vault."""

    model_config = ConfigDict(validate_default=True)

    # GENERAL AND ENVIRONMENT

    APP_NAME:		str = os.getenv("APP_NAME", "IO moon")
    DESCRIPTION:	str = "Sistema modular match Albaranes y Facturas"
    VERSION:		str = "1.0.0"

    DEBUG:			bool = Field(default=os.getenv("DEBUG", "false"))
    DATABASE_ECHO:	bool = Field(default=os.getenv("DATABASE_ECHO", "false"))

    # APPLICATION ENCRYPTION
    @property
    def APP_ENCRYPTION_KEY(self) -> str:
        """Read the required application encryption key from Vault."""
        encryption_key = vault.secrets["encryption"]["APP_ENCRYPTION_KEY"]
        if not isinstance(encryption_key, str) or not encryption_key.strip():
            raise RuntimeError("APP_ENCRYPTION_KEY must be a nonempty string.")
        return encryption_key

    # STORAGE DIRECTORIES
    TEMP_DIR:		str = Field(default=os.environ["TEMP_DIR"].strip(), min_length=1)
    SECURE_DIR:		str = Field(default=os.environ["SECURE_DIR"].strip(), min_length=1)
    QUARANTINE_DIR:	str = Field(default=os.environ["QUARANTINE_DIR"].strip(), min_length=1)

    # BACKUPS
    BACKUP_DIR:			str = Field(default=os.getenv("BACKUP_DIR", "/backups").strip(), min_length=1)
    BACKUP_STORAGE_DIR:	str = Field(default=os.getenv("BACKUP_STORAGE_DIR", "/storage").strip(), min_length=1)
    DEFAULT_MAX_BACKUPS:	int = Field(default=int(os.getenv("BACKUPS_NBR", "3")), ge=1, le=100)

    # FILE FORMATS AND LIMITS
    ALLOWED_MIMES:	list[str] = ["application/pdf",
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/tiff",
        "text/csv",
        "text/plain",
        "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.oasis.opendocument.spreadsheet",
        "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/vnd.oasis.opendocument.text",
        "application/rtf",
        "text/rtf",
        "application/xml",
        "text/xml",
        "application/json"]

    MIMES_BY_EXTENSION: dict[str, set[str]] = {
        ".pdf": {"application/pdf"},
        ".jpg": {"image/jpeg"},
        ".jpeg": {"image/jpeg"},
        ".png": {"image/png"},
        ".webp": {"image/webp"},
        ".tif": {"image/tiff"},
        ".tiff": {"image/tiff"},
        ".txt": {"text/plain"},
        ".csv": {"text/csv", "text/plain"},
        ".json": {"application/json", "text/plain"},
        ".xml": {"application/xml", "text/xml", "text/plain"},
        ".rtf": {"application/rtf", "text/rtf"},
        ".xls": {"application/vnd.ms-excel"},
        ".xlsx": {
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        },
        ".ods": {"application/vnd.oasis.opendocument.spreadsheet"},
        ".doc": {"application/msword"},
        ".docx": {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        },
        ".odt": {"application/vnd.oasis.opendocument.text"},
    }

    MAX_FILE_SIZE:	int = Field(default=int(os.environ["MAX_FILE_SIZE"]), ge=1)

    # CLEANUP POLICY
    MAX_CLEANUP_ATTEMPTS: int = 5

    # ANTIVIRUS
    CLAMAV_HOST:	str = Field(default=os.environ["CLAMAV_HOST"].strip(), min_length=1)
    CLAMAV_PORT:	int = Field(default=int(os.environ["CLAMAV_PORT"]), ge=1, le=65535)

    # STRUCTURED IMPORTS
    MAX_IMPORT_RECORDS:	int = Field(default=int(os.environ["MAX_IMPORT_RECORDS"]), ge=1)
    MAX_IMPORT_SIZE:	int = Field(default=int(os.environ["MAX_IMPORT_SIZE"]), ge=1)

    SUPPORTED_FORMATS:	list[str] = ["csv", "json", "xml"]
    SUPPORTED_ENTITIES:	list[str] = ["invoices", "delivery_notes"]
    PARSE_ERROR_KEY:	str = "__parse_error__"

    # EXPORT FILE NAMES
    EXPORT_EXCEL_FILENAME: 	str = "export_file.xlsx"
    EXPORT_ZIP_FILENAME: 	str = "export_package.zip"
    EXPORT_INDEX_FILENAME: 	str = "export_index.csv"

    # DATABASE TABLE NAMES
    users_tablename:			str = "users"
    aut_challenges_tablename:	str = "authentication_challenges"
    reg_invitations_tablename:	str = "registration_invitations"
    documents_tablename:		str = "documents"
    companies_tablename:		str = "companies"
    invoices_tablename:		str = "invoices"
    invoice_lines_tablename:	str = "invoice_lines"
    delivery_notes_tablename:	str = "delivery_notes"

    # AUTHENTICATION
    JWT_ALGORITHM:					str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES:	int = Field(default=int(os.environ["ACCESS_TOKEN_EXPIRE_MINUTES"]), ge=1)

    # TWO-FACTOR AUTHENTICATION
    OTP_LENGTH:				int = Field(default=int(os.environ["OTP_LENGTH"]), ge=6, le=10)
    OTP_EXPIRATION_MINUTES:	int = Field(default=int(os.environ["OTP_EXPIRATION_MINUTES"]), ge=1)
    OTP_MAX_ATTEMPTS:		int = Field(default=int(os.environ["OTP_MAX_ATTEMPTS"]), ge=1)
    OTP_RESEND_SECONDS:		int = Field(default=int(os.environ["OTP_RESEND_SECONDS"]), ge=1)

    # INVITATION REGISTRATION
    INVITATION_EXPIRATION_MINUTES:	int = Field(default=int(os.environ["INVITATION_EXPIRATION_MINUTES"]), ge=1)
    INVITATION_MAX_ATTEMPTS:			int = Field(default=int(os.environ["INVITATION_MAX_ATTEMPTS"]), ge=1)
    INVITATION_RESEND_SECONDS:		int = Field(default=int(os.environ["INVITATION_RESEND_SECONDS"]), ge=1)

    # PUBLIC API
    PUBLIC_API_RATE_LIMIT_REQUESTS:	int = Field(default=int(os.environ["PUBLIC_API_RATE_LIMIT_REQUESTS"]), ge=1)
    PUBLIC_API_RATE_LIMIT_SECONDS:	int = Field(default=int(os.environ["PUBLIC_API_RATE_LIMIT_SECONDS"]), ge=1)

    # EMAIL
    # The sender is required; the default recipient remains optional.
    FROM_EMAIL:	str = Field(default=os.environ["FROM_EMAIL"].strip(), min_length=1)
    TO_EMAIL:	str = os.getenv("TO_EMAIL", "admin@ft_transcendence.local")

    # GOOGLE AUTHENTICATION
    # Public configuration may be read before Vault is initialized.
    GOOGLE_DISCOVERY_URL:	str = "https://accounts.google.com/.well-known/openid-configuration"
    FRONTEND_ORIGIN:		str = Field(default=os.environ["FRONTEND_ORIGIN"].strip(), min_length=1)

    @property
    def OAUTH_SESSION_SECRET(self) -> str:
        """Read the required environment secret used to sign temporary sessions."""
        oauth_secret = os.environ["OAUTH_SESSION_SECRET"]
        if not oauth_secret.strip() or len(oauth_secret.encode("utf-8")) < 32:
            raise RuntimeError("OAUTH_SESSION_SECRET must contain at least 32 bytes.")
        return oauth_secret

    # DATABASE SECRETS

    @property
    def DB_NAME(self) -> str:
        """Read the required database name from Vault."""
        db_name = vault.secrets["database"]["POSTGRES_DB"]
        if not isinstance(db_name, str) or not db_name.strip():
            raise RuntimeError("POSTGRES_DB must be a nonempty string.")
        return db_name

    @property
    def DB_HOST(self) -> str:
        """Read the required database host from Vault."""
        db_host = vault.secrets["database"]["POSTGRES_HOST"]
        if not isinstance(db_host, str) or not db_host.strip():
            raise RuntimeError("POSTGRES_HOST must be a nonempty string.")
        return db_host

    @property
    def DB_PORT(self) -> int:
        """Read and validate the database port from Vault."""
        db_port = int(vault.secrets["database"]["POSTGRES_PORT"])
        if not 1 <= db_port <= 65535:
            raise RuntimeError("POSTGRES_PORT must be between 1 and 65535.")
        return db_port

    @property
    def DB_USER(self) -> str:
        """Read the required database user from Vault."""      
        db_user = vault.secrets["database"]["POSTGRES_USER"]
        if not isinstance(db_user, str) or not db_user.strip():
            raise RuntimeError("POSTGRES_USER must be a nonempty string.")
        return db_user

    @property
    def DB_PASSWORD(self) -> str:
        """Read the required database password from Vault."""
        db_password = vault.secrets["database"]["POSTGRES_PASSWORD"]
        if not isinstance(db_password, str) or not db_password.strip():
            raise RuntimeError("POSTGRES_PASSWORD must be a nonempty string.")
        return db_password

    # AUTHENTICATION SECRETS

    @property
    def JWT_SECRET_KEY(self) -> str:
        """Read and validate the required JWT signing secret from Vault."""
        jwt_jey = vault.secrets["auth"]["JWT_SECRET_KEY"]
        if not isinstance(jwt_jey, str) or not jwt_jey.strip() or len(jwt_jey.encode("utf-8")) < 32:
            raise RuntimeError("JWT_SECRET_KEY must contain at least 32 bytes.")
        return jwt_jey

    @property
    def TWO_FACTOR_SECRET_KEY(self) -> str:
        """Read and validate the required OTP hashing secret from Vault."""
        two_factor_key = vault.secrets["auth"]["TWO_FACTOR_SECRET_KEY"]
        if not isinstance(two_factor_key, str) or not two_factor_key.strip() or len(two_factor_key.encode("utf-8")) < 32:
            raise RuntimeError("TWO_FACTOR_SECRET_KEY must contain at least 32 bytes.")
        return two_factor_key

    @property
    def PUBLIC_API_KEY(self) -> str:
        """Read and validate the required public API key from Vault."""
        public_api_key = vault.secrets["api_keys"]["PUBLIC_API_KEY"]
        if not isinstance(public_api_key, str) or not public_api_key.strip() or len(public_api_key.encode("utf-8")) < 32:
            raise RuntimeError("PUBLIC_API_KEY must contain at least 32 bytes.")
        return public_api_key

    # INITIAL ADMINISTRATOR
    # BootstrapAdmin applies email, password, and full-name business validation.

    @property
    def BOOTSTRAP_ADMIN_EMAIL(self) -> str:
        """Read the initial administrator email from Vault."""
        admin_email = vault.secrets["auth"]["BOOTSTRAP_ADMIN_EMAIL"]
        if not isinstance(admin_email, str) or not admin_email.strip():
            raise RuntimeError("BOOTSTRAP_ADMIN_EMAIL must be a nonempty string.")
        return admin_email

    @property
    def BOOTSTRAP_ADMIN_PASSWORD(self) -> str:
        """Read the initial administrator password from Vault."""
        admin_password = vault.secrets["auth"]["BOOTSTRAP_ADMIN_PASSWORD"]
        if not isinstance(admin_password, str) or not admin_password.strip():
            raise RuntimeError("BOOTSTRAP_ADMIN_PASSWORD must be a nonempty string.")
        return admin_password

    @property
    def BOOTSTRAP_ADMIN_FULL_NAME(self) -> str:
        """Read the initial administrator name from Vault."""
        admin_fullname = vault.secrets["auth"]["BOOTSTRAP_ADMIN_FULL_NAME"]
        if not isinstance(admin_fullname, str) or not admin_fullname.strip():
            raise RuntimeError("BOOTSTRAP_ADMIN_FULL_NAME must be a nonempty string.")
        return admin_fullname

    # OPTIONAL GOOGLE OAUTH CREDENTIALS
    # Missing credentials keep Google authentication disabled.
    # TODO CAMBIAR A OBLIGATORIAS CUANDO LAS TENGAMOS
    @property
    def GOOGLE_CLIENT_ID(self) -> str:
        """Read the optional Google client identifier from Vault."""
        return vault.secrets.get("oauth", {}).get("GOOGLE_CLIENT_ID", "")

    @property
    def GOOGLE_CLIENT_SECRET(self) -> str:
        """Read the optional Google client secret from Vault."""
        return vault.secrets.get("oauth", {}).get("GOOGLE_CLIENT_SECRET", "")

    @property
    def GOOGLE_REDIRECT_URI(self) -> str:
        """Read the optional Google login callback URL from Vault."""
        return vault.secrets.get("oauth", {}).get("GOOGLE_REDIRECT_URI", "")

    @property
    def GOOGLE_LINK_REDIRECT_URI(self) -> str:
        """Read the optional Google linking callback URL from Vault."""
        return vault.secrets.get("oauth", {}).get("GOOGLE_LINK_REDIRECT_URI", "")

    # AI PROVIDER

    @property
    def AI_PROVIDER(self) -> str:
        """Require LiteLLM as the active AI provider for this release."""
        ai_provider = vault.secrets["ai"]["ACTIVE_PROVIDER"]
        if not isinstance(ai_provider, str) or not ai_provider.strip():
            raise RuntimeError("ACTIVE_PROVIDER must be a nonempty string.")

        if ai_provider != "litellm":
            raise RuntimeError("ACTIVE_PROVIDER must be litellm in this release.")
        return ai_provider

    # LITELLM PROXY

    @property
    def LITELLM_BASE_URL(self) -> str:
        """Read the required base URL when using LiteLLM."""
        litellm_url = vault.secrets["ai"]["LITELLM_BASE_URL"]
        if not isinstance(litellm_url, str) or not litellm_url.strip():
            raise RuntimeError("LITELLM_BASE_URL must be a nonempty string.")
        return litellm_url

    @property
    def LITELLM_API_KEY(self) -> str:
        """Read the required API key for the authenticated LiteLLM proxy."""
        litellm_api_key = vault.secrets["ai"]["LITELLM_API_KEY"]
        if not isinstance(litellm_api_key, str) or not litellm_api_key.strip():
            raise RuntimeError("LITELLM_API_KEY must be a nonempty string.")
        return litellm_api_key

    @property
    def LITELLM_MODEL(self) -> str:
        """Read the required model name when using LiteLLM."""
        litellm_model = vault.secrets["ai"]["LITELLM_MODEL"]
        if not isinstance(litellm_model, str) or not litellm_model.strip():
            raise RuntimeError("LITELLM_MODEL must be a nonempty string.")
        return litellm_model

    # OPTIONAL TELEGRAM NOTIFICATIONS

    @property
    def TELEGRAM_BOT_TOKEN(self) -> str:
        """Read the optional Telegram bot token from Vault."""
        return vault.secrets.get("notifications", {}).get("TELEGRAM_BOT_TOKEN", "")

    @property
    def TELEGRAM_CHAT_ID(self) -> str:
        """Read the optional Telegram destination from Vault."""
        return vault.secrets.get("notifications", {}).get("TELEGRAM_CHAT_ID", "")

    # EMAIL SERVER

    @property
    def SMTP_SERVER(self) -> str:
        """Read the required SMTP host from Vault."""
        smtp_server = vault.secrets["notifications"]["SMTP_SERVER"]
        if not isinstance(smtp_server, str) or not smtp_server.strip():
            raise RuntimeError("SMTP_SERVER must be a nonempty string.")
        return smtp_server

    @property
    def SMTP_PORT(self) -> int:
        """Read and validate the SMTP port from Vault."""
        smtp_port = int(vault.secrets["notifications"]["SMTP_PORT"])
        if not 1 <= smtp_port <= 65535:
            raise RuntimeError("SMTP_PORT must be between 1 and 65535.")
        return smtp_port

    # POST-VAULT VALIDATION
    def validate_after_vault(self) -> None:
        """Validate mandatory service configuration after loading Vault secrets."""

        for name in (
            "DB_NAME",
            "DB_HOST",
            "DB_PORT",
            "DB_USER",
            "DB_PASSWORD",
            "APP_ENCRYPTION_KEY",
            "JWT_SECRET_KEY",
            "TWO_FACTOR_SECRET_KEY",
            "PUBLIC_API_KEY",
            "SMTP_SERVER",
            "SMTP_PORT",
            "AI_PROVIDER",
            "LITELLM_BASE_URL",
            "LITELLM_API_KEY",
            "LITELLM_MODEL",
        ):
            getattr(self, name)

        # Credentials may be absent, keeping Google OAuth disabled.
        if self.GOOGLE_CLIENT_ID or self.GOOGLE_CLIENT_SECRET:
            if not all((
                self.GOOGLE_CLIENT_ID,
                self.GOOGLE_CLIENT_SECRET,
                self.GOOGLE_REDIRECT_URI,
                self.GOOGLE_LINK_REDIRECT_URI,
            )):
                raise RuntimeError("Google OAuth configuration is incomplete.")


# Shared configuration instance.
settings = Settings()


# Storage directories are created explicitly by the application lifespan.
def prepare_storage_directories() -> None:
    """Create the configured storage directories during application startup."""
    for directory in (
        settings.TEMP_DIR,
        settings.SECURE_DIR,
        settings.QUARANTINE_DIR,
        settings.BACKUP_DIR,
    ):
        os.makedirs(directory, exist_ok=True)