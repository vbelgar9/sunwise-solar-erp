-- Sunwise Solar Philippines ERP
-- SQLite schema for a single-warehouse, quantity-based inventory system.
-- Stock rule:
--   available_stock = physical_stock - reserved_stock
-- Allocation reserves stock only. Purchase confirmation and OR generation
-- create physical stock movements; stock changes must be transactional.

PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;

BEGIN TRANSACTION;

-- ---------------------------------------------------------------------------
-- Security and access control
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS roles (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE,
    description     TEXT,
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS permissions (
    id              INTEGER PRIMARY KEY,
    code            TEXT NOT NULL UNIQUE,
    description     TEXT
);

CREATE TABLE IF NOT EXISTS role_permissions (
    role_id         INTEGER NOT NULL,
    permission_id   INTEGER NOT NULL,
    PRIMARY KEY (role_id, permission_id),
    FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE,
    FOREIGN KEY (permission_id) REFERENCES permissions(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS users (
    id                  INTEGER PRIMARY KEY,
    username            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash       TEXT NOT NULL,
    full_name           TEXT NOT NULL,
    email               TEXT UNIQUE COLLATE NOCASE,
    role_id             INTEGER NOT NULL,
    is_active           INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    must_change_password INTEGER NOT NULL DEFAULT 1 CHECK (must_change_password IN (0, 1)),
    last_login_at       TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (role_id) REFERENCES roles(id)
);

CREATE TABLE IF NOT EXISTS login_history (
    id              INTEGER PRIMARY KEY,
    user_id         INTEGER,
    username        TEXT NOT NULL,
    login_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    success         INTEGER NOT NULL CHECK (success IN (0, 1)),
    failure_reason  TEXT,
    machine_name    TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- ---------------------------------------------------------------------------
-- Inventory and supplier master data
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS item_categories (
    id              INTEGER PRIMARY KEY,
    name            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    description     TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1))
);

CREATE TABLE IF NOT EXISTS inventory_items (
    id              INTEGER PRIMARY KEY,
    item_code       TEXT NOT NULL UNIQUE COLLATE NOCASE,
    item_name       TEXT NOT NULL,
    description     TEXT,
    category_id     INTEGER,
    unit_of_measure TEXT NOT NULL DEFAULT 'PCS',
    physical_stock  INTEGER NOT NULL DEFAULT 0 CHECK (physical_stock >= 0),
    reserved_stock  INTEGER NOT NULL DEFAULT 0 CHECK (reserved_stock >= 0),
    available_stock INTEGER GENERATED ALWAYS AS (physical_stock - reserved_stock) STORED,
    reorder_level   INTEGER NOT NULL DEFAULT 0 CHECK (reorder_level >= 0),
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (reserved_stock <= physical_stock),
    FOREIGN KEY (category_id) REFERENCES item_categories(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS suppliers (
    id              INTEGER PRIMARY KEY,
    supplier_code   TEXT NOT NULL UNIQUE COLLATE NOCASE,
    supplier_name   TEXT NOT NULL,
    contact_person  TEXT,
    phone           TEXT,
    email           TEXT COLLATE NOCASE,
    address         TEXT,
    tax_id          TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS stock_movements (
    id                      INTEGER PRIMARY KEY,
    item_id                 INTEGER NOT NULL,
    movement_type           TEXT NOT NULL CHECK (movement_type IN (
        'PURCHASE_CONFIRMATION', 'OR_DEDUCTION', 'ALLOCATION_RESERVE',
        'ALLOCATION_RELEASE', 'MANUAL_ADJUSTMENT', 'CANCELLATION_REVERSAL'
    )),
    quantity                INTEGER NOT NULL CHECK (quantity > 0),
    physical_quantity_delta INTEGER NOT NULL DEFAULT 0,
    reserved_quantity_delta INTEGER NOT NULL DEFAULT 0,
    physical_before         INTEGER NOT NULL CHECK (physical_before >= 0),
    physical_after          INTEGER NOT NULL CHECK (physical_after >= 0),
    reserved_before         INTEGER NOT NULL CHECK (reserved_before >= 0),
    reserved_after          INTEGER NOT NULL CHECK (reserved_after >= 0),
    reference_type          TEXT,
    reference_id            INTEGER,
    idempotency_key         TEXT NOT NULL UNIQUE,
    remarks                 TEXT,
    created_by              INTEGER NOT NULL,
    created_at              TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (physical_after >= reserved_after),
    CHECK (physical_quantity_delta <> 0 OR reserved_quantity_delta <> 0),
    FOREIGN KEY (item_id) REFERENCES inventory_items(id),
    FOREIGN KEY (created_by) REFERENCES users(id)
);

-- ---------------------------------------------------------------------------
-- Purchase orders
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS purchase_requests (
    id                  INTEGER PRIMARY KEY,
    request_number      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    status              TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'SUBMITTED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED',
        'CONVERTED_TO_PO', 'CANCELLED'
    )),
    requested_by        INTEGER NOT NULL,
    approved_by         INTEGER,
    approved_at         TEXT,
    notes               TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (requested_by) REFERENCES users(id),
    FOREIGN KEY (approved_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS purchase_request_items (
    id                  INTEGER PRIMARY KEY,
    purchase_request_id INTEGER NOT NULL,
    item_id             INTEGER NOT NULL,
    requested_quantity  INTEGER NOT NULL CHECK (requested_quantity > 0),
    estimated_unit_cost NUMERIC NOT NULL DEFAULT 0 CHECK (estimated_unit_cost >= 0),
    UNIQUE (purchase_request_id, item_id),
    FOREIGN KEY (purchase_request_id) REFERENCES purchase_requests(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES inventory_items(id)
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    id                  INTEGER PRIMARY KEY,
    po_number           TEXT NOT NULL UNIQUE COLLATE NOCASE,
    purchase_request_id INTEGER,
    supplier_id         INTEGER NOT NULL,
    status              TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'SUBMITTED', 'PENDING_APPROVAL', 'APPROVED', 'REJECTED',
        'CONFIRMED', 'CANCELLED'
    )),
    order_date          TEXT NOT NULL DEFAULT (date('now')),
    expected_delivery_date TEXT,
    confirmed_at        TEXT,
    notes               TEXT,
    total_amount        NUMERIC NOT NULL DEFAULT 0 CHECK (total_amount >= 0),
    created_by          INTEGER NOT NULL,
    approved_by         INTEGER,
    confirmed_by        INTEGER,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (supplier_id) REFERENCES suppliers(id),
    FOREIGN KEY (purchase_request_id) REFERENCES purchase_requests(id),
    FOREIGN KEY (created_by) REFERENCES users(id),
    FOREIGN KEY (approved_by) REFERENCES users(id),
    FOREIGN KEY (confirmed_by) REFERENCES users(id),
    CHECK (expected_delivery_date IS NULL OR expected_delivery_date >= order_date)
);

CREATE TABLE IF NOT EXISTS purchase_order_items (
    id                  INTEGER PRIMARY KEY,
    purchase_order_id   INTEGER NOT NULL,
    item_id             INTEGER NOT NULL,
    ordered_quantity    INTEGER NOT NULL CHECK (ordered_quantity > 0),
    received_quantity   INTEGER NOT NULL DEFAULT 0 CHECK (
        received_quantity >= 0 AND received_quantity <= ordered_quantity
    ),
    unit_cost           NUMERIC NOT NULL DEFAULT 0 CHECK (unit_cost >= 0),
    line_total          NUMERIC GENERATED ALWAYS AS (ordered_quantity * unit_cost) STORED,
    UNIQUE (purchase_order_id, item_id),
    FOREIGN KEY (purchase_order_id) REFERENCES purchase_orders(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES inventory_items(id)
);

-- ---------------------------------------------------------------------------
-- Projects, allocations, quotations and official receipts
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS projects (
    id                      INTEGER PRIMARY KEY,
    project_code            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    project_name            TEXT NOT NULL,
    customer_name           TEXT NOT NULL,
    customer_contact        TEXT,
    site_address            TEXT,
    status                  TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'ACTIVE', 'INSTALLATION_SCHEDULED', 'COMPLETED', 'CANCELLED'
    )),
    start_date              TEXT,
    target_completion_date  TEXT,
    notes                   TEXT,
    created_by              INTEGER NOT NULL,
    created_at              TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at              TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (created_by) REFERENCES users(id),
    CHECK (target_completion_date IS NULL OR start_date IS NULL OR target_completion_date >= start_date)
);

CREATE TABLE IF NOT EXISTS project_material_allocations (
    id                  INTEGER PRIMARY KEY,
    allocation_number   TEXT NOT NULL UNIQUE COLLATE NOCASE,
    project_id          INTEGER NOT NULL,
    status              TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN (
        'DRAFT', 'SUBMITTED', 'PENDING_APPROVAL', 'APPROVED', 'QUOTATION_ISSUED',
        'OR_PENDING', 'OR_GENERATED', 'FULFILLED', 'CANCELLED'
    )),
    allocation_date     TEXT NOT NULL DEFAULT (date('now')),
    approved_at         TEXT,
    or_generated_at     TEXT,
    notes               TEXT,
    created_by          INTEGER NOT NULL,
    approved_by         INTEGER,
    or_generated_by     INTEGER,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (created_by) REFERENCES users(id),
    FOREIGN KEY (approved_by) REFERENCES users(id),
    FOREIGN KEY (or_generated_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS project_material_allocation_items (
    id                  INTEGER PRIMARY KEY,
    allocation_id       INTEGER NOT NULL,
    item_id             INTEGER NOT NULL,
    requested_quantity  INTEGER NOT NULL CHECK (requested_quantity > 0),
      unit_price          NUMERIC NOT NULL DEFAULT 0 CHECK (unit_price >= 0),
    reserved_quantity   INTEGER NOT NULL DEFAULT 0 CHECK (reserved_quantity >= 0),
    issued_quantity     INTEGER NOT NULL DEFAULT 0 CHECK (issued_quantity >= 0),
    UNIQUE (allocation_id, item_id),
    CHECK (reserved_quantity <= requested_quantity),
    CHECK (issued_quantity <= reserved_quantity),
    FOREIGN KEY (allocation_id) REFERENCES project_material_allocations(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES inventory_items(id)
);

CREATE TABLE IF NOT EXISTS quotations_receipts (
    id                  INTEGER PRIMARY KEY,
    project_id          INTEGER NOT NULL,
    allocation_id       INTEGER NOT NULL,
    document_type       TEXT NOT NULL CHECK (document_type IN ('QUOTATION', 'OR')),
    document_number      TEXT NOT NULL COLLATE NOCASE,
    document_date        TEXT NOT NULL DEFAULT (date('now')),
    status              TEXT NOT NULL DEFAULT 'ISSUED' CHECK (status IN (
        'DRAFT', 'ISSUED', 'CANCELLED'
    )),
    amount              NUMERIC NOT NULL DEFAULT 0 CHECK (amount >= 0),
    generated_by        INTEGER NOT NULL,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (document_type, document_number),
    UNIQUE (document_type, allocation_id),
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (allocation_id) REFERENCES project_material_allocations(id),
    FOREIGN KEY (generated_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS stock_out_requests (
    id                  INTEGER PRIMARY KEY,
    request_number      TEXT NOT NULL UNIQUE COLLATE NOCASE,
    status              TEXT NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (status IN (
        'PENDING_APPROVAL', 'APPROVED', 'REJECTED', 'CANCELLED', 'ISSUED'
    )),
    requested_by        INTEGER NOT NULL,
    approved_by         INTEGER,
    approved_at         TEXT,
    notes               TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (requested_by) REFERENCES users(id),
    FOREIGN KEY (approved_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS stock_out_request_items (
    id                  INTEGER PRIMARY KEY,
    request_id          INTEGER NOT NULL,
    item_id             INTEGER NOT NULL,
    requested_quantity  INTEGER NOT NULL CHECK (requested_quantity > 0),
    reserved_quantity   INTEGER NOT NULL DEFAULT 0 CHECK (reserved_quantity >= 0),
    issued_quantity     INTEGER NOT NULL DEFAULT 0 CHECK (issued_quantity >= 0),
    UNIQUE (request_id, item_id),
    CHECK (reserved_quantity <= requested_quantity),
    CHECK (issued_quantity <= reserved_quantity),
    FOREIGN KEY (request_id) REFERENCES stock_out_requests(id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES inventory_items(id)
);

-- ---------------------------------------------------------------------------
-- Approvals, scheduling, notifications and audit trail
-- ---------------------------------------------------------------------------

CREATE TABLE IF NOT EXISTS approvals (
    id                  INTEGER PRIMARY KEY,
    request_type        TEXT NOT NULL CHECK (request_type IN ('PURCHASE_ORDER', 'MATERIAL_ALLOCATION')),
    reference_id        INTEGER NOT NULL,
    status              TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN (
        'PENDING', 'APPROVED', 'REJECTED', 'RETURNED', 'CANCELLED'
    )),
    requested_by        INTEGER NOT NULL,
    requested_at        TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    decided_by          INTEGER,
    decided_at          TEXT,
    decision_remarks    TEXT,
    FOREIGN KEY (requested_by) REFERENCES users(id),
    FOREIGN KEY (decided_by) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS installation_schedules (
    id                  INTEGER PRIMARY KEY,
    project_id          INTEGER NOT NULL,
    scheduled_date      TEXT NOT NULL,
    start_time          TEXT,
    end_time            TEXT,
    crew_name           TEXT,
    status              TEXT NOT NULL DEFAULT 'SCHEDULED' CHECK (status IN (
        'SCHEDULED', 'IN_PROGRESS', 'COMPLETED', 'CANCELLED', 'RESCHEDULED'
    )),
    remarks             TEXT,
    created_by          INTEGER NOT NULL,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (project_id) REFERENCES projects(id),
    FOREIGN KEY (created_by) REFERENCES users(id),
    CHECK (end_time IS NULL OR start_time IS NULL OR end_time > start_time)
);

CREATE TABLE IF NOT EXISTS notifications (
    id                  INTEGER PRIMARY KEY,
    user_id             INTEGER NOT NULL,
    notification_type   TEXT NOT NULL,
    title               TEXT NOT NULL,
    message             TEXT NOT NULL,
    reference_type      TEXT,
    reference_id        INTEGER,
    is_read             INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    read_at             TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id                  INTEGER PRIMARY KEY,
    user_id             INTEGER,
    action              TEXT NOT NULL,
    entity_type         TEXT NOT NULL,
    entity_id           INTEGER,
    old_values          TEXT,
    new_values          TEXT,
    ip_or_machine       TEXT,
    created_at          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

-- ---------------------------------------------------------------------------
-- Indexes
-- ---------------------------------------------------------------------------

CREATE INDEX IF NOT EXISTS idx_users_role ON users(role_id);
CREATE INDEX IF NOT EXISTS idx_login_history_user_date ON login_history(user_id, login_at DESC);
CREATE INDEX IF NOT EXISTS idx_inventory_items_category ON inventory_items(category_id);
CREATE INDEX IF NOT EXISTS idx_inventory_items_low_stock ON inventory_items(physical_stock, reorder_level);
CREATE INDEX IF NOT EXISTS idx_stock_movements_item_date ON stock_movements(item_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_stock_movements_reference ON stock_movements(reference_type, reference_id);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_supplier_status ON purchase_orders(supplier_id, status);
CREATE INDEX IF NOT EXISTS idx_purchase_orders_status_date ON purchase_orders(status, order_date DESC);
CREATE INDEX IF NOT EXISTS idx_purchase_order_items_item ON purchase_order_items(item_id);
CREATE INDEX IF NOT EXISTS idx_purchase_requests_status_date ON purchase_requests(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_purchase_requests_user ON purchase_requests(requested_by, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_purchase_request_items_item ON purchase_request_items(item_id);
CREATE INDEX IF NOT EXISTS idx_projects_status ON projects(status);
CREATE INDEX IF NOT EXISTS idx_allocations_project_status ON project_material_allocations(project_id, status);
CREATE INDEX IF NOT EXISTS idx_allocation_items_item ON project_material_allocation_items(item_id);
  CREATE INDEX IF NOT EXISTS idx_allocation_items_allocation ON project_material_allocation_items(allocation_id);
CREATE INDEX IF NOT EXISTS idx_quotations_receipts_project ON quotations_receipts(project_id, document_type);
  CREATE INDEX IF NOT EXISTS idx_quotations_receipts_allocation ON quotations_receipts(allocation_id, document_type);
CREATE INDEX IF NOT EXISTS idx_stock_out_requests_status ON stock_out_requests(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_stock_out_requests_user ON stock_out_requests(requested_by, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_stock_out_request_items_item ON stock_out_request_items(item_id);
CREATE INDEX IF NOT EXISTS idx_approvals_status_date ON approvals(status, requested_at DESC);
CREATE INDEX IF NOT EXISTS idx_approvals_reference ON approvals(request_type, reference_id);
CREATE INDEX IF NOT EXISTS idx_installation_schedules_date_status ON installation_schedules(scheduled_date, status);
CREATE INDEX IF NOT EXISTS idx_notifications_unread ON notifications(user_id, is_read, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON audit_logs(entity_type, entity_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user_date ON audit_logs(user_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- Seed data
-- ---------------------------------------------------------------------------

INSERT OR IGNORE INTO roles (id, name, description) VALUES
    (1, 'SUPER_ADMIN', 'Full system access, approvals, backup and restore'),
    (2, 'INVENTORY_STAFF', 'Inventory, supplier, purchase order and allocation operations');

INSERT OR IGNORE INTO permissions (code, description) VALUES
    ('DASHBOARD_VIEW', 'View dashboard'),
    ('INVENTORY_MANAGE', 'Create and maintain inventory items'),
    ('INVENTORY_ADJUST', 'Perform authorized stock adjustments'),
    ('SUPPLIERS_MANAGE', 'Create and maintain suppliers'),
    ('PURCHASE_ORDERS_CREATE', 'Create and submit purchase orders'),
    ('PURCHASE_ORDERS_APPROVE', 'Approve purchase orders'),
    ('PURCHASE_ORDERS_CONFIRM', 'Confirm purchases and receive stock'),
    ('PROJECTS_MANAGE', 'Create and maintain projects'),
    ('ALLOCATIONS_CREATE', 'Create and submit material allocations'),
    ('ALLOCATIONS_APPROVE', 'Approve material allocations'),
    ('QUOTATIONS_CREATE', 'Create quotations'),
    ('OR_GENERATE', 'Generate official receipts and issue stock'),
    ('SCHEDULING_MANAGE', 'Manage installation schedules'),
    ('REPORTS_VIEW', 'View and export reports'),
    ('AUDIT_VIEW', 'View audit trail'),
    ('BACKUP_RESTORE', 'Backup and restore the database'),
    ('USERS_MANAGE', 'Manage users and roles');

INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
SELECT 1, id FROM permissions;

INSERT OR IGNORE INTO role_permissions (role_id, permission_id)
SELECT 2, id FROM permissions
WHERE code IN (
    'DASHBOARD_VIEW', 'INVENTORY_MANAGE', 'SUPPLIERS_MANAGE',
    'PURCHASE_ORDERS_CREATE', 'PROJECTS_MANAGE', 'ALLOCATIONS_CREATE',
    'SCHEDULING_MANAGE', 'REPORTS_VIEW'
);

-- Default development/admin credential. The value stored here is a bcrypt
-- hash; the plain-text password is never stored in the database.
INSERT OR IGNORE INTO users (
    id, username, password_hash, full_name, email, role_id, must_change_password
) VALUES (
    1, 'superadmin', '$2b$12$BcSNjUzR1FB28HF2qQYitusLKVuc/EpG95/ESYglY9UbCjF9TGq66',
    'Sunwise Super Administrator', 'admin@sunwisesolar.com', 1, 0
);

INSERT OR IGNORE INTO item_categories (id, name, description) VALUES
    (1, 'SOLAR PANELS', 'PV modules and related panel products'),
    (2, 'INVERTERS', 'Grid-tie, hybrid and off-grid inverters'),
    (3, 'BATTERIES', 'Energy storage batteries'),
    (4, 'CABLES AND WIRES', 'AC, DC and grounding conductors'),
    (5, 'CONNECTORS AND MOUNTING', 'Connectors, clamps and mounting hardware'),
    (6, 'ELECTRICAL PROTECTION', 'ATS, MCCB, panel boards and protection devices'),
    (7, 'CONDUITS AND ACCESSORIES', 'Flexible pipes and conduit accessories');

INSERT OR IGNORE INTO inventory_items
    (item_code, item_name, description, category_id, unit_of_measure, reorder_level)
VALUES
    ('SP-001', 'SOLAR PANEL', 'Photovoltaic solar panel', 1, 'PCS', 10),
    ('INV-001', 'INVERTER', 'Solar inverter', 2, 'PCS', 3),
    ('BAT-001', 'DYNESS BATTERY', 'DYNESS energy storage battery', 3, 'PCS', 3),
    ('WIRE-THHN', 'THHN WIRE', 'THHN electrical wire', 4, 'M', 500),
    ('WIRE-PV', 'PV WIRE', 'Photovoltaic cable', 4, 'M', 500),
    ('CON-MC4', 'MC4 CONNECTOR', 'MC4 solar cable connector pair', 5, 'PAIR', 20),
    ('MNT-LFOOT', 'L-FOOT', 'Solar mounting L-foot', 5, 'PCS', 50),
    ('MNT-END', 'END CLAMP', 'Solar panel end clamp', 5, 'PCS', 50),
    ('MNT-MID', 'MID CLAMP', 'Solar panel mid clamp', 5, 'PCS', 50),
    ('ELEC-ATS', 'ATS', 'Automatic transfer switch', 6, 'PCS', 2),
    ('ELEC-MCCB', 'MCCB', 'Molded case circuit breaker', 6, 'PCS', 5),
    ('ELEC-PANEL', 'PANEL BOARD', 'Electrical panel board', 6, 'PCS', 3),
    ('CON-FLEX', 'FLEXIBLE PIPE', 'Flexible electrical conduit pipe', 7, 'M', 100),
    ('MNT-RAIL', 'MOUNTING RAIL', 'Solar panel mounting rail', 5, 'M', 50),
    ('MNT-BOLT', 'ROOFING SCREW', 'Solar mounting roofing screw', 5, 'PCS', 100),
    ('ELEC-GND', 'GROUNDING WIRE', 'Grounding conductor', 4, 'M', 100),
    ('ELEC-BREAKER', 'DC BREAKER', 'DC circuit breaker', 6, 'PCS', 5),
    ('ELEC-SPD', 'SURGE PROTECTION DEVICE', 'PV surge protection device', 6, 'PCS', 3);

COMMIT;
