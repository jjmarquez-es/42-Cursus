"""Build the application OpenAPI schema and document public API requirements."""

from typing import Any

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from services.core.config import settings


def build_openapi_schema(app: FastAPI) -> dict[str, Any]:
    """Document public API authentication, shared limits, and error responses."""

	### Check whether the documentation has already been generated
    if app.openapi_schema is not None:
        return app.openapi_schema

	### FastAPI builds the initial schema for the entire application
    schema = get_openapi(
        title           = app.title,
        version         = app.version,
        openapi_version = app.openapi_version,
        description     = app.description,
        routes          = app.routes,
    )

    max_requests    = settings.PUBLIC_API_RATE_LIMIT_REQUESTS
    window_seconds  = settings.PUBLIC_API_RATE_LIMIT_SECONDS

    public_description = (
        "### Public API access\n\n"
        "Both credentials are required:\n"
        "- `X-API-Key`: the integration API key.\n"
        "- `Authorization: Bearer <JWT>`: a valid token for an active user.\n\n"
        "### Shared request limit\n\n"
        f"Up to **{max_requests} requests per {window_seconds} seconds** using a sliding window.\n"
        "The quota is shared across all public invoice and delivery note operations using the configured API key.\n"
        "Missing or invalid API keys do not consume quota. Requests admitted by the limiter consume quota even if JWT, permission, or input validation subsequently fails. Requests rejected with `429` do not consume additional quota.\n"
        "A `429` response includes `Retry-After`, expressed in seconds.\n"
        "The counter is process-local, resets when the backend process restarts, and assumes a single serving process.\n"
        "The application routes without `/public` retain their existing JWT authentication and do not consume this quota."
    )

	### Prepare the format and the error descriptions
    error_schema = {
        "type": 		"object",
        "properties": 	{"detail": {"type": "string"}},
        "required": 	["detail"],
    }

    error_descriptions = {
        "400": "Invalid search options, such as a start date later than the end date.",
        "401": "Missing or invalid API key, or missing or invalid user credentials.",
        "403": "The authenticated user has insufficient permissions.",
        "404": "The requested resource or a required related resource was not found.",
        "409": "Duplicate reference, concurrent modification, or related data conflict.",
        "429": "The shared request limit for the configured API key was exceeded.",
        "500": "An unexpected server error prevented the operation.",
    }

    for path, operations in schema.get("paths", {}).items():

        if not path.startswith("/api/public/"):
            continue

		# Iterate through the methods of each selected route
        for method, operation in operations.items():
            if method not in {"get", "post", "put", "delete"}:
                continue

            # Both credentials must satisfy the same security requirement.
            operation["security"] = [{"PublicAPIKey": [], "OAuth2PasswordBearer": []}]

			# Add access conditions and roles
            allowed_roles = "ADMIN, DOCUMENT_MANAGER, DOCUMENT_READER" if method == "get" else "ADMIN, DOCUMENT_MANAGER"

            original_description 	= operation.get("description", "").strip()
            operation["description"] = (
                f"{original_description}\n\n"
                f"{public_description}\n\n"
                f"### Allowed roles\n\n{allowed_roles}."
            ).strip()

			### Select which errors to document for each operation
            
            error_codes = ["401", "403", "429", "500"]
			# distinguish between a list and an individual resource -> invoices/{invoice_id} → individual resource
            is_collection = "{" not in path
            if method == "get" and is_collection:
                error_codes.append("400")
            if method in {"post", "put", "delete"} or not is_collection:
                error_codes.append("404")
            if method in {"post", "put", "delete"}:
                error_codes.append("409")

			### Incorporate the responses without replacing the existing ones.
            
            responses = operation.setdefault("responses", {})

            for code in error_codes:
                response 		= responses.setdefault(code, {"description": error_descriptions[code]})
                content 		= response.setdefault("content", {})
                json_content 	= content.setdefault("application/json", {})
                json_content.setdefault("schema", error_schema)

			### Add useful examples and headings
            
            responses["401"].setdefault("headers", {})["WWW-Authenticate"] = {
                "description": "Authentication challenge for the failed credential.",
                "schema": { "type": "string", "enum": ["APIKey", "Bearer"]}}

            responses["401"]["content"]["application/json"]["examples"] = {
                "invalid_api_key": {"summary": "Missing or invalid integration API key.",
                    				"value": {"detail": "Invalid or missing API key."}},
                "invalid_jwt": {"summary": "Invalid or expired user token.",
                    			"value": {"detail": "The credentials could not be validated."}}}

            responses["403"]["content"]["application/json"]["example"] = { "detail": "Insufficient permissions." }

            responses["429"].setdefault("headers", {})["Retry-After"] = {
                "description": "Seconds to wait before retrying.",
                "schema": { "type": "integer",
                    		"minimum": 1,
                    		"example": 12}}

            responses["429"]["content"]["application/json"]["example"] = { "detail": "Public API request limit exceeded." }

    app.openapi_schema = schema
    return schema