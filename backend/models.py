# import uuid
import enum
from sqlalchemy import Column, Integer, String,Float, Text, ForeignKey,Boolean,DateTime,Enum as SQLEnum
# from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from database import Base

class User(Base):
    __tablename__="users"
    
    id=Column(Integer,primary_key=True,index=True)
    email=Column(String,unique=True,index=True,nullable=False)
    hashed_password=Column(String,nullable=False)
    full_name=Column(String,nullable=False)
    is_authority=Column(Boolean,default=False,nullable=False)
    role=Column(String,default="citizen",nullable=False)
    telegram_chat_id=Column(String,nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    
    issues = relationship("Issue", back_populates="reporter", foreign_keys="Issue.reporter_id") 

class IssueCategory(str, enum.Enum):
    ROAD="Road"
    WATER="Water"
    ELECTRICITY="Electricity"
    SANITATION="Sanitation"
    
class IssueStatus(str, enum.Enum):
    REPORTED = "Reported"
    ACKNOWLEDGED = "Acknowledged"
    IN_PROGRESS = "In Progress"
    RESOLVED = "Resolved"
    REOPENED = "Reopened"
    WITHDRAWN = "Withdrawn"

    
class Issue(Base):
    __tablename__ = "issues"
    
    id = Column(Integer,primary_key=True,index=True)
    title = Column(String,nullable=False)
    description = Column(Text,nullable=False)
    
    status = Column(SQLEnum(IssueStatus), default=IssueStatus.REPORTED,nullable=False)
    category=Column(SQLEnum(IssueCategory),nullable=False)
    
    latitude=Column(Float,nullable=False)
    longitude=Column(Float,nullable=False)
    landmark = Column(String, nullable=True)
    
    image_url = Column(String, nullable=True)
    proof_image_url = Column(String, nullable=True)
    resolution_note = Column(Text, nullable=True)
    severity = Column(Integer, default=3, nullable=False)
    location_context = Column(String, default="General", nullable=False)
    priority_score = Column(Float, default=0.0, nullable=False)
    upvote_count = Column(Integer, default=0, nullable=False)
    sla_due_at = Column(DateTime(timezone=True), nullable=True)
    is_escalated = Column(Boolean, default=False, nullable=False)
    assigned_to_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    supervising_authority_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    is_anonymous = Column(Boolean, default=False, nullable=False)
    reporter_contact = Column(String, nullable=True)
    embedding_json = Column(Text, nullable=True)

    reporter_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)
    
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    
    reporter = relationship("User", back_populates="issues", foreign_keys=[reporter_id])
    assigned_to = relationship("User", foreign_keys=[assigned_to_id])
    supervising_authority = relationship("User", foreign_keys=[supervising_authority_id])
    worker_assignments = relationship("IssueAssignment", back_populates="issue", cascade="all, delete-orphan")
    timeline_events = relationship("IssueTimelineEvent", back_populates="issue", cascade="all, delete-orphan")
    comments = relationship("Comment", back_populates="issue", cascade="all, delete-orphan")
     
class Upvote(Base):
    __tablename__ = "upvotes"
    
    
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    issue_id = Column(Integer, ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True)


class RateLimit(Base):
    __tablename__ = "rate_limits"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, index=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)


class IssueTimelineEvent(Base):
    __tablename__ = "issue_timeline_events"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    old_status = Column(String, nullable=True)
    new_status = Column(String, nullable=False)
    note = Column(Text, nullable=True)
    proof_image_url = Column(String, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    issue = relationship("Issue", back_populates="timeline_events")
    actor = relationship("User")


class Comment(Base):
    __tablename__ = "comments"

    id = Column(Integer, primary_key=True, index=True)
    issue_id = Column(Integer, ForeignKey("issues.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    issue = relationship("Issue", back_populates="comments")
    author = relationship("User")


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    actor_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    action = Column(String, nullable=False)
    target_type = Column(String, nullable=False)
    target_id = Column(Integer, nullable=False)
    details = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class IssueAssignment(Base):
    __tablename__ = "issue_assignments"

    issue_id = Column(Integer, ForeignKey("issues.id", ondelete="CASCADE"), primary_key=True)
    worker_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    assigned_at = Column(DateTime(timezone=True), server_default=func.now())

    issue = relationship("Issue", back_populates="worker_assignments")
    worker = relationship("User")
    