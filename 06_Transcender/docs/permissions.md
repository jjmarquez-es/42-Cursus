# Permissions

Protected operations require an active authenticated account. Roles are enforced by the backend, independently of button visibility. Sources: [authorization dependencies](../src/backend/services/auth/authorization.py), [routes](../src/backend/services/core/routes.py) and service-level ownership checks.

| Operation | ADMIN | DOCUMENT_MANAGER | DOCUMENT_READER | USER |
| --- | :---: | :---: | :---: | :---: |
| Create, list, edit or delete other accounts | Yes | No | No | No |
| Invite/reinvite accounts | Yes | No | No | No |
| Read/update own profile or password | Own | Own | Own | Own |
| Manage own 2FA / Google linking | Own | Own | Own | Own |
| Download personal data / request self-deletion | Own | Own | Own | Own |
| Search documents | All | All | All | Own |
| Upload original | Yes | Yes | No | Yes |
| Preview/download original | All | All | All | Own |
| Extract and confirm document fields | Yes | Yes | No | No |
| Delete document and associated records | Yes | Yes | No | No |
| Import/export business records | Yes | Yes | No | No |
| Read invoices/delivery notes | Yes | Yes | Yes | No |
| Create/replace/delete business records | Yes | Yes | No | No |
| Query document assistant | Authorized catalogue | Authorized catalogue | Authorized catalogue | Own document metadata |
| Administrative health/readiness | Yes | No | No | No |
| Send notification test messages | Yes | No | No | No |

## Account protections

Self-service profile, privacy and security operations are restricted to the current account. Deletion, deactivation and role changes protect the last active administrator. Self-deletion requires an emailed temporary code and explicit confirmation.

Deleting an account does not delete its business documents or shared records; see [privacy](privacy.md).

## Public and unauthenticated operations

- `/api/healthy_system/live` is public liveness.
- Invitation registration requires a valid code; it is not unrestricted registration.
- Login and OTP verification require their corresponding credentials/challenge.
- Google redirects/callbacks use the OAuth flow and state validation. Linking requires an active local account and a JWT; the linked Google identity is then used for sign-in. Popup results can require a second-factor challenge before a full session is issued.
- The landing page and legal pages are public.

The public integration routes require both X-API-Key and JWT, retaining the resource's role restrictions. See [API](api.md).

## Ownership and the assistant

USER can upload and consult their originals. Chat permits only metadata searches within that ownership scope; it cannot expand access to other owners or business-record operations. The backend validates the catalogue plan before retrieving data.

The model is selected through configuration. No `/api/chat/model` endpoint exists.

## Verification

Use separate accounts for all four roles and distinct USER owners. Check both direct API calls and UI behavior, role changes during an open session, inactive accounts and concurrent last-administrator changes. Relevant cases are listed in [manual checks](testing/manual-checks.md).
