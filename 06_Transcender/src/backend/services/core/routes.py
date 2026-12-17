"""HTTP endpoints that enforce access dependencies and delegate to application services."""

from datetime import date
from typing import Annotated, Any, Literal
from uuid import UUID

from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, UploadFile, status, File, Depends, Query, Request, HTTPException, Body
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, StreamingResponse, Response
from fastapi.security import OAuth2PasswordRequestForm

from domain.enums import DocumentType, ProcessStatus
from domain.user import ChallengePurpose, UserRole

from services.healthy_system.contracts import EmailTestRequest, TelegramTestRequest
from services.healthy_system.healthy_system import HealthySystem

from services.users.contracts import UserResponse, UserListResponse, CreateUserRequest, UpdateUserRequest, UpdateUserEmailRequest, UpdateUserRoleRequest, UpdateUserStatusRequest, ChangeUserPasswordRequest, ResetUserPasswordRequest, UserSortField, InviteUserRequest, RegisterUserRequest, UserDataExportResponse, ConfirmAccountDeletionRequest
from services.users.admin_management import AdminUserManagement
from services.users.user_account import UserAccount
from services.users.user_privacy import UserPrivacy

from services.auth.contracts import VerifyTwoFactorCodeRequest, LoginResponse
from services.auth.authorization import CurrentUser, AdminUser, CanManageDocuments, CanUploadDocuments, CanImportDocuments, CanExportDocuments, CanReadAllDocuments, CanReadInvoices, CanManageInvoices, CanReadDeliveryNotes, CanManageDeliveryNotes
from services.auth.authenticate_local import AuthenticateUser
from services.auth.authenticate_oauth import AuthenticateGoogle
from services.auth.two_factor_auth import TwoFactorAuth
from services.auth.verify_login_otp import VerifyLoginOTP
from services.auth.invitation_registration import InvitationRegistration

# Document application services.
from services.documents.contracts import DocumentListResponse, DocumentSortField, InvoiceSavePayload , DeliveryNoteSavePayload
from services.documents.document_search.search import DocumentSearchService
from services.documents.upload.upload import DocumentUploadService
from services.documents.extract.extract import DocumentExtractService
from services.documents.save.save import DocumentSaveService
from services.documents.export.export import DocumentExportService
from services.documents.import_data.import_data import ImportService
from services.documents.view.view import DocumentViewService
from services.documents.managment import DocumentDeleteService

from services.chat.chat import ChatService

from services.invoices.contracts import CreateInvoiceRequest, ReplaceInvoiceRequest, InvoiceResponse, InvoiceListResponse, InvoiceSortField
from services.invoices.management import InvoiceManagement

from services.delivery_notes.contracts import CreateDeliveryNoteRequest, ReplaceDeliveryNoteRequest, DeliveryNoteResponse, DeliveryNoteListResponse, DeliveryNoteSortField
from services.delivery_notes.management import DeliveryNoteManagement

from services.backups.contracts import BackupListResponse, BackupCreateResponse, UpdateBackupConfigRequest, BackupConfigResponse
from services.backups.management import BackupManagement
from services.settings.management import SettingsAIManagement
from services.settings.contracts import AISettingsResponse, UpdateAISettingsRequest, TestAISettingsRequest

from repository.database import DatabaseSession
from infra.auth.oauth_popup import google_oauth_popup_service

# ENDPOINT GROUPS

healthy_router		= APIRouter(prefix="/healthy_system", tags=["healthy_system"])
auth_router			= APIRouter(prefix="/auth", tags=["authentication"])
users_router		= APIRouter(prefix="/users", tags=["users"])
documents_router	= APIRouter(prefix="/documents", tags=["documents"])
chat_router 		= APIRouter(prefix="/chat", tags=["chatbot"])
invoices_router 	= APIRouter(prefix="/invoices", tags=["invoices"])
notes_router 		= APIRouter(prefix="/notes", tags=["delivery_notes"])
backups_router 		= APIRouter(prefix="/backups", tags=["backups"])


