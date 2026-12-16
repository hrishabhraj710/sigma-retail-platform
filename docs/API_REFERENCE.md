# SIGMA — API Reference (`/api/v1`)

Interactive OpenAPI docs are served at `/docs` when FastAPI is running.

- **Health:** `GET /health`
- **Auth:** `POST /api/v1/auth/signup`, `POST /api/v1/auth/signin`, `POST /api/v1/auth/signout`, `GET /api/v1/auth/me`
- **Tenants:** `GET /api/v1/tenants/current`, `PATCH /api/v1/tenants/current`, `GET/POST /api/v1/tenants/users`
- **Outlets:** `GET/POST /api/v1/outlets`, `GET/PATCH /api/v1/outlets/{outlet_id}`
- **Products:** `GET/POST /api/v1/products`, `GET /api/v1/products/categories`, `GET /api/v1/products/{product_id}`
- **Imports:** `GET/POST /api/v1/imports`, `GET /api/v1/imports/{id}`, `GET /api/v1/imports/{id}/preview`, `POST /api/v1/imports/{id}/validate`, `POST /api/v1/imports/{id}/confirm`, `GET /api/v1/imports/{id}/errors?format=json|csv`
- **Dashboard & Data:** `GET /api/v1/dashboard/overview`, `GET /api/v1/inventory`, `GET /api/v1/sales`
- **Integrations (n8n ready):** `GET /api/v1/integrations/webhook-contracts`
