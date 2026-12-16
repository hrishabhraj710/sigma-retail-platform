from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.models.tenant import User

router = APIRouter(prefix="/integrations", tags=["Integrations (n8n Ready)"])


@router.get("/webhook-contracts")
def get_webhook_contracts(current_user: User = Depends(get_current_user)) -> dict:
    """Documents authenticated integration contracts for future n8n orchestration."""
    return {
        "tenant_id": str(current_user.tenant_id),
        "n8n_dependency": "optional",
        "contracts": [
            {
                "name": "scheduled_file_import",
                "method": "POST",
                "endpoint": "/api/v1/imports",
                "auth": "Bearer JWT",
                "notes": "n8n must authenticate and never bypass validation/confirm lifecycle.",
            },
            {
                "name": "daily_overview_digest",
                "method": "GET",
                "endpoint": "/api/v1/dashboard/overview",
                "auth": "Bearer JWT",
                "notes": "Read-only summary for scheduled notifications.",
            },
        ],
    }
