# Design System

The frontend combines shared design tokens, Tailwind utilities and reusable DOM components. Source paths beginning with `frontend/` are relative to `src/`.

## Tokens

| Token group | Values |
| --- | --- |
| Primary / hover | `#4f46e5` / `#4338ca` |
| Accent / hover | `#059669` / `#047857` |
| Background / surface / border | `#f8fafc` / `#ffffff` / `#e2e8f0` |
| Text / muted | `#1f2937` / `#6b7280` |
| Success / warning / danger | `#065f46` / `#92400e` / `#b91c1c` |
| Typography | System sans-serif and monospace stacks; no downloaded font is required. |
| SVG icons | shield, check, alert, close, upload, user, copy, refresh. |

Definitions: [styles.css](../src/frontend/css/styles.css). Build Tailwind from `src/` with `make tailwind`. The build reads `deployment/tailwind/input.css` and `tailwind.config.js`, writes a temporary compiled file under `deployment/tailwind/`, then copies it to `frontend/css/tailwind.css` and removes the temporary file. Pages load the final frontend file; edit the input/configuration rather than generated CSS.

## Component catalogue

[ui_components.js](../src/frontend/js/ui_components.js) exports ten functions through `window.UI`. A component's definition and a page's use are separate properties.

| Component | Interface and variants | Current composition/use |
| --- | --- | --- |
| Icon | `(name, className)`; SVG with currentColor/aria-hidden | Inside Button, Modal and EmptyState. |
| Badge | `(text, variant, pill)`; success/danger/warning/info/neutral | Roles/states in users.js; response badge in chat.js. |
| Spinner | `({size, text})`; sm/md/lg | Document loading in dashboard.js; Button loading state. |
| Button | `({label, variant, size, type, icon, loading, disabled, onClick})` | Available factory; no direct page-controller invocation. |
| Alert | `(container, message, variant, {autoHideMs})` | Administration feedback in users.js. |
| Card | `({title, subtitle, badge, content})` | Available factory; no direct page-controller invocation. |
| InputField | `({id, label, type, value, placeholder, required, hint, error})` | Available label/input factory; no direct page-controller invocation. |
| Modal | `({title, body, footer, size, onClose})`; Escape close | Available factory; dashboard HTML modals have a separate controller. |
| EmptyState | `({title, subtitle, icon})` | Users/dashboard lists; empty DataTable composition. |
| DataTable | `({columns, rows, emptyMessage})` | Available factory; current HTML tables are not automatically instances of it. |

## Shared layout

`navbar.js` supplies navigation to dashboard, users, chat, profile and settings. `footer.js` supplies common footer/legal links to application and public pages. Loading the component library alone does not instantiate its catalogue.

Frontend helpers use English identifiers: `verifyAccess(requireAdmin)` and `globalLogout()` are defined in [auth_guard.js](../src/frontend/js/auth_guard.js). The shared file validator is exposed as `window.validateUploadFile` by `ui_components.js`; the dashboard also defines its own `validateUploadFile(file)`. Client checks complement server validation and do not replace backend authorization, MIME inspection or size limits.

The dashboard also contains directly authored HTML/JavaScript controls for intake, review, preview, export and confirmation dialogs. Extend these using the shared palette and components where appropriate.

## Composition example

```javascript
const button = UI.Button({
    label: 'Download',
    variant: 'primary',
    icon: 'copy',
    onClick: () => window.downloadAuthenticatedDocument(documentId, filename)
});
document.getElementById('actions').appendChild(button);
```

This illustrates integration in the dashboard, where `documentId` and `filename` come from the selected document. `window.downloadAuthenticatedDocument(docId, filename)` is defined in [dashboard.js](../src/frontend/js/dashboard.js); the `UI.Button` invocation above is illustrative rather than an existing page invocation.

## Interface checks

Verify keyboard/focus behavior, labels, contrast, responsive tables, loading/empty/error states, dialog Escape behavior and reduced-motion handling for the background video. Shared client validation currently uses 10 MiB while the backend template caps original uploads at 5 MiB; server validation is authoritative.

See [manual checks](testing/manual-checks.md) for responsive and component scenarios. Styles and component definitions alone do not establish full accessibility compliance.
