import uuid
from datetime import date, datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AttendanceSessionCreate(BaseModel):
    course_offering_id: uuid.UUID
    session_date: date
    topic: Optional[str] = Field(None, max_length=200)


class AttendanceMarkItem(BaseModel):
    student_id: uuid.UUID
    status: str = Field(..., pattern=r"^(PRESENT|ABSENT|LATE|EXCUSED)$")
    remarks: Optional[str] = None


class AttendanceBatchMarkRequest(BaseModel):
    records: List[AttendanceMarkItem] = Field(..., min_length=1)


class AttendanceRecordResponse(BaseModel):
    id: uuid.UUID
    session_id: uuid.UUID
    student_id: uuid.UUID
    status: str
    remarks: Optional[str] = None
    model_config = ConfigDict(from_attributes=True)


class AttendanceSessionResponse(BaseModel):
    id: uuid.UUID
    course_offering_id: uuid.UUID
    department_id: uuid.UUID
    conducted_by_id: Optional[uuid.UUID] = None
    session_date: date
    topic: Optional[str] = None
    status: str
    verified_by_id: Optional[uuid.UUID] = None
    verified_at: Optional[datetime] = None
    records: List[AttendanceRecordResponse] = Field(default_factory=list)
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class StudentAttendanceSummaryResponse(BaseModel):
    student_id: uuid.UUID
    course_offering_id: Optional[uuid.UUID] = None
    total_sessions: int
    attended_sessions: int
    attendance_percentage: float
    is_eligible_75: bool


class BiometricPunchItem(BaseModel):
    device_code: str = Field(..., min_length=2, max_length=60)
    biometric_identifier: str = Field(..., min_length=2, max_length=80)
    punch_type: str = Field(default="IN", pattern=r"^(IN|OUT)$")
    punched_at: datetime
    idempotency_key: str = Field(..., min_length=3, max_length=150)


class BiometricSyncBatchRequest(BaseModel):
    punches: List[BiometricPunchItem] = Field(..., min_length=1, max_length=500)


class BiometricPunchLogResponse(BaseModel):
    id: uuid.UUID
    device_code: str
    biometric_identifier: str
    punch_type: str
    punched_at: datetime
    matched_user_id: Optional[uuid.UUID] = None
    matched_staff_id: Optional[uuid.UUID] = None
    matched_student_id: Optional[uuid.UUID] = None
    sync_status: str
    idempotency_key: str
    model_config = ConfigDict(from_attributes=True)


class BiometricSyncSummaryResponse(BaseModel):
    total_received: int
    ingested_count: int
    duplicates_skipped: int
    matched_count: int
    unmatched_count: int
