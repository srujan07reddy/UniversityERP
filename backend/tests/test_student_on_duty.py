import uuid
from datetime import date
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from pydantic import ValidationError

from app.core.exceptions import AuthorizationException, BadRequestException, ConflictException, NotFoundException
from app.domains.on_duty_proof import MAX_ON_DUTY_PROOF_SIZE, read_on_duty_proof
from app.domains.students.on_duty_models import ClassCoordinatorAssignment
from app.domains.students.on_duty_schemas import (
    ClassSectionCreate,
    ClassSectionUpdate,
    StudentOnDutyDecision,
    StudentOnDutyRequestCreate,
)
from app.domains.students.on_duty_service import StudentOnDutyService
from app.platform.access_control.scope_filter import ScopeQueryFilter
from starlette.datastructures import UploadFile


class ScalarResult:
    def __init__(self, value):
        self.value = value

    def scalar_one_or_none(self):
        return self.value

    def scalar_one(self):
        return self.value


class FirstResult:
    def __init__(self, value):
        self.value = value

    def first(self):
        return self.value


class RowsResult:
    def __init__(self, values):
        self.values = values

    def scalars(self):
        return self

    def all(self):
        return self.values


def _service_with_request(request, *query_results):
    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                ScalarResult(request),
                *(result if hasattr(result, "scalar_one_or_none") else ScalarResult(result) for result in query_results),
            ]
        ),
        flush=AsyncMock(),
    )
    service = StudentOnDutyService(session)
    service._active_role_codes = AsyncMock()
    service.audit.record = AsyncMock()
    service._to_request_response = lambda item: item
    return service


def test_student_on_duty_request_validates_dates_and_other_details():
    with pytest.raises(ValidationError, match="end_date must be on or after start_date"):
        StudentOnDutyRequestCreate(
            start_date=date(2026, 8, 12),
            end_date=date(2026, 8, 11),
            reason="University event",
        )

    with pytest.raises(ValidationError, match="details when choosing Other"):
        StudentOnDutyRequestCreate(
            start_date=date(2026, 8, 11),
            end_date=date(2026, 8, 12),
            reason="   ",
            od_reason_other=True,
        )

    request = StudentOnDutyRequestCreate(
        start_date=date(2026, 8, 11),
        end_date=date(2026, 8, 12),
        reason=" ",
        od_reason_id=uuid.uuid4(),
    )
    assert request.reason == " "


@pytest.mark.asyncio
async def test_on_duty_proof_requires_supported_content_and_enforces_one_mb_limit():
    valid_upload = UploadFile(filename="event.pdf", file=BytesIO(b"%PDF-1.7\nproof"))
    proof = await read_on_duty_proof(valid_upload)
    assert proof.content_type == "application/pdf"
    assert proof.file_name == "event.pdf"

    exact_limit_upload = UploadFile(
        filename="exact-limit.pdf",
        file=BytesIO(b"%PDF-" + b"x" * (MAX_ON_DUTY_PROOF_SIZE - 5)),
    )
    exact_limit_proof = await read_on_duty_proof(exact_limit_upload)
    assert exact_limit_proof.size_bytes == MAX_ON_DUTY_PROOF_SIZE

    jpeg_upload = UploadFile(filename="event.jpeg", file=BytesIO(b"\xff\xd8\xffimage"))
    jpeg_proof = await read_on_duty_proof(jpeg_upload)
    assert jpeg_proof.content_type == "image/jpeg"

    unsupported_upload = UploadFile(filename="event.pdf", file=BytesIO(b"not a PDF"))
    with pytest.raises(BadRequestException, match="must be a PDF or a supported image"):
        await read_on_duty_proof(unsupported_upload)

    oversized_upload = UploadFile(
        filename="event.pdf",
        file=BytesIO(b"%PDF-" + b"x" * MAX_ON_DUTY_PROOF_SIZE),
    )
    with pytest.raises(BadRequestException, match="1 MB or smaller"):
        await read_on_duty_proof(oversized_upload)