# SYSTEM HEALTH AND NOTIFICATION CHECKS

# Unauthenticated liveness endpoint for the Docker healthcheck.
@healthy_router.get("/live", include_in_schema=False)
async def container_liveness() -> dict[str, str]:
    return {"status": "alive"}

@healthy_router.get("/admin_live", response_model=None)
async def check_liveness(actor: AdminUser) -> dict[str, str]:
    """Return the application liveness status for an administrator."""
    return await HealthySystem.check_liveness_status()

@healthy_router.get("/ready", response_model=None)
async def check_readiness(actor: AdminUser) -> dict[str, Any]:
    """Check application dependencies and return readiness for an administrator."""
    return await HealthySystem.check_readiness_status()

@healthy_router.post("/test_telegram", response_model=None)
async def check_telegram(request: TelegramTestRequest, actor: AdminUser) -> dict[str, str]:
    """Send a Telegram test notification requested by an administrator."""
    return await HealthySystem.send_telegram_test(message=request.message)

@healthy_router.post("/test_email", response_model=None)
async def check_email(request: EmailTestRequest, actor: AdminUser) -> dict[str, str]:
    """Send an email test notification requested by an administrator."""
    return await HealthySystem.send_email_test(email=request.email)



# INVITATION REGISTRATION

# Issue or renew a registration invitation.
@auth_router.post("/invite", response_model=dict[str, str], status_code=status.HTTP_202_ACCEPTED)
def invite_user_endpoint(session: DatabaseSession, actor: AdminUser, data: InviteUserRequest) -> dict[str, str]:
    """Issue or renew a registration invitation as an active administrator."""
    InvitationRegistration.invite(session, actor, data)
    return {"message": "Invitation email accepted by the email server."}


@auth_router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register_user_endpoint(session: DatabaseSession, data: RegisterUserRequest) -> UserResponse:
    """Register a user through a valid invitation code."""
    return InvitationRegistration.register(session, data)


# LOCAL AUTHENTICATION

@auth_router.post("/login", response_model=LoginResponse, status_code=status.HTTP_200_OK)
def login_endpoint(session: DatabaseSession, form_data: Annotated[OAuth2PasswordRequestForm, Depends()]) -> LoginResponse:
    """Authenticate local credentials and return a challenge or an access token."""
    response = AuthenticateUser.execute(session, form_data.username, form_data.password)
    return response


@auth_router.post("/logout", response_model=None)
def logout_endpoint() -> dict[str, str]:
    """Confirm logout; the browser ends the session by removing its access token."""
    return {"message": "Session closed successfully."}


# GOOGLE AUTHENTICATION

@auth_router.get("/google/login", response_model=None)
async def google_login_endpoint(request: Request) -> RedirectResponse:
    """Start Google authentication and redirect to the provider."""
    redirect_response = await AuthenticateGoogle.start_login(request)
    return redirect_response


