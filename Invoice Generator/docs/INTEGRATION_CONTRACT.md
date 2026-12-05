# AI Employee OS — Invoice Generator Integration Contract

This module is designed to work **independently** with the normalized SQLite/PostgreSQL schema (`customers`, `products`, `invoices`, `invoice_items`, `payment_records`, `activity_logs`) and integrate cleanly with other AI Employee OS modules:

## 1. AI CRM Integration (Ayesha Hussain)
- **Read Customers**: `GET /api/customers?search=...`
- **Sync / Upsert CRM Customer**: `POST /api/customers` with `external_customer_id` matching the shared CRM customer ID.
- **Customer Billing History**: Each `CustomerOut` returns `invoice_count` and `total_billed`, and `GET /api/invoices?search=<external_customer_id>` retrieves all invoices for that customer.

## 2. AI Reporting Integration (Fazeela Manzoor)
- **KPI Summary Endpoint**: `GET /api/analytics/summary`
  - Returns `total_invoices`, `total_billed`, `total_collected`, `total_outstanding`, `collection_rate`, `paid_count`, `pending_count`, `overdue_count`, `overdue_amount`, `recurring_count`, and `recent_activity`.

## 3. Workflow Automation & Finance Assistant
- **Payment Recording**: `POST /api/invoices/{id}/payments`
  - Automatically updates `amount_paid` and `status` (`Unpaid` -> `Partially Paid` -> `Paid`).
  - When `status` becomes `Paid`, logs `WORKFLOW_TRIGGERED` in `activity_logs` so Receipt Generation, CRM Sync, and Thank-You Email workflows can subscribe.
- **Due Date Reminders**: `GET /api/invoices/reminders/due`
  - Returns overdue and soon-due invoices with ready-to-send Email/WhatsApp message templates.
