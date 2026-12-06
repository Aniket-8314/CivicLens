from fastapi import FastAPI,Response,status,HTTPException,Depends,APIRouter
from typing import List,Optional
from sqlalchemy.orm import Session
from database import get_db
import schemas
import auth
import models
from dotenv import load_dotenv
import os

load_dotenv()

ADMIN_KEY = os.getenv("ADMIN_KEY")
FIELD_WORKER_KEY = os.getenv("FIELD_WORKER_KEY") or ADMIN_KEY
router = APIRouter(
    prefix='/users',
    tags=['users']
)

@router.post('/register',response_model=schemas.UserResponse,status_code=status.HTTP_201_CREATED)
def register_user(user:schemas.UserCreate, db:Session = Depends(get_db)):
    existing_user = db.query(models.User).filter(models.User.email == user.email).first()
    if existing_user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail="Email Already Registered")
    

    is_auth_user = False
    assigned_role = "citizen"
    if user.authority_secret:
        requested_role = (user.role or "authority").strip().lower()
        if requested_role not in ("authority", "field_worker", "admin"):
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid staff role")

        if requested_role == "field_worker":
            if not FIELD_WORKER_KEY or user.authority_secret != FIELD_WORKER_KEY:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid field worker access code")
            assigned_role = "field_worker"
            is_auth_user = False
        else:
            if not ADMIN_KEY or user.authority_secret != ADMIN_KEY:
                raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid authority secret code")
            assigned_role = requested_role
            is_auth_user = True
        
    hashed_password = auth.get_password_hash(user.password)

    new_user = models.User(
        email=user.email,
        hashed_password=hashed_password,
        full_name =user.full_name,
        is_authority=is_auth_user,
        role=assigned_role,
    )

    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return new_user

@router.post('/login')
def login_user(user_credentials:schemas.UserLogin,db:Session=Depends(get_db)):
    user = db.query(models.User).filter(models.User.email == user_credentials.email).first()

    if not user or not auth.verify_password(user_credentials.password,user.hashed_password):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail='Invalid credentials')
    
    access_token = auth.create_access_token(
        data={
            "sub": str(user.id),
            "is_authority": user.is_authority,
            "role": user.role,
        }
    )

    return {"access_token":access_token,"token_type":"bearer"}

@router.get("/me")
def get_me(current_user=Depends(auth.get_current_user), db: Session = Depends(get_db)):
    user = db.query(models.User).filter(models.User.id == int(current_user["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {"user": schemas.UserResponse.model_validate(user)}


@router.patch("/me/preferences", response_model=schemas.UserResponse)
def update_preferences(
    prefs: schemas.UserPreferencesUpdate,
    current_user=Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    user = db.query(models.User).filter(models.User.id == int(current_user["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    user.telegram_chat_id = prefs.telegram_chat_id.strip() if prefs.telegram_chat_id else None
    db.commit()
    db.refresh(user)
    return user


@router.get("/field-workers", response_model=List[schemas.UserResponse])
def list_field_workers(
    current_user=Depends(auth.get_current_user),
    db: Session = Depends(get_db),
):
    if not current_user.get("is_authority"):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Authority access required")
    return (
        db.query(models.User)
        .filter(models.User.role.in_(["field_worker", "authority", "admin"]))
        .order_by(models.User.full_name.asc())
        .all()
    )