@auth_router.get("/google/callback", response_model=None)
async def google_callback_endpoint(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Complete Google authentication and communicate the result to the frontend."""
    try:
        token_response = await AuthenticateGoogle.authenticate(request, session)
        html_response = google_oauth_popup_service.create_response(success=True, data=token_response.model_dump())
        return html_response
    except HTTPException as error:
        html_response = google_oauth_popup_service.create_response(success=False, data={"detail": error.detail})
        return html_response


# GOOGLE ACCOUNT LINKING

@auth_router.post("/google/link", response_model=None)
async def google_link_endpoint(request: Request, session: DatabaseSession, current_user: CurrentUser):
    """Start linking a Google account to the authenticated user."""
    redirect_response = await AuthenticateGoogle.start_link(request, session, current_user)
    if "application/json" in request.headers.get("accept", "").lower():
        return {"authorization_url": redirect_response.headers["location"]}
    return redirect_response


@auth_router.get("/google/link/callback", response_model=None)
async def google_link_callback_endpoint(request: Request, session: DatabaseSession) -> HTMLResponse:
    """Complete Google account linking and communicate the result to the frontend."""
    try:
        await AuthenticateGoogle.link_account(request, session)
        html_response = google_oauth_popup_service.create_response(success=True, data={"message": "Google account linked successfully."})
        return html_response
    except HTTPException as error:
        html_response = google_oauth_popup_service.create_response(success=False, data={"detail": error.detail})
        return html_response


@auth_router.delete("/google/link", response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def google_unlink_callback_endpoint(session: DatabaseSession, current_user: CurrentUser) -> None:
    """Unlink the Google account from the authenticated user."""
    AuthenticateGoogle.unlink_account(session, current_user)


# TWO-FACTOR AUTHENTICATION

# Complete the second factor during login.
@auth_router.post("/2fa/verify", response_model=LoginResponse, status_code=status.HTTP_200_OK)
def verify_login_otp_endpoint(session: DatabaseSession, request: VerifyTwoFactorCodeRequest) -> LoginResponse:
    """Verify the login code and return an access token."""
    response = VerifyLoginOTP.execute(request, session)
    return response


# Check whether two-factor authentication is enabled.
@auth_router.get("/2fa/status", status_code=status.HTTP_200_OK)
def get_two_factor_status_endpoint(current_user: CurrentUser) -> dict[str, bool]:
    """Return the authenticated user's two-factor authentication status."""
    return {"two_factor_enabled": TwoFactorAuth.get_status(current_user)}


# Request activation and send the verification code.
@auth_router.post("/2fa/enable", response_model=None, status_code=status.HTTP_200_OK)
def request_two_factor_activation(session: DatabaseSession, current_user: CurrentUser) -> dict[str, UUID]:
    """Request a challenge to enable two-factor authentication."""
    challenge_id = TwoFactorAuth.request_two_factor_change(session, current_user, ChallengePurpose.ENABLE_2FA)
    return {"challenge_id": challenge_id}


# Verify the code and enable two-factor authentication.
@auth_router.post("/2fa/enable/verify", response_model=None, status_code=status.HTTP_200_OK)
def verify_two_factor_activation(session: DatabaseSession, request: VerifyTwoFactorCodeRequest, current_user: CurrentUser) -> dict[str, str]:
    """Verify the activation code and enable two-factor authentication."""
    TwoFactorAuth.verify_two_factor_change(
        session			= session,
        user			= current_user,
        challenge_id	= request.challenge_id,
        code			= request.code,
        purpose			= ChallengePurpose.ENABLE_2FA,
    )
    return {"message": "Two-factor authentication enabled successfully."}


# Request deactivation and send the verification code.
@auth_router.post("/2fa/disable", response_model=None, status_code=status.HTTP_200_OK)
def request_two_factor_deactivation(session: DatabaseSession, current_user: CurrentUser) -> dict[str, UUID]:
    """Request a challenge to disable two-factor authentication."""
    challenge_id = TwoFactorAuth.request_two_factor_change(session, current_user, ChallengePurpose.DISABLE_2FA)
    return {"challenge_id": challenge_id}


# Verify the code and disable two-factor authentication.
@auth_router.post("/2fa/disable/verify", response_model=None, status_code=status.HTTP_200_OK)
def verify_two_factor_deactivation(session: DatabaseSession, request: VerifyTwoFactorCodeRequest, current_user: CurrentUser) -> dict[str, str]:
    """Verify the deactivation code and disable two-factor authentication."""
    TwoFactorAuth.verify_two_factor_change(
        session			= session,
        user			= current_user,
        challenge_id	= request.challenge_id,
        code			= request.code,
        purpose			= ChallengePurpose.DISABLE_2FA,
    )
    return {"message": "Two-factor authentication disabled successfully."}


# ADMINISTRATIVE USER MANAGEMENT

@users_router.post("/admin", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def admin_create_user_endpoint(session: DatabaseSession, actor: AdminUser, data: CreateUserRequest) -> UserResponse:
    """Create a user account as an active administrator."""
    return AdminUserManagement.create_user(session, actor, data)

@users_router.get("/admin", response_model=UserListResponse)
def admin_list_users_endpoint(
    session:		DatabaseSession,
    actor:			AdminUser,
    skip:			int = Query(default=0, ge=0, description="Número de resultados que se omiten."),
    limit:			int = Query(default=100, ge=1, le=100, description="Máximo de resultados de la página."),
    search_term:	str | None = Query(default=None, description="Buscar por nombre, email o UUID."),
    role:			UserRole | None = Query(default=None, description="Filtrar por rol."),
    is_active:		bool | None = Query(default=None, description="True: activos; false: inactivos; omitido: todos."),
    sort_by:		UserSortField = Query(default="created_at", description="Campo de ordenación."),
    sort_order:		Literal["asc", "desc"] = Query(default="desc", description="Dirección de ordenación."),
) -> UserListResponse:
    """Search users with filtering, sorting, and pagination as an administrator."""
    return AdminUserManagement.list_users(session, actor, skip, limit, search_term, role, is_active, sort_by, sort_order)

@users_router.get("/admin/{user_id}", response_model=UserResponse)
def admin_get_user_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID) -> UserResponse:
    """Retrieve a user by ID as an administrator."""
    return AdminUserManagement.get_user(session, actor, user_id)

@users_router.patch("/admin/{user_id}", response_model=UserResponse)
def admin_update_user_profile_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID, data: UpdateUserRequest) -> UserResponse:
    """Update a user's profile as an administrator."""
    return AdminUserManagement.update_profile(session, actor, user_id, data)

