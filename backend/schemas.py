from pydantic import BaseModel, EmailStr, ConfigDict
from typing import Optional, List
from datetime import datetime

from models import IssueCategory, IssueStatus

class UserBase(BaseModel):
    email:EmailStr
    full_name:str

class UserCreate(UserBase):
    authority_secret:Optional[str]=None
    password:str

class UserLogin(BaseModel):
    email:EmailStr
    password:str

class UserResponse(UserBase):
    id:int
    is_authority:bool
    created_at:datetime

    model_config = ConfigDict(from_attributes=True)

class IssueStatusUpdate(BaseModel):
    status : IssueStatus
class IssueBase(BaseModel):
    title:str
    description:str
    category:IssueCategory
    latitude:float
    longitude:float
    landmark: Optional[str] = None
 
    image_url: Optional[str] = None

class IssueCreate(IssueBase):
    pass

class IssueResponse(IssueBase):
    id:int
    status:IssueStatus
    upvote_count:int
    has_upvoted: bool = False
    reporter_id:int
    created_at:datetime
    updated_at:datetime

    model_config = ConfigDict(from_attributes=True)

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