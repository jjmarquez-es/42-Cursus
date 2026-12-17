# io_moon Privacy Policy

**Last updated: 11 December 2026**

Academic demonstration with fictional data. This policy describes io_moon’s account, document and AI processing; example contact details are not an operational external privacy channel.

## 1. Operator, contact and scope

io_moon is an academic document-management project created as part of the 42 curriculum by jumarque, juagomez, alexigar and emcorona. This policy explains how the demonstration version handles account information, documents and assistant queries.

The io_moon team operates this demo. Mentioning 42 describes the academic context; it does not identify the school as the controller of this instance.

Demonstration contact: admin@transcender.com. This is an example address, not a verified external mailbox for privacy requests. During a demonstration, questions and requests should be addressed to the team presenting the instance.

The demo is intended for fictional accounts, companies and documents. Before using real personal data, an operator must identify the controller and an effective contact channel, and establish the applicable legal bases, providers, hosting arrangements and retention information.

## 2. Information processed and its sources

Information is supplied by users, by administrators inviting or managing accounts and, when Google linking is used, by Google.

- Account information: name, email, internal identifier, role, active status, creation/update timestamps and 2FA status. Google linking adds the linked account identifier.
- Authentication information: password hashes and invitation/verification records, including code hashes, purpose, expiry, attempt counts and consumption. Passwords are not stored in plain text. Verification codes are delivered through the configured email service.
- Documents: uploaded originals, filenames, internal paths, MIME type, size, SHA-256 hash, owner, classification, processing status and timestamps. Document contents can include names, tax identifiers and other third-party information if users place it in a file.
- Business records: companies, tax identifiers, business names, references, dates, amounts, invoices, invoice lines and delivery notes, entered through forms, extraction or CSV/JSON/XML imports.
- Assistant information: questions, query filters, authorized results and generated answers. The conversation is displayed in the page; infrastructure and model services may also record requests or activity.
- Technical information: IP addresses, request paths/parameters, timestamps, response codes and application/security diagnostics, depending on component logging. Recorded request parameters may contain query text.

## 3. Purposes and demonstration context

Fictional data is used to demonstrate invitation registration, authentication, permissions, document management, extraction and review, search, data exchange, the assistant and privacy controls.

The application also processes information for operational notifications, access protection, malware and duplicate detection, troubleshooting and backup recovery. The demo does not include advertising or commercial user analytics.

Using the application is not blanket consent to every processing activity. If an instance handles real personal data, its controller must identify and explain the legal basis for each purpose and the conditions for optional integrations.

## 4. Access and visibility

Protected operations require an authorized account. The backend checks the account's status and permissions.

ADMIN manages users and administrative functions; DOCUMENT_MANAGER manages documents and business records; DOCUMENT_READER consults permitted resources; USER accesses the scope of their own documents. Specific operations remain subject to server-side authorization.

Administrators and authorized infrastructure maintainers can access data, files, backups, logs and support services within their permissions. Information is not automatically published in an open gallery, but authorized downloads, exports and notifications create additional copies or recipients.

## 5. AI processing and external services

The demo uses a LiteLLM proxy connected to a remote inference server. OCR runs in the application environment, but model generation is not exclusively local: submitted information leaves the io_moon deployment.

- Document extraction: text read from a document, including OCR output, is sent to the model for classification and field extraction. It can contain personal or business information from the original.
- Assistant: the question and a description of permitted catalogue operations are submitted to interpret the request. The backend validates the operation and permissions, then may send the question, filters and retrieved results to generate an answer. The model does not receive unrestricted direct database access.
- Google: authentication/linking exchanges the information needed to verify the identity. Google's own terms apply to its services.
- Email: the configured SMTP service receives recipients, subjects and content, including invitation, 2FA and deletion codes. The demo uses Mailpit, where the operator can inspect messages.
- Telegram, when configured: notifications go to the administrator-selected chat. They can include filenames, document identifiers, document type, issuer name and extracted totals.

This demo does not establish or verify the remote AI operator's hosting country, retention periods, training practices or contractual safeguards. It does not guarantee deletion by Google, Telegram or an external email service when a local account is deleted. Demonstrations should therefore use fictional information.

AI classifications and answers support human review. They are not used by io_moon to make employment, credit or other decisions affecting people's rights.

## 6. Security measures

