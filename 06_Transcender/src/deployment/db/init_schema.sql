

SELECT 'CREATE DATABASE litellm_db'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'litellm_db')\gexec

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TYPE user_role 					AS ENUM ('ADMIN', 'DOCUMENT_MANAGER', 'DOCUMENT_READER', 'USER');
CREATE TYPE challenge_purpose 			AS ENUM ('LOGIN', 'ENABLE_2FA', 'DISABLE_2FA', 'DELETE_ACCOUNT');

CREATE TYPE document_type 				AS ENUM ('INVOICE', 'DELIVERY_NOTE', 'UNKNOWN');
CREATE TYPE company_type 				AS ENUM ('SUPPLIER', 'SUBCONTRACTOR', 'CLIENT', 'OWN');
CREATE TYPE process_status 				AS ENUM ('PENDING', 'IN_PROGRESS', 'EXTRACTED', 'ERROR', 'COMPLETED');


CREATE TABLE users (
    user_id 		UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    email 			VARCHAR(255) NOT NULL UNIQUE,
    hashed_password VARCHAR(255) NOT NULL,
    full_name 		VARCHAR(255) NOT NULL,
    avatar_path 	VARCHAR(255),

    google_sub      VARCHAR(255) UNIQUE,
    two_factor_enabled  BOOLEAN NOT NULL DEFAULT FALSE,

    role 			user_role 	NOT NULL DEFAULT 'USER',
    is_active 		BOOLEAN 	NOT NULL DEFAULT TRUE,

    created_at 		TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at 		TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE registration_invitations (
    invitation_id 	UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    email 			VARCHAR(255) 	NOT NULL UNIQUE,
    code_hash 		VARCHAR(64) 	NOT NULL,

    expires_at 		TIMESTAMPTZ 	NOT NULL,
    attempts 		INTEGER 		NOT NULL DEFAULT 0 CHECK (attempts >= 0),
    consumed_at 	TIMESTAMPTZ,

    issued_at 		TIMESTAMPTZ 	NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE authentication_challenges (
    challenge_id	UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     	UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,

    code_hash   VARCHAR(64) NOT NULL,
    expires_at  TIMESTAMPTZ NOT NULL,
    attempts    INTEGER NOT NULL DEFAULT 0,
    consumed_at TIMESTAMPTZ,

    purpose 	challenge_purpose NOT NULL,

    created_at  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE documents (
    document_id 	UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    owner_id        UUID NULL,

    filename 		VARCHAR(255) NOT NULL,
    storage_path 	TEXT NOT NULL,	
    mime_type 		VARCHAR(100) NOT NULL,
    size_bytes 		BIGINT NOT NULL,
    hash_sha256 	CHAR(64) NOT NULL UNIQUE,

    document_type 	document_type NOT NULL 	DEFAULT 'UNKNOWN',
    status 			process_status NOT NULL DEFAULT 'PENDING',

    received_at 	TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at 		TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT fk_documents_owner FOREIGN KEY (owner_id) REFERENCES users(user_id) ON DELETE SET NULL
);

CREATE TABLE document_deletions (
    document_id UUID PRIMARY KEY,
    storage_path TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    notification_email VARCHAR(255),
    created_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT ck_document_deletions_attempts
        CHECK (attempts BETWEEN 0 AND 5)
);

CREATE TABLE companies (
    company_id 			UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_name 		VARCHAR(255) 	NOT NULL,
    commercial_name 	VARCHAR(255),
    cif 				VARCHAR(20) 	NOT NULL UNIQUE,
    type 				company_type 	NOT NULL 	DEFAULT 'SUPPLIER',
    created_at 			TIMESTAMPTZ 	NOT NULL 	DEFAULT CURRENT_TIMESTAMP,
    updated_at 			TIMESTAMPTZ 	NOT NULL 	DEFAULT CURRENT_TIMESTAMP
);


CREATE TABLE invoices (
    invoice_id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    document_id             UUID UNIQUE 	REFERENCES documents(document_id) ON DELETE CASCADE,
    emitter_id              UUID NOT NULL 	REFERENCES companies(company_id),
    receiver_id             UUID NOT NULL 	REFERENCES companies(company_id),

    invoice_number          VARCHAR(100) NOT NULL,
    description             VARCHAR(1000),

    invoice_date            DATE NOT NULL,
    operation_date          DATE,
    expiration_date         DATE,

    invoice_base_amount     DECIMAL(12,2) 	NOT NULL,
    vat_percentage          DECIMAL(5,2) 	NOT NULL,
    vat_amount              DECIMAL(12,2) 	NOT NULL,
    total                   DECIMAL(12,2) 	NOT NULL,

    purchase_order_reference VARCHAR(100),

    delivery_note_references VARCHAR(100)[] NOT NULL DEFAULT '{}',

    created_at              TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_invoice_emitter_number 				UNIQUE (emitter_id, invoice_number),
    CONSTRAINT invoices_number_check 					CHECK (btrim(invoice_number) <> ''),
    CONSTRAINT invoices_description_check 				CHECK (description IS NULL OR btrim(description) <> ''),
    CONSTRAINT invoices_purchase_order_reference_check 	CHECK (purchase_order_reference IS NULL OR btrim(purchase_order_reference) <> ''),
    CONSTRAINT invoices_base_amount_check 				CHECK (invoice_base_amount >= 0 AND invoice_base_amount <> 'NaN'::numeric),
    CONSTRAINT invoices_vat_percentage_check 			CHECK (vat_percentage BETWEEN 0 AND 100),
    CONSTRAINT invoices_vat_amount_check 				CHECK (vat_amount >= 0 AND vat_amount <> 'NaN'::numeric),
    CONSTRAINT invoices_total_check 					CHECK (total >= 0 AND total <> 'NaN'::numeric),
    CONSTRAINT invoices_delivery_note_references_check 	CHECK (array_position(delivery_note_references, NULL) IS NULL)
);


CREATE TABLE invoice_lines (
    line_id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    invoice_id              UUID NOT NULL REFERENCES invoices(invoice_id) ON DELETE CASCADE,

    line_number             INTEGER NOT NULL,
    description             VARCHAR(1000) NOT NULL,

    quantity                DECIMAL(12,4) NOT NULL,
    unit_price              DECIMAL(12,2) NOT NULL,
    discount_amount         DECIMAL(12,2),
    total                   DECIMAL(12,2) NOT NULL,

    CONSTRAINT uq_invoice_line_position 			UNIQUE (invoice_id, line_number),
    CONSTRAINT invoice_lines_position_check 		CHECK (line_number >= 1),
    CONSTRAINT invoice_lines_description_check 		CHECK (btrim(description) <> ''),
    CONSTRAINT invoice_lines_quantity_check 		CHECK (quantity > 0 AND quantity <> 'NaN'::numeric),
    CONSTRAINT invoice_lines_unit_price_check 		CHECK (unit_price >= 0 AND unit_price <> 'NaN'::numeric),    
    CONSTRAINT invoice_lines_discount_amount_check 	CHECK (discount_amount IS NULL OR (discount_amount >= 0 AND discount_amount <> 'NaN'::numeric)),
    CONSTRAINT invoice_lines_total_check 			CHECK (total >= 0 AND total <> 'NaN'::numeric)
);


CREATE TABLE delivery_notes (
    delivery_id                 UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    document_id                 UUID UNIQUE 	REFERENCES documents(document_id) ON DELETE CASCADE,
    supplier_id                 UUID NOT NULL 	REFERENCES companies(company_id),
    receiver_id                 UUID NOT NULL 	REFERENCES companies(company_id),

    delivery_reference_number   VARCHAR(100) 	NOT NULL,
    delivery_date               DATE 			NOT NULL,

    delivery_base_amount        DECIMAL(12,2) 	NOT NULL,
    vat_percentage              DECIMAL(5,2) 	NOT NULL,
    vat_amount                  DECIMAL(12,2) 	NOT NULL,
    total                       DECIMAL(12,2) 	NOT NULL,

    created_at                  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at                  TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,

    CONSTRAINT uq_delivery_supplier_reference 		UNIQUE (supplier_id, delivery_reference_number),
    CONSTRAINT delivery_notes_reference_check 		CHECK (btrim(delivery_reference_number) <> ''),
    CONSTRAINT delivery_notes_base_amount_check 	CHECK (delivery_base_amount >= 0 AND delivery_base_amount <> 'NaN'::numeric),
    CONSTRAINT delivery_notes_vat_percentage_check 	CHECK (vat_percentage BETWEEN 0 AND 100),
    CONSTRAINT delivery_notes_vat_amount_check 		CHECK (vat_amount >= 0 AND vat_amount <> 'NaN'::numeric),
    CONSTRAINT delivery_notes_total_check 			CHECK (total >= 0 AND total <> 'NaN'::numeric)
);


-- INDEX ----------------------------------------

CREATE INDEX idx_authentication_challenges_user_id ON authentication_challenges(user_id);

CREATE INDEX ix_documents_owner_id ON documents(owner_id);

CREATE INDEX idx_invoices_emitter_date ON invoices(emitter_id, invoice_date);
CREATE INDEX idx_delivery_notes_supplier_date ON delivery_notes(supplier_id, delivery_date);



