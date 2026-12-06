from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Optional, List
from datetime import datetime

from models import IssueCategory, IssueStatus

class UserBase(BaseModel):
    email:EmailStr
    full_name:str

class UserCreate(UserBase):
    authority_secret:Optional[str]=None
    role: Optional[str] = None
    password:str

class UserLogin(BaseModel):
    email:EmailStr
    password:str

class UserResponse(UserBase):
    id:int
    is_authority:bool
    role: str = "citizen"
    telegram_chat_id: Optional[str] = None
    created_at:datetime

    model_config = ConfigDict(from_attributes=True)


class UserPreferencesUpdate(BaseModel):
    telegram_chat_id: Optional[str] = None

class IssueStatusUpdate(BaseModel):
    status: IssueStatus
    note: Optional[str] = None
    proof_image_url: Optional[str] = None


class IssueActionNote(BaseModel):
    note: Optional[str] = None


class IssueAssignRequest(BaseModel):
    assigned_to_id: Optional[int] = None
    assigned_worker_ids: Optional[List[int]] = None
    supervising_authority_id: Optional[int] = None


class AssignedWorkerInfo(BaseModel):
    id: int
    full_name: str
    role: str = "field_worker"
class IssueBase(BaseModel):
    title:str
    description:str
    category:IssueCategory
    latitude:float
    longitude:float
    landmark: Optional[str] = None
    severity: int = 3
    location_context: str = "General"
    reporter_contact: Optional[str] = None

    image_url: Optional[str] = None

class IssueCreate(IssueBase):
    pass

class IssueResponse(IssueBase):
    id:int
    status:IssueStatus
    proof_image_url: Optional[str] = None
    resolution_note: Optional[str] = None
    priority_score: float = 0.0
    upvote_count:int
    has_upvoted: bool = False
    sla_due_at: Optional[datetime] = None
    is_overdue: bool = False
    is_escalated: bool = False
    assigned_to_id: Optional[int] = None
    assigned_to_name: Optional[str] = None
    supervising_authority_id: Optional[int] = None
    supervising_authority_name: Optional[str] = None
    assigned_workers: List[AssignedWorkerInfo] = []
    is_anonymous: bool = False
    reporter_id: Optional[int] = None
    created_at:datetime
    updated_at:datetime

    model_config = ConfigDict(from_attributes=True)


class IssueAnalyzeResponse(BaseModel):
    category: IssueCategory
    severity: int
    suggested_title: str
    reasoning: str
    ai_provider: str


class TimelineEventResponse(BaseModel):
    id: int
    issue_id: int
    actor_id: Optional[int] = None
    actor_name: str
    old_status: Optional[str] = None
    new_status: str
    note: Optional[str] = None
    proof_image_url: Optional[str] = None
    created_at: datetime


class CommentCreate(BaseModel):
    content: str


class CommentResponse(BaseModel):
    id: int
    issue_id: int
    author_id: int
    author_name: str
    author_is_authority: bool
    content: str
    created_at: datetime

class DuplicateCheckRequest(BaseModel):
    title: str
    description: str
    category: IssueCategory
    latitude: float
    longitude: float
    radius_meters: float = 250.0

class DuplicateCandidate(BaseModel):
    issue: IssueResponse
    distance_meters: float
    similarity_score: float

class DuplicateCheckResponse(BaseModel):
    duplicates: List[DuplicateCandidate]

class Token(BaseModel):
    access_token:str
    token_type:str

class TokenData(BaseModel):
    id: Optional[int] = None