- HTTPS protects browser connections to Nginx and the configured connection to the remote inference server.
- New account passwords require 8–128 characters, an uppercase ASCII letter, a lowercase ASCII letter, a digit and an ASCII punctuation symbol; see the [password policy](api.md#password-policy). Passwords use Argon2 hashes. Temporary codes have hashed verification values, expiry, attempt limits and single-use controls.
- Original files and selected text fields, such as business names, use Fernet encryption with an installation-wide key. Other searchable or relational fields remain available in the database.
- Vault centralizes secrets loaded into backend memory. Private startup configuration also exists outside the database; the project does not claim that all secrets or data exist only in RAM.
- Original uploads undergo size/type checks and ClamAV scanning before acceptance. Detected threats are isolated; scanner failures prevent acceptance. Structured imports follow data validation rather than the same antivirus pipeline.
- Extraction may create decrypted temporary files that cleanup attempts to remove afterwards. Backups and encryption keys also require protection by the operator.

These measures reduce risk without guaranteeing absolute security. The development deployment uses self-signed certificates, development-mode Vault and administrative support tools.

## 7. Cookies, browser storage and sessions

- sessionStorage holds the JWT and basic interface profile data. Protected API calls send the token as a Bearer credential. Logout clears this storage; its lifetime also depends on the tab lifecycle and browser behavior.
- JWT expiry follows server configuration; the project template specifies 30 minutes. Pages using the session guard have a separate 60-minute inactivity timer. Page activity does not automatically renew an expired JWT.
- The io_moon_session cookie holds temporary OAuth state. It is signed, not encrypted, and configured with Secure, HttpOnly, SameSite=Lax and a maximum age of one hour.
- localStorage holds the administrator's pending-invitation cache, which can include emails, identifiers and expiry information. It is filtered when the panel is used and cleared by global logout. Code expiry does not immediately erase every stored copy of its information.
- io_moon does not incorporate advertising cookies or commercial trackers. External services such as Google can apply their own mechanisms when their pages are accessed.

## 8. Retention and backups

- Accounts and business records remain while used in the demo or until removed through their respective procedures. There is no general automatic inactivity-based deletion period for accounts, documents, invoices or delivery notes.
- Default code validity is 30 minutes for invitations and 5 minutes for OTP verification. Expiry prevents use; records may remain until their corresponding cleanup or deletion.
- Originals remain encrypted until document deletion. This policy does not define a general automatic purge period for quarantined threats or technical logs.
- The backup service creates daily database/storage archives with a default retention target of three archives. This is not a guaranteed number of days: it depends on execution and operator management. Archives include storage contents, which may contain quarantine or temporary files.
- Mailpit, email, Telegram, LiteLLM and the inference server can hold information outside account tables. Local deletion does not automatically erase those copies or previously downloaded/exported information.

When a demonstration ends, the team manages demonstration data, storage, backups and messages separately. Closing the application does not trigger a global automatic deletion.

## 9. Personal export and account deletion

Privacy controls allow an active account to download personal information and request deletion using an emailed confirmation code.

- Personal JSON export contains profile information, role/status, timestamps, 2FA/linking information and metadata of owned documents, plus the invitation matching the current email when present.
- It excludes passwords, hashes, codes, keys, original files and a complete export of business records. Document/business exports have their own permissions.
- Account deletion requires a temporary code and explicit confirmation. The last active administrator must arrange another active administrator before completing self-deletion.
- Deletion removes the account, its authentication challenges, the invitation matching its current email and that email from pending document-cleanup notifications.
- Documents lose their account-owner association, but originals, companies, invoices, lines and delivery notes remain. Removing ownership does not anonymize their content or erase all personal information they may contain.
- Document deletion is separate and permission-controlled. It removes associated records according to database relationships and requests original-file cleanup. Cleanup failures receive bounded retries and may require administrative intervention.

## 10. Rights and requests

For processing subject to the GDPR, individuals can request access, rectification, erasure, restriction, objection and portability where applicable. Consent, when relied on, can be withdrawn without affecting earlier lawful processing. Individuals can also complain to the Spanish Data Protection Authority (AEPD).

Requests normally receive a response within one month. Where an extension is permitted because of complexity or request volume, it must be communicated within that first month. Proportionate information may be requested to verify identity.

For this demo, address requests to the team operating the demonstration; admin@transcender.com is only a demonstration reference. Requests concerning document contents, backups or external services should specify that scope: account deletion does not automatically resolve them.

## 11. Responsible demo use

Use the fictional accounts and samples prepared for testing. Do not upload real client documents, payroll records, identity documents, sensitive data or third-party information you are not authorized to process.

The academic context does not remove obligations that apply when real personal data is used. A deployment with a different operator, providers or configuration needs privacy information adapted to that use.

## 12. Updates and references

The team will update this policy when the demo's data handling, integrations or operation changes. The update date identifies the published version.

- [io_moon Terms of Service](../src/frontend/terms.html)
- [General Data Protection Regulation — official text](https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX%3A32016R0679)
- [AEPD — exercising your rights](https://www.aepd.es/derechos-y-deberes/conoce-tus-derechos)
