from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import create_access_token, hash_password, verify_password
from app.models.tenant import Outlet, Tenant, User
from app.schemas.auth import (
    AuthResponse,
    SignInRequest,
    SignUpRequest,
    TenantOut,
    UserOut,
)
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def sign_up(payload: SignUpRequest, db: Session = Depends(get_db)) -> AuthResponse:
    existing = db.query(User).filter(User.email == payload.email.lower()).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )

    tenant = Tenant(
        business_name=payload.business_name.strip(),
        business_type=payload.business_type.strip(),
    )
    db.add(tenant)
    db.flush()

    user = User(
        tenant_id=tenant.id,
        name=payload.owner_name.strip(),
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
        role="owner",
        is_active=True,
    )
    db.add(user)
    db.flush()

    if payload.initial_outlet_name and payload.initial_outlet_code:
        outlet = Outlet(
            tenant_id=tenant.id,
            outlet_name=payload.initial_outlet_name.strip(),
            outlet_code=payload.initial_outlet_code.strip().upper(),
            city=payload.initial_outlet_city.strip() if payload.initial_outlet_city else None,
            status="active",
        )
        db.add(outlet)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            user_id=user.id,
            action="outlet.created",
            entity_type="outlet",
            entity_id=str(outlet.id),
            metadata={"outlet_code": outlet.outlet_code},
        )

    record_audit_event(
        db,
        tenant_id=tenant.id,
        user_id=user.id,
        action="tenant.created",
        entity_type="tenant",
        entity_id=str(tenant.id),
        metadata={"business_name": tenant.business_name},
    )
    db.commit()
    db.refresh(tenant)
    db.refresh(user)

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=user.role,
        token_version=user.token_version,
    )
    return AuthResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        tenant=TenantOut.model_validate(tenant),
    )


@router.post("/signin", response_model=AuthResponse)
def sign_in(payload: SignInRequest, db: Session = Depends(get_db)) -> AuthResponse:
    user = (
        db.query(User)
        .filter(User.email == payload.email.lower().strip(), User.is_active.is_(True))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    tenant = db.query(Tenant).filter(Tenant.id == user.tenant_id).first()
    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Workspace not found for user.",
        )

    record_audit_event(
        db,
        tenant_id=tenant.id,
        user_id=user.id,
        action="auth.signin",
        entity_type="user",
        entity_id=str(user.id),
    )
    db.commit()

    token = create_access_token(
        subject=str(user.id),
        tenant_id=str(tenant.id),
        role=user.role,
        token_version=user.token_version,
    )
    return AuthResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        tenant=TenantOut.model_validate(tenant),
    )


@router.post("/signout", status_code=status.HTTP_200_OK)
def sign_out(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    current_user.token_version += 1
    record_audit_event(
        db,
        tenant_id=current_user.tenant_id,
        user_id=current_user.id,
        action="auth.signout",
        entity_type="user",
        entity_id=str(current_user.id),
    )
    db.commit()
    return {"message": "Signed out successfully."}


@router.get("/me", response_model=dict)
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    tenant = db.query(Tenant).filter(Tenant.id == current_user.tenant_id).first()
    return {
        "user": UserOut.model_validate(current_user),
        "tenant": TenantOut.model_validate(tenant),
    }