def test_class_section_requires_a_non_blank_name():
    with pytest.raises(ValidationError, match="section_name cannot be blank"):
        ClassSectionCreate(batch_id=uuid.uuid4(), section_name="   ")


def test_class_section_update_requires_a_change_and_normalizes_name():
    with pytest.raises(ValidationError, match="Provide a class name or capacity"):
        ClassSectionUpdate()

    update = ClassSectionUpdate(section_name="  2nd Year A  ", capacity=60)
    assert update.section_name == "2nd Year A"


@pytest.mark.asyncio
async def test_batch_promotion_advances_one_semester_and_audits_each_student():
    actor_id = uuid.uuid4()
    department = SimpleNamespace(id=uuid.uuid4())
    batch = SimpleNamespace(
        id=uuid.uuid4(),
        batch_name="CSE 2026-2030",
        academic_year_id=uuid.uuid4(),
        current_semester_number=1,
    )
    program = SimpleNamespace(total_semesters=8)
    student = SimpleNamespace(
        id=uuid.uuid4(),
        current_semester=1,
        student_status="ACTIVE",
    )
    session = SimpleNamespace(
        execute=AsyncMock(side_effect=[
            FirstResult((batch, program, department)),
            RowsResult([student]),
        ]),
        add=Mock(),
        flush=AsyncMock(),
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()
    service.get_coordinator_directory = AsyncMock(return_value=object())

    await service.promote_batch_semester(
        batch_id=batch.id,
        actor_id=actor_id,
        scope_filter=ScopeQueryFilter(
            user_id=actor_id,
            permission_code="academic:coordinator:manage",
            is_unrestricted=True,
        ),
    )

    assert batch.current_semester_number == 2
    assert student.current_semester == 2
    event = session.add.call_args.args[0]
    assert event.event_type == "SEMESTER_PROMOTION"
    assert event.metadata_json["previous_semester"] == 1
    assert event.metadata_json["new_semester"] == 2
    service.audit.record.assert_awaited_once()


@pytest.mark.asyncio
async def test_batch_promotion_moves_academic_year_after_second_semester():
    actor_id = uuid.uuid4()
    department = SimpleNamespace(id=uuid.uuid4())
    current_year = SimpleNamespace(
        id=uuid.uuid4(),
        university_id=uuid.uuid4(),
        start_date=date(2026, 8, 1),
        end_date=date(2027, 7, 31),
    )
    next_year = SimpleNamespace(id=uuid.uuid4())
    batch = SimpleNamespace(
        id=uuid.uuid4(),
        batch_name="CSE 2026-2030",
        academic_year_id=current_year.id,
        current_semester_number=2,
    )
    program = SimpleNamespace(total_semesters=8)
    student = SimpleNamespace(
        id=uuid.uuid4(),
        current_semester=2,
        student_status="ACTIVE",
    )
    section = SimpleNamespace(academic_year_id=current_year.id)
    session = SimpleNamespace(
        execute=AsyncMock(side_effect=[
            FirstResult((batch, program, department)),
            ScalarResult(next_year),
            RowsResult([student]),
            RowsResult([section]),
        ]),
        get=AsyncMock(return_value=current_year),
        add=Mock(),
        flush=AsyncMock(),
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()
    service.get_coordinator_directory = AsyncMock(return_value=object())

    await service.promote_batch_semester(
        batch_id=batch.id,
        actor_id=actor_id,
        scope_filter=ScopeQueryFilter(
            user_id=actor_id,
            permission_code="academic:coordinator:manage",
            is_unrestricted=True,
        ),
    )

    assert batch.current_semester_number == 3
    assert batch.academic_year_id == next_year.id
    assert section.academic_year_id == next_year.id
    assert student.current_semester == 3


@pytest.mark.asyncio
async def test_class_coordinator_approval_advances_request_to_hod():
    actor_id = uuid.uuid4()
    request = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        current_stage="CLASS_COORDINATOR",
        section_id=uuid.uuid4(),
        department_id=uuid.uuid4(),
        school_id=uuid.uuid4(),
        actions=[],
    )
    service = _service_with_request(request, uuid.uuid4())
    service._active_role_codes.return_value = {"FACULTY"}

    updated = await service.decide(
        request.id,
        StudentOnDutyDecision(decision="APPROVED"),
        actor_id=actor_id,
        scope_filter=ScopeQueryFilter(
            user_id=actor_id,
            permission_code="student:od:decide",
            allowed_unit_ids={request.department_id},
        ),
    )

    assert updated is request
    assert request.status == "PENDING"
    assert request.current_stage == "HOD"
    assert request.actions[0].stage == "CLASS_COORDINATOR"


@pytest.mark.asyncio
async def test_hod_can_forward_request_to_dean_or_approve_finally():
    actor_id = uuid.uuid4()
    department_id = uuid.uuid4()
    school_id = uuid.uuid4()
    scope = ScopeQueryFilter(
        user_id=actor_id,
        permission_code="student:od:decide",
        allowed_unit_ids={department_id},
    )

    forwarded_request = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        current_stage="HOD",
        section_id=uuid.uuid4(),
        department_id=department_id,
        school_id=school_id,
        actions=[],
    )
    forward_service = _service_with_request(forwarded_request)
    forward_service._active_role_codes.return_value = {"HOD"}
    await forward_service.decide(
        forwarded_request.id,
        StudentOnDutyDecision(decision="FORWARD_TO_DEAN"),
        actor_id=actor_id,
        scope_filter=scope,
    )
    assert forwarded_request.status == "PENDING"
    assert forwarded_request.current_stage == "DEAN"

    approved_request = SimpleNamespace(
        id=uuid.uuid4(),
        status="PENDING",
        current_stage="HOD",
        section_id=uuid.uuid4(),
        department_id=department_id,
        school_id=school_id,
        actions=[],
    )
    approve_service = _service_with_request(approved_request)
    approve_service._active_role_codes.return_value = {"HOD"}
    await approve_service.decide(
        approved_request.id,
        StudentOnDutyDecision(decision="APPROVED"),
        actor_id=actor_id,
        scope_filter=scope,
    )
    assert approved_request.status == "APPROVED"
    assert approved_request.current_stage is None