@users_router.patch("/admin/{user_id}/email", response_model=UserResponse)
def admin_update_user_email_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID, data: UpdateUserEmailRequest) -> UserResponse:
    """Change a user's email address as an administrator."""
    return AdminUserManagement.update_email(session, actor, user_id, data)

@users_router.patch("/admin/{user_id}/role", response_model=UserResponse)
def admin_update_user_role_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID, data: UpdateUserRoleRequest) -> UserResponse:
    """Change a user's role as an administrator."""
    return AdminUserManagement.update_role(session, actor, user_id, data)

@users_router.patch("/admin/{user_id}/status", response_model=UserResponse)
def admin_update_user_status_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID, data: UpdateUserStatusRequest) -> UserResponse:
    """Activate or deactivate a user account as an administrator."""
    return AdminUserManagement.update_active_status(session, actor, user_id, data)

@users_router.patch("/admin/{user_id}/password", response_model=UserResponse)
def admin_reset_user_password_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID, data: ResetUserPasswordRequest) -> UserResponse:
    """Reset a user's password as an administrator."""
    return AdminUserManagement.reset_password(session, actor, user_id, data)

@users_router.delete("/admin/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_delete_user_endpoint(session: DatabaseSession, actor: AdminUser, user_id: UUID) -> None:
    """Permanently delete a user account as an administrator."""
    AdminUserManagement.delete_user(session, actor, user_id)

# OWN ACCOUNT MANAGEMENT

@users_router.get("/me", response_model=UserResponse)
def get_current_user_endpoint(current_user: CurrentUser) -> UserResponse:
    """Return the authenticated user's public profile."""
    return UserResponse.model_validate(current_user)

@users_router.patch("/me", response_model=UserResponse)
def update_own_profile_endpoint(session: DatabaseSession, actor: CurrentUser, data: UpdateUserRequest) -> UserResponse:
    """Update the authenticated user's profile."""
    return UserAccount.update_profile(session, data, actor)

@users_router.patch("/me/password", response_model=UserResponse)
def change_own_password_endpoint(session: DatabaseSession, actor: CurrentUser, data: ChangeUserPasswordRequest) -> UserResponse:
    """Change the authenticated user's password."""
    return UserAccount.change_password(session, data, actor)

# GPDR COMPLIANCE

@users_router.get("/me/data", response_class=Response, responses={200: {"model": UserDataExportResponse}})
def export_own_data_endpoint(session: DatabaseSession, actor: CurrentUser) -> Response:
    """Download the authenticated user's personal data as JSON."""
    return UserPrivacy.download_data(session, actor)

@users_router.post("/me/deletion/request", response_model=None, status_code=status.HTTP_200_OK)
def request_own_account_deletion_endpoint(session: DatabaseSession, actor: CurrentUser) -> dict[str, UUID]:    
    """Send a verification code to confirm the authenticated user's account deletion."""
    challenge_id = UserPrivacy.request_account_deletion(session, actor)
    return {"challenge_id": challenge_id}

@users_router.post("/me/deletion/confirm", response_class=Response, response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def confirm_own_account_deletion_endpoint(session: DatabaseSession, actor: CurrentUser, data: ConfirmAccountDeletionRequest) -> Response:
    """Verify the confirmation code and permanently delete the authenticated account."""
    UserPrivacy.confirm_account_deletion(session, actor, data)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    return response


# DOCUMENT MANAGEMENT

# Advanced document search.
@documents_router.get("", response_model=DocumentListResponse)
def search_documents_endpoint(
    session:		DatabaseSession,
    actor:			CurrentUser,
    search_term:	str | None = Query(default=None, description="Buscar por nombre de archivo o referencia documental."),
    document_type:	DocumentType | None = Query(default=None, description="Filtrar por tipo de documento."),
    status:			ProcessStatus | None = Query(default=None, description="Filtrar por estado de procesamiento."),
    start_date:		date | None = Query(default=None, description="Fecha inicial de recepción, inclusiva, en UTC."),
    end_date:		date | None = Query(default=None, description="Fecha final de recepción, inclusiva, en UTC."),
    sort_by:		DocumentSortField = Query(default="received_at", description="Campo de ordenación."),
    sort_order:		Literal["asc", "desc"] = Query(default="desc", description="Dirección de ordenación."),
    skip:			int = Query(default=0, ge=0, description="Número de resultados que se omiten."),
    limit:			int = Query(default=20, ge=1, le=100, description="Máximo de resultados de la página."),
) -> DocumentListResponse:
    """Search accessible documents with filtering, sorting, and pagination."""
    return DocumentSearchService.search(session, actor, search_term, document_type, status, start_date, end_date, sort_by, sort_order, skip, limit)


# Secure document upload and quarantine.
@documents_router.post("/upload", response_model=None)
async def upload_endpoint(session: DatabaseSession, actor: CanUploadDocuments, file: UploadFile = File(...)) -> dict[str, Any]:
    """Validate, quarantine when required, and securely store an uploaded document."""
    return await DocumentUploadService.execute(session, actor, file)

# Authorized preview or download of the original file.
@documents_router.get("/{file_id}/view", response_class=Response)
def view_document_endpoint(
    session:	DatabaseSession,
    actor: 		CurrentUser,
    file_id: 	UUID,
    download: 	bool = Query(default=False,description="Download the original instead of displaying it.",),
) -> Response:
    """Return an accessible original document for preview or download."""

    content, mime_type, original_filename = DocumentViewService.execute(session,actor,file_id,)

    # Remove directory components and control characters from the name.
    filename = Path(original_filename.replace("\\", "/")).name
    filename = "".join(character for character in filename if character.isprintable())
    if filename in ("", ".", ".."):
        filename = "document"

    disposition = "attachment" if download else "inline"
    encoded_filename = quote(filename, safe="")

    return Response(content=content,media_type=mime_type, headers={"Content-Disposition": (f"{disposition}; filename=\"document\"; " f"filename*=UTF-8''{encoded_filename}"),"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",},)


# Document extraction through the configured AI provider.
@documents_router.post("/{file_id}/extract", response_model=None)
async def extract_endpoint(session: DatabaseSession, actor: CanManageDocuments, file_id: UUID) -> dict[str, Any]:
    """Extract structured data from an accessible document."""
    return await DocumentExtractService.execute(session, actor, file_id)


# Field-level encryption and persistence after confirmation.
@documents_router.post("/{file_id}/save", response_model=None)
async def save_document_endpoint(
    session:    DatabaseSession,
    actor:      CanManageDocuments,
    file_id:    UUID,
    payload:    Annotated[ InvoiceSavePayload | DeliveryNoteSavePayload, Body(discriminator="document_type")]
) -> dict[str, Any]:
    """Save the confirmed document data using field-level encryption."""
    return await DocumentSaveService.execute(session, actor, file_id, payload)


# In-memory document export in the requested format.
@documents_router.get("/export", response_model=None)
async def export_endpoint(
    session:	DatabaseSession,
    actor:		CanExportDocuments,
    format:		str = Query("csv", pattern="^(csv|excel|json|zip|preview)$"),
    start_date:	date | None = None,
    end_date:	date | None = None,
    cif:		str | None = None,
    entity_type: Literal["invoices", "delivery_notes"] = Query(default="invoices", description="Entity type to export.")) -> StreamingResponse | dict[str, Any]:
    """Export document data or return an export preview."""
    return await DocumentExportService.execute(session, format, start_date, end_date, cif, entity_type)


# Batch import of invoices and delivery notes.
@documents_router.post("/import", response_model=None, status_code=status.HTTP_201_CREATED)
async def import_endpoint(
    session:		DatabaseSession,
    actor:			CanImportDocuments,
    file:			Annotated[UploadFile, File(...)],
    format:			Annotated[Literal["csv", "json", "xml"], Query(...)],
    entity_type:	Annotated[Literal["invoices", "delivery_notes"], Query(...)],
) -> dict[str, Any]:
    """Import invoices or delivery notes from a supported structured file."""
    response = await ImportService.execute(session, actor, file, format, entity_type)
    return response

# Delete the document and its associated records through CASCADE.
@documents_router.delete( "/{file_id}", response_class=Response, status_code=status.HTTP_204_NO_CONTENT,
    responses={ 202: {"description": "Data deleted; physical cleanup pending."},
        		403: {"description": "Insufficient permissions."},
        		404: {"description": "Document not found."},
        		409: {"description": "Document busy; retry later."}})
def delete_document_endpoint(session: DatabaseSession, actor: CanManageDocuments, file_id: UUID) -> Response:
    """Delete document data and attempt encrypted file cleanup."""

    completed 	= DocumentDeleteService.execute(session, actor, file_id)
    response	= Response(status_code=status.HTTP_204_NO_CONTENT if completed else status.HTTP_202_ACCEPTED,  
                           headers={"Cache-Control": "no-store"})
    return response


# CHAT OPERATIONS

@chat_router.post("/ask", response_model=None)
async def ask_database(session: DatabaseSession, actor: CurrentUser, query: str, _: None = Depends(ChatService.enforce_chat_rate_limit)) -> StreamingResponse:
    """Answer catalog questions using server-sent events."""

    return await ChatService.answer_question(session, actor, query)

# INVOICE MANAGEMENT

@invoices_router.get("", response_model=InvoiceListResponse)
def list_invoices_endpoint(
    session:        DatabaseSession,
    actor:          CanReadInvoices,
    search_term:    str | None = Query(default=None, max_length=100, description="Buscar por número de factura o descripción."),
    emitter_id:     UUID | None = Query(default=None, description="Filtrar por empresa emisora."),
    receiver_id:    UUID | None = Query(default=None, description="Filtrar por empresa receptora."),
    start_date:     date | None = Query(default=None, description="Fecha inicial de emisión, inclusiva."),
    end_date:       date | None = Query(default=None, description="Fecha final de emisión, inclusiva."),
    skip:           int = Query(default=0, ge=0, description="Número de resultados que se omiten."),
    limit:          int = Query(default=20, ge=1, le=100, description="Máximo de resultados de la página."),
    sort_by:        InvoiceSortField = Query(default="invoice_date", description="Campo de ordenación."),
    sort_order:     Literal["asc", "desc"] = Query(default="desc", description="Dirección de ordenación."),
) -> InvoiceListResponse:
    """Search invoices with filtering, sorting, and pagination."""

    return InvoiceManagement.list_invoices(session, actor, search_term, emitter_id, receiver_id, start_date, end_date, skip, limit, sort_by, sort_order)


@invoices_router.get("/{invoice_id}", response_model=InvoiceResponse)
def get_invoice_endpoint(session: DatabaseSession, actor: CanReadInvoices, invoice_id: UUID)-> InvoiceResponse:
    """Retrieve an invoice, including its detail lines."""
    return InvoiceManagement.get_invoice(session, actor, invoice_id)


@invoices_router.post("", response_model=InvoiceResponse, status_code=status.HTTP_201_CREATED)
def create_invoice_endpoint(session: DatabaseSession, actor: CanManageInvoices,  data: CreateInvoiceRequest) -> InvoiceResponse:
    """Create an invoice and its detail lines without an associated file."""
    return InvoiceManagement.create_invoice(session, actor, data)


@invoices_router.put("/{invoice_id}", response_model=InvoiceResponse)
def replace_invoice_endpoint(session: DatabaseSession, actor: CanManageInvoices, invoice_id: UUID, data: ReplaceInvoiceRequest) -> InvoiceResponse:
    """Replace every editable invoice field and the complete detail line list."""
    return InvoiceManagement.replace_invoice(session, actor, invoice_id, data)


@invoices_router.delete("/{invoice_id}", response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def delete_invoice_endpoint(session: DatabaseSession, actor: CanManageInvoices, invoice_id: UUID) -> None:
    """Delete an invoice and its lines while preserving the associated file."""
    InvoiceManagement.delete_invoice(session, actor, invoice_id)

# DELIVERY NOTE MANAGEMENT

@notes_router.get("", response_model=DeliveryNoteListResponse)
def list_delivery_notes_endpoint(
    session:        DatabaseSession,
    actor:          CanReadDeliveryNotes,
    search_term:    str | None = Query(default=None, max_length=100, description="Search by delivery note reference."),
    supplier_id:    UUID | None = Query(default=None, description="Filter by supplying company."),
    receiver_id:    UUID | None = Query(default=None, description="Filter by receiving company."),
    start_date:     date | None = Query(default=None, description="Start delivery date, inclusive."),
    end_date:       date | None = Query(default=None, description="End delivery date, inclusive."),
    skip:           int = Query(default=0, ge=0, description="Number of results to skip."),
    limit:          int = Query(default=20, ge=1, le=100, description="Maximum number of results per page."),
    sort_by:        DeliveryNoteSortField = Query(default="delivery_date", description="Field to sort by."),
    sort_order:     Literal["asc", "desc"] = Query(default="desc", description="Sort direction."),
) -> DeliveryNoteListResponse:
    """Search delivery notes with filtering, sorting, and pagination."""

    return DeliveryNoteManagement.list_delivery_notes(session, actor, search_term, supplier_id, receiver_id, start_date, end_date, skip, limit, sort_by, sort_order)


@notes_router.get("/{delivery_id}", response_model=DeliveryNoteResponse)
def get_delivery_note_endpoint(session: DatabaseSession, actor: CanReadDeliveryNotes, delivery_id: UUID) -> DeliveryNoteResponse:
    """Retrieve one delivery note."""
    return DeliveryNoteManagement.get_delivery_note(session, actor, delivery_id)


@notes_router.post("", response_model=DeliveryNoteResponse, status_code=status.HTTP_201_CREATED)
def create_delivery_note_endpoint(session: DatabaseSession, actor: CanManageDeliveryNotes, data: CreateDeliveryNoteRequest) -> DeliveryNoteResponse:
    """Create a delivery note without an associated file."""
    return DeliveryNoteManagement.create_delivery_note(session, actor, data)


@notes_router.put("/{delivery_id}", response_model=DeliveryNoteResponse)
def replace_delivery_note_endpoint(
    session:        DatabaseSession,
    actor:          CanManageDeliveryNotes,
    delivery_id:    UUID,
    data:           ReplaceDeliveryNoteRequest,
) -> DeliveryNoteResponse:
    """Replace every editable field of an existing delivery note."""
    return DeliveryNoteManagement.replace_delivery_note(session, actor, delivery_id, data)


@notes_router.delete("/{delivery_id}", response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def delete_delivery_note_endpoint(session: DatabaseSession, actor: CanManageDeliveryNotes, delivery_id: UUID) -> None:
    """Delete a delivery note while preserving its associated file."""
    DeliveryNoteManagement.delete_delivery_note(session, actor, delivery_id)


# BACKUP MANAGEMENT

@backups_router.get("", response_model=BackupListResponse)
def list_backups_endpoint(actor: AdminUser) -> BackupListResponse:
    """List stored backup archives and the current retention limit."""
    return BackupManagement.list_backups()


@backups_router.post("", response_model=BackupCreateResponse, status_code=status.HTTP_201_CREATED)
def create_backup_endpoint(actor: AdminUser) -> BackupCreateResponse:
    """Trigger a manual PostgreSQL and storage backup."""
    return BackupManagement.create_backup()


@backups_router.put("/config", response_model=BackupConfigResponse)
def update_backup_config_endpoint(actor: AdminUser, data: UpdateBackupConfigRequest) -> BackupConfigResponse:
    """Update the maximum number of retained backups and rotate excess archives."""
    return BackupManagement.update_config(data)


@backups_router.get("/{filename}/download", response_model=None)
def download_backup_endpoint(actor: AdminUser, filename: str) -> FileResponse:
    """Download a stored backup archive."""
    backup_path = BackupManagement.get_backup_download_path(filename)
    return FileResponse(
        path=backup_path,
        media_type="application/gzip",
        filename=backup_path.name,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@backups_router.delete("/{filename}", response_model=None, status_code=status.HTTP_204_NO_CONTENT)
def delete_backup_endpoint(actor: AdminUser, filename: str) -> None:
    """Delete a stored backup archive."""
    BackupManagement.delete_backup(filename)

# SETTINGS AI MANAGEMENT (S-04)

settings_router = APIRouter(prefix="/settings", tags=["settings"])


@settings_router.get("/ai", response_model=AISettingsResponse)
def get_ai_settings_endpoint(actor: AdminUser) -> AISettingsResponse:
    """Return the active runtime AI and admin Telegram settings."""
    return SettingsAIManagement.get_ai_settings()


@settings_router.put("/ai", response_model=AISettingsResponse, status_code=status.HTTP_200_OK)
def update_ai_settings_endpoint(actor: AdminUser, data: UpdateAISettingsRequest) -> AISettingsResponse:
    """Update the active runtime AI provider and admin Telegram settings."""
    return SettingsAIManagement.update_ai_settings(data, actor_email=str(actor.email))


@settings_router.post("/ai/test", response_model=dict[str, Any])
async def test_ai_settings_endpoint(actor: AdminUser, data: TestAISettingsRequest | None = None) -> dict[str, Any]:
    """Test connectivity against the requested or active AI provider."""
    return await SettingsAIManagement.test_ai_settings(data)


@settings_router.post("/notifications/reload", response_model=AISettingsResponse)
def reload_notification_settings_endpoint(actor: AdminUser) -> AISettingsResponse:
    """POST /api/settings/notifications/reload - Recargar configuraciones de notificaciones desde Vault.
    
    Solo accesible por ADMIN. Devuelve configuración actualizada con telegram_chat_id, smtp_server, smtp_port.
    Nunca expone TELEGRAM_BOT_TOKEN ni LITELLM_API_KEY.
    """
    return SettingsAIManagement.reload_notification_settings()


