# AI CRM Module — Ayesha Hussain

## Overview

The AI CRM module provides customer management, sales-stage tracking, customer activities, and AI-powered customer insights.

## Implemented Features

- Customer creation, retrieval, editing, and search through the shared backend
- Lead-stage management
- Customer activity creation
- Customer activity history
- AI-generated customer summaries
- AI follow-up suggestions with priority classification
- Rule-based fallback when Gemini is unavailable

## Technology Stack

- Backend: FastAPI
- Database: PostgreSQL
- AI: Google Gemini
- Authentication: Bearer JWT
- Testing: FastAPI Swagger UI

## API Endpoints

### Customer Management

GET /api/v1/customers
POST /api/v1/customers
GET /api/v1/customers/{customer_id}
PATCH /api/v1/customers/{customer_id}
GET /api/v1/customers/{customer_id}/timeline

### CRM Activity Management

POST /api/v1/customers/{customer_id}/activities

### AI Customer Insights

POST /api/v1/customers/{customer_id}/insights

Requires an authenticated user and a customer UUID belonging to the user's company.

No request body is required.

Example response:

```json
{
  "success": true,
  "message": "Customer insights generated successfully",
  "data": {
    "summary": "Ali Khan from ABC Technologies is in the qualified sales stage and is interested in website development.",
    "suggested_action": "Send a proposal and schedule the requested follow-up call.",
    "priority": "high",
    "generated_by": "ai"
  }
}
```

## Environment Configuration

Required for Gemini generation:

- GEMINI_API_KEY
- GEMINI_MODEL=gemini-3.5-flash-lite

Never commit real credentials.

If Gemini fails, the endpoint returns rule-based insights and marks generated_by as "rules".

## Verified Local Tests

| Feature | HTTP Result |
| --- | --- |
| Authentication | 200 |
| Customer creation | 201 |
| CRM activity creation | 201 |
| Customer timeline | 200 |
| Gemini insights | 200, generated_by=ai |
| Customer stage update | 200 |

These results were verified manually using Swagger UI with fictional customer data.

Automated tests and hosted end-to-end integration are not claimed as completed.

## Integration Handoff

GitHub branch: feature/ayesha-ai-crm

Verified CRM backend commit: df1d774

The CRM frontend is being integrated by Saud. Hosted backend deployment is coordinated with Hadeed.

The frontend should use the authenticated user's token and a selected customer UUID to request and display AI insights.