def test_hod_scope_is_enforced_for_student_on_duty_decisions():
    actor_id = uuid.uuid4()
    with pytest.raises(AuthorizationException, match="outside your authorized academic scope"):
        StudentOnDutyService._assert_scope(
            uuid.uuid4(),
            ScopeQueryFilter(
                user_id=actor_id,
                permission_code="student:od:decide",
                allowed_unit_ids={uuid.uuid4()},
            ),
        )


def test_class_scope_accepts_department_or_parent_school():
    department_id = uuid.uuid4()
    school_id = uuid.uuid4()
    service = StudentOnDutyService(SimpleNamespace())

    service._assert_org_unit_scope(
        SimpleNamespace(id=department_id, parent_unit_id=school_id),
        ScopeQueryFilter(
            user_id=uuid.uuid4(),
            permission_code="academic:coordinator:manage",
            allowed_unit_ids={school_id},
        ),
        "outside scope",
    )

    with pytest.raises(AuthorizationException, match="outside scope"):
        service._assert_org_unit_scope(
            SimpleNamespace(id=department_id, parent_unit_id=school_id),
            ScopeQueryFilter(
                user_id=uuid.uuid4(),
                permission_code="academic:coordinator:manage",
                allowed_unit_ids={uuid.uuid4()},
            ),
            "outside scope",
        )


