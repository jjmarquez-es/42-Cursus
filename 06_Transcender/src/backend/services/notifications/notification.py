"""Build and send notifications for business operations (S-03).

Soporte para notificaciones Telegram al administrador de eventos del sistema.
"""

from datetime import datetime, timezone
from typing import Any

from infra.notifications.email import email_service
from infra.notifications.telegram import telegram_service

import logging

logger = logging.getLogger(__name__)


class NotificationService:
    """Build business notification messages and delegate their delivery."""

    # DOCUMENT NOTIFICATIONS

    @staticmethod
    def notify_document_change(to_email: str, action: str, reference: str) -> bool:
        """Send a document operation notification synchronously."""
        try:
            subject, body = NotificationService._build_document_message(action, reference)
            
            email_sent = email_service.send_email(subject, body, to_email)
            if not email_sent:
                logger.warning(f"Document notification was not sent. action={action} reference={reference}")
            return email_sent
        
        except Exception:
            logger.exception(f"Could not process document notification. action={action} reference={reference}")
            return False

    @staticmethod
    async def notify_document_change_async(to_email: str, action: str, reference: str) -> bool:
        """Send a document operation notification asynchronously."""
        try:
            subject, body = NotificationService._build_document_message(action, reference)
            
            email_sent = await email_service.send_email_async(subject, body, to_email)
            if not email_sent:
                logger.warning(f"Document notification was not sent. action={action} reference={reference}")
            return email_sent
        
        except Exception:
            logger.exception(f"Could not process document notification. action={action} reference={reference}")
            return False

    @staticmethod
    def _build_document_message(action: str, reference: str) -> tuple[str, str]:
        """Build the shared document notification subject and body."""

        timestamp = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        subject = f"[IO_moon] {action}"
        body = ("Se ha realizado la siguiente operación documental:\n\n"
            f"{action}\n"
            f"Referencia: {reference}\n\n"
            f"Fecha: {timestamp}\n"
        )
        return (subject, body)

    # ACCOUNT NOTIFICATIONS

    @staticmethod
    def notify_account_change(to_email: str, action: str) -> bool:
        """Send an account operation notification synchronously."""
        try:
            subject, body = NotificationService._build_account_message(action)
            
            email_sent = email_service.send_email(subject, body, to_email)
            if not email_sent:
                logger.warning(f"Account notification was not sent. action={action}")
            return email_sent
        
        except Exception:
            logger.exception(f"Could not process account notification. action={action}")
            return False

    @staticmethod
    async def notify_account_change_async(to_email: str, action: str) -> bool:
        """Send an account operation notification asynchronously."""
        try:
            subject, body = NotificationService._build_account_message(action)            
            email_sent = await email_service.send_email_async(subject, body, to_email)
            if not email_sent:
                logger.warning(f"Account notification was not sent. action={action}")      
            return email_sent
        
        except Exception:
            logger.exception(f"Could not process account notification. action={action}")
            return False

    @staticmethod
    def _build_account_message(action: str) -> tuple[str, str]:
        """Build the shared account notification subject and body."""

        timestamp = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        subject = f"[IO_moon] {action}"
        body = ("Se ha realizado la siguiente operación sobre tu cuenta:\n\n"
            f"{action}\n\n"
            f"Fecha: {timestamp}\n"
        )
        return (subject, body)

    # REGISTRATION INVITATIONS

    @staticmethod
    def notify_registration_invitation(to_email: str, code: str, expiration_minutes: int) -> bool:
        """Build and send a registration invitation email."""

        (subject, body) = NotificationService._build_registration_invitation_message(code, expiration_minutes)
        email_sent = email_service.send_email(subject, body, to_email)
        return email_sent

    @staticmethod
    def _build_registration_invitation_message(
        code: str,
        expiration_minutes: int,
    ) -> tuple[str, str]:
        """Build the registration invitation subject and body."""

        subject = "IO_moon - Invitación de registro"
        body = ("Has recibido una invitación para registrarte en IO_moon.\n\n"
            f"Tu código de invitación es: {code}\n\n"
            "Abre la pantalla de inicio de sesión y selecciona 'Registrarse con invitación'.\n"
            "Introduce este mismo email, tu nombre, una contraseña y el código recibido.\n\n"
            f"El código caduca en {expiration_minutes} minutos y solo puede utilizarse una vez.\n\n"
            "Si no esperabas esta invitación, puedes ignorarla."
        )
        return (subject, body)

    # TWO-FACTOR AUTHENTICATION

    @staticmethod
    def notify_two_factor_code(to_email: str, code: str, expiration_minutes: int) -> bool:
        """Build and send a two-factor verification code email."""

        subject, body = NotificationService._build_two_factor_code_message(code, expiration_minutes)
        email_sent = email_service.send_email(subject, body, to_email)
        return email_sent

    @staticmethod
    def _build_two_factor_code_message(code: str, expiration_minutes: int) -> tuple[str, str]:
        """Build the two-factor verification email subject and body."""

        subject = "IO moon - Código de verificación"
        body = ("Tu código de verificación de IO moon es:\n\n"
            f"{code}\n\n"
            f"Este código caduca en {expiration_minutes} minutos.\n\n"
            "Si no has solicitado este código, puedes ignorar este mensaje."
        )
        return (subject, body)

    # ACCOUNT DELETION

    @staticmethod
    def notify_account_deletion_code(to_email: str, code: str, expiration_minutes: int) -> bool:
        """Build and send an account deletion verification code."""

        subject, body = NotificationService._build_account_deletion_code_message(code, expiration_minutes)
        email_sent = email_service.send_email(subject, body, to_email)
        return email_sent

    @staticmethod
    def _build_account_deletion_code_message(code: str, expiration_minutes: int) -> tuple[str, str]:
        """Build the account deletion verification subject and body."""

        subject = "IO_moon - Confirmación de eliminación de cuenta"
        body = ("Has solicitado eliminar tu cuenta de IO_moon.\n\n"
            f"Tu código de confirmación es: {code}\n\n"
            f"El código caduca en {expiration_minutes} minutos y solo puede utilizarse una vez.\n\n"
            "Para completar la operación, introduce este código y confirma la eliminación en la pantalla de tu cuenta.\n\n"
            "La operación eliminará tu cuenta y sus datos de acceso. Los documentos y registros compartidos de la organización se conservarán, "
            "desvinculados de tu cuenta.\n\n"
            "No compartas este código. Si no has solicitado la eliminación, no confirmes la operación y contacta con el administrador de la plataforma."
        )
        return (subject, body)

    @staticmethod
    def notify_account_deleted(to_email: str) -> bool:
        """Build and send confirmation after the account deletion is committed."""

        subject, body = NotificationService._build_account_deleted_message()
        email_sent = email_service.send_email(subject, body, to_email)
        return email_sent

    @staticmethod
    def _build_account_deleted_message() -> tuple[str, str]:
        """Build the completed account deletion subject and body."""

        timestamp = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        subject = "IO_moon - Cuenta eliminada"
        body = ("La eliminación de tu cuenta de IO_moon se ha completado.\n\n"
            "Tu cuenta y sus datos de acceso se han eliminado del sistema activo y ya no puedes acceder con ella.\n\n"
            "Los documentos, facturas, albaranes y registros compartidos de la organización se conservan. La vinculación de propiedad de tus documentos con tu cuenta se ha eliminado; el contenido de los archivos no se ha modificado.\n\n"
            "Este mensaje confirma la eliminación en el sistema activo. No implica la eliminación inmediata de correos ya enviados, registros técnicos o copias de seguridad, que tienen una conservación independiente.\n\n"
            f"Fecha de confirmación: {timestamp}\n\n"
            "Para solicitudes relacionadas con datos personales contenidos en documentos compartidos, contacta con el administrador de la plataforma."
        )
        return (subject, body)

    # DOCUMENT TELEGRAM NOTIFICATIONS

    @staticmethod
    async def notify_document_upload_telegram(filename: str | None, document_id: str) -> bool:
        """Build and send the existing document upload Telegram notification."""

        message = NotificationService._build_document_upload_telegram_message(filename, document_id, )
        notification_sent = await telegram_service.send_notification(message=message)
        return notification_sent

    @staticmethod
    def _build_document_upload_telegram_message(filename: str | None, document_id: str) -> str:
        """Build the Telegram message for a successfully registered upload."""
        return ( "✅ *Documento Seguro Ingresado*\n\n"
            f"📄 Archivo: `{filename}`\n"
            f"🔑 ID: `{document_id}`\n" )

    @staticmethod
    async def notify_document_extraction_telegram(extracted_data: dict[str, Any]) -> bool:
        """Build and send the existing extraction success Telegram notification."""

        message = NotificationService._build_document_extraction_telegram_message(extracted_data)
        notification_sent = await telegram_service.send_notification(message=message)
        return notification_sent

    @staticmethod
    def _build_document_extraction_telegram_message(extracted_data: dict[str, Any]) -> str:
        """Build the Telegram message using the existing extracted fields and defaults."""

        document_type = extracted_data.get("document_type") or "UNKNOWN"
        issuer_name = extracted_data.get("emitter_name") or "Unknown"
        total_amount = extracted_data.get("total")
        if total_amount is None:
            total_amount = "Not available"

        return ("🧠 *AI: Hybrid Extraction Completed*\n\n"
            f"🏷️ Type: `{document_type}`\n"
            f"🏢 Issuer: `{issuer_name}`\n"
            f"💰 Total: `{total_amount}`"
        )

    # TELEGRAM ADMIN NOTIFICATIONS (S-03) - Eventos del sistema al administrador

    @staticmethod
    def notify_admin_event_telegram_sync(title: str, detail: str, actor_email: str | None = None) -> bool:
        """
        Enviar notificación Telegram síncrona a eventos administrativos.
        
        Nunca lanza excepción ni rompe la operación principal.
        
        Args:
            title: Título del evento (ej: "Configuración IA actualizada")
            detail: Detalles del evento
            actor_email: Email del usuario que realizó la acción (opcional)
        
        Returns:
            True si se envió, False si no pudo enviarse
        """
        try:
            message = NotificationService._build_admin_event_message(title, detail, actor_email)
            
            # Solo enviar si Telegram está habilitado (salvo en test explícito)
            if not telegram_service.is_telegram_admin_enabled():
                logger.debug("Telegram admin notifications disabled.")
                return False
            
            return telegram_service.send_notification_sync(message)
        
        except Exception as e:
            logger.exception(f"Could not send admin event notification. error={type(e).__name__}")
            return False
    
    @staticmethod
    def _build_admin_event_message(title: str, detail: str, actor_email: str | None = None) -> str:
        """Build the Telegram message for an admin event."""
        timestamp = datetime.now(timezone.utc).strftime("%d/%m/%Y %H:%M UTC")
        
        if actor_email:
            return (f"🔔 *{title}*\n\n"
                f"{detail}\n\n"
                f"👤 Usuario: `{actor_email}`\n\n"
                f"⏰ {timestamp}"
            )
        else:
            return (f"🔔 *{title}*\n\n"
                f"{detail}\n\n"
                f"⏰ {timestamp}"
            )

    # MÉTODOS DE UTILIDAD PARA INTEGRACIÓN CON BACKUP Y USUARIOS

    @staticmethod
    def notify_backup_created_telegram_sync(backup_name: str, backup_size_mb: float) -> bool:
        """Notificar creación de backup al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="✅ Backup Creado",
            detail=f"Backup: `{backup_name}`\nTamaño: {backup_size_mb:.2f} MB",
            actor_email=None  # El backup puede ser automático o manual
        )
    
    @staticmethod
    def notify_backup_deleted_telegram_sync(backup_name: str) -> bool:
        """Notificar borrado de backup al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="🗑️ Backup Eliminado",
            detail=f"Backup eliminado: `{backup_name}`",
            actor_email=None
        )
    
    @staticmethod
    def notify_user_created_telegram_sync(email: str, role: str) -> bool:
        """Notificar creación de usuario al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="👤 Usuario Creado",
            detail=f"Email: `{email}`\nRol: `{role}`",
            actor_email=email  # El que creó el usuario es el mismo email
        )
    
    @staticmethod
    def notify_user_role_changed_telegram_sync(user_email: str, old_role: str, new_role: str) -> bool:
        """Notificar cambio de rol de usuario al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="🔄 Rol de Usuario Cambiado",
            detail=f"Usuario: `{user_email}`\nAnterior: `{old_role}` → Nuevo: `{new_role}`",
            actor_email=user_email
        )
    
    @staticmethod
    def notify_user_status_changed_telegram_sync(user_email: str, status: str) -> bool:
        """Notificar cambio de estado de usuario al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="🔒 Estado de Usuario Cambiado",
            detail=f"Usuario: `{user_email}`\nNuevo estado: `{status}`",
            actor_email=user_email
        )
    
    @staticmethod
    def notify_user_deleted_telegram_sync(user_email: str) -> bool:
        """Notificar eliminación de usuario al admin vía Telegram."""
        return NotificationService.notify_admin_event_telegram_sync(
            title="👤 Usuario Eliminado",
            detail=f"Usuario eliminado: `{user_email}`",
            actor_email=user_email
        )

