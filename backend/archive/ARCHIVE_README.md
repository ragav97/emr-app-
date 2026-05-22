# SQL Schema Archive

## Purpose

This folder contains archived SQL schemas and reference designs that have been **superseded by a pure MongoDB NoSQL architecture**.

## Files

### `01_billing_schema.sql`

**Status**: Archived (May 11, 2026)  
**Reason**: Replaced by MongoDB-only billing collections in `backend/billing.py`

#### SQL → MongoDB Migration Map

| SQL Table | MongoDB Collection | Notes |
|-----------|-------------------|-------|
| `chart_of_accounts` | `chart_of_accounts` | Immutable ledger entries |
| `journal_entries` | `journal_entries` | Transaction records |
| `journal_lines` | `journal_lines` | Individual line items |
| `fee_schedules` | `fee_schedules` | Payer-specific pricing |
| `service_master` | `service_master` | Service catalog |
| `fee_schedule_rates` | `fee_schedule_rates` | Rate configuration |
| `charge_items` | `billing_charges` | Clinical charges (renamed for clarity) |
| `package_master` | `package_master` | Package definitions |
| `package_inclusions` | `package_inclusions` | Bundled services |
| `package_exclusions` | `package_exclusions` | Service exclusions |
| `package_revenue_apportionment` | `package_revenue_apportionment` | Revenue split logic |
| `patient_active_packages` | `billing_packages` | Active package applications |

## When to Use This Archive

### Do NOT Use:
- For current development (use MongoDB routes in `backend/billing.py`)
- For running the application (MongoDB is the production store)

### Consider Using:
- **Future PostgreSQL migration**: If your hospital mandates relational DB compliance (e.g., audit trails to PostgreSQL)
- **Disaster recovery**: As a blueprint for restoring from SQL backups
- **Compliance audit**: To show auditors the enterprise-grade schema design (demonstrates sophistication even if not active)
- **Hybrid architecture**: If you decide to replicate billing to SQL for specialized reporting

## Current Architecture

**Backend**: FastAPI (Python)  
**Database**: MongoDB (async Motor client)  
**Billing routes**: `/api/billing/packages/apply`, `/api/billing/charges`, etc.  
**Audit trail**: Immutable `audit_logs` collection with cryptographic hash chaining  

All financial transactions flow through:
1. Pydantic-validated request models
2. MongoDB document insertion
3. Audit log creation with user ID and client fingerprint
4. No SQL engine required

## Next Steps If Reverting to SQL

1. Set up PostgreSQL or MySQL instance
2. Import this schema file: `psql -U postgres -d your_db -f 01_billing_schema.sql`
3. Update `backend/server.py` to use SQLAlchemy async engine instead of Motor
4. Rewrite `backend/billing.py` to use SQLAlchemy ORM
5. Update `.env` to include `DATABASE_URL` or `POSTGRES_URL`

---

**Archive Date**: May 11, 2026  
**Decision**: Pivoted to MongoDB for schema flexibility and faster billing iteration  
**Status**: Keep indefinitely as reference design