@pytest.mark.asyncio
async def test_class_coordinator_cannot_be_assigned_to_a_second_class():
    section_id = uuid.uuid4()
    staff_id = uuid.uuid4()
    department_id = uuid.uuid4()
    school_id = uuid.uuid4()
    section = SimpleNamespace(id=section_id, section_name="A")
    department = SimpleNamespace(
            id=department_id,
            parent_unit_id=school_id,
            unit_type="DEPARTMENT",
    )
    staff = SimpleNamespace(
        id=staff_id,
        staff_id="EMP001",
        user_id=uuid.uuid4(),
        school_id=school_id,
        department_id=department_id,
    )
    assignment = ClassCoordinatorAssignment(
        section_id=uuid.uuid4(),
        staff_id=staff_id,
    )
    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                FirstResult((section, SimpleNamespace(), department)),
                ScalarResult(staff),
                ScalarResult(assignment),
            ]
        ),
        flush=AsyncMock(),
        add=AsyncMock(),
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()

    with pytest.raises(ConflictException, match="already assigned to another class"):
        await service.assign_class_coordinator(
            section_id=section_id,
            staff_id=staff_id,
            actor_id=uuid.uuid4(),
            scope_filter=ScopeQueryFilter(
                user_id=uuid.uuid4(),
                permission_code="academic:coordinator:manage",
                allowed_unit_ids={school_id},
            ),
        )


@pytest.mark.asyncio
async def test_class_roster_contains_only_students_from_the_coordinators_assignment():
    section_id = uuid.uuid4()
    staff = SimpleNamespace(
        id=uuid.uuid4(),
        staff_id="EMP001",
        first_name="Casey",
        middle_name=None,
        last_name="Faculty",
    )
    section = SimpleNamespace(id=section_id, section_name="A", capacity=60)
    batch = SimpleNamespace(id=uuid.uuid4(), batch_name="2026")
    program = SimpleNamespace(program_name="B.Tech CSE")
    department = SimpleNamespace(id=uuid.uuid4(), name="Engineering")
    student = SimpleNamespace(
        id=uuid.uuid4(),
        admission_number="ADM001",
        register_number="REG001",
        roll_number="01",
        first_name="Student",
        middle_name=None,
        last_name="One",
        current_semester=1,
        student_status="ACTIVE",
    )
    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                FirstResult((section, batch, program, department, staff)),
                ScalarResult(1),
                RowsResult([student]),
            ]
        )
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()

    roster = await service.get_my_class_roster(
        user_id=uuid.uuid4(),
        page=1,
        page_size=50,
    )

    assert roster.section.section_id == section_id
    assert roster.total == 1
    assert roster.students[0].student_id == student.id
    assert roster.students[0].admission_number == "ADM001"
    service.audit.record.assert_awaited_once()


@pytest.mark.asyncio
async def test_coordinator_cannot_open_student_dossier_outside_assigned_class():
    section = SimpleNamespace(id=uuid.uuid4(), section_name="A")
    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                FirstResult(
                    (
                        section,
                        SimpleNamespace(),
                        SimpleNamespace(),
                        SimpleNamespace(id=uuid.uuid4()),
                        SimpleNamespace(),
                    )
                ),
                ScalarResult(None),
            ]
        )
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()

    with pytest.raises(NotFoundException, match="not found in your assigned class"):
        await service.get_my_class_student_detail(
            student_id=uuid.uuid4(),
            user_id=uuid.uuid4(),
        )

    service.audit.record.assert_not_awaited()


@pytest.mark.asyncio
async def test_coordinator_can_open_dossier_for_student_in_assigned_class():
    section = SimpleNamespace(id=uuid.uuid4(), section_name="A")
    student = SimpleNamespace(id=uuid.uuid4(), section_id=section.id)
    session = SimpleNamespace(
        execute=AsyncMock(
            side_effect=[
                FirstResult(
                    (
                        section,
                        SimpleNamespace(),
                        SimpleNamespace(),
                        SimpleNamespace(id=uuid.uuid4()),
                        SimpleNamespace(),
                    )
                ),
                ScalarResult(student),
            ]
        )
    )
    service = StudentOnDutyService(session)
    service.audit.record = AsyncMock()

    dossier = await service.get_my_class_student_detail(
        student_id=student.id,
        user_id=uuid.uuid4(),
    )

    assert dossier is student
    service.audit.record.assert_awaited_once()
