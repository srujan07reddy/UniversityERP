import uuid
from datetime import datetime, timezone
from typing import List, Optional, Set, Tuple

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import defer, selectinload

from app.core.exceptions import AuthorizationException, ConflictException, NotFoundException
from app.domains.on_duty_proof import OnDutyProof
from app.domains.on_duty_reasons import OnDutyReasonService
from app.domains.staff.models import Staff
from app.domains.students.models import Student, StudentLifecycleEvent
from app.domains.students.on_duty_models import (
    ClassCoordinatorAssignment,
    StudentOnDutyAction,
    StudentOnDutyRequest,
)
from app.domains.students.on_duty_schemas import (
    ClassCoordinatorDirectoryResponse,
    ClassCoordinatorBatchResponse,
    ClassCoordinatorCandidateResponse,
    ClassCoordinatorRosterResponse,
    ClassCoordinatorRosterStudentResponse,
    ClassCoordinatorSectionResponse,
    ClassSectionCreate,
    ClassSectionUpdate,
    StudentOnDutyActionResponse,
    StudentOnDutyDecision,
    StudentOnDutyRequestCreate,
    StudentOnDutyRequestResponse,
)
from app.platform.access_control.models import Role, UserRoleAssignment
from app.platform.access_control.scope_filter import ScopeQueryFilter
from app.platform.audit.schemas import AuditLogCreate
from app.platform.audit.services import AuditService
from app.platform.organization.models import (
    AcademicBatch,
    AcademicYear,
    AcademicProgram,
    OrganizationalUnit,
    Section,
)


class StudentOnDutyService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.audit = AuditService(session)

    async def _active_role_codes(self, user_id: uuid.UUID) -> Set[str]:
        now = datetime.now(timezone.utc)
        assignments = (
            await self.session.execute(
                select(UserRoleAssignment)
                .options(selectinload(UserRoleAssignment.role))
                .where(
                    UserRoleAssignment.user_id == user_id,
                    UserRoleAssignment.status == "ACTIVE",
                    UserRoleAssignment.valid_from <= now,
                    or_(
                        UserRoleAssignment.valid_to.is_(None),
                        UserRoleAssignment.valid_to >= now,
                    ),
                )
            )
        ).scalars().all()
        return {
            assignment.role.code
            for assignment in assignments
            if assignment.role and assignment.role.status == "ACTIVE"
        }

    async def _get_student_for_user(self, user_id: uuid.UUID) -> Student:
        student = (
            await self.session.execute(
                select(Student).where(Student.user_id == user_id)
            )
        ).scalar_one_or_none()
        if not student:
            raise NotFoundException("No student record is associated with the authenticated account")
        return student

    async def _section_context(
        self,
        section_id: uuid.UUID,
    ) -> Tuple[Section, AcademicProgram, OrganizationalUnit, Optional[uuid.UUID]]:
        row = (
            await self.session.execute(
                select(Section, AcademicProgram, OrganizationalUnit)
                .join(AcademicProgram, AcademicProgram.id == Section.program_id)
                .join(
                    OrganizationalUnit,
                    OrganizationalUnit.id == AcademicProgram.department_id,
                )
                .where(Section.id == section_id)
                .with_for_update(of=Section)
            )
        ).first()
        if not row:
            raise NotFoundException("Class section was not found")
        section, program, department = row
        school_id = department.id if department.unit_type == "SCHOOL" else department.parent_unit_id
        return section, program, department, school_id

    @staticmethod
    def _to_request_response(request: StudentOnDutyRequest) -> StudentOnDutyRequestResponse:
        student = request.student
        return StudentOnDutyRequestResponse(
            id=request.id,
            student_id=request.student_id,
            admission_number=student.admission_number,
            student_name=" ".join(
                part for part in (student.first_name, student.middle_name, student.last_name) if part
            ),
            section_id=request.section_id,
            section_name=request.section.section_name,
            department_id=request.department_id,
            school_id=request.school_id,
            start_date=request.start_date,
            end_date=request.end_date,
            reason=request.reason,
            od_reason_label=request.od_reason.label if request.od_reason else ("Other" if request.od_reason_other else None),
            od_reason_other=request.od_reason_other,
            proof_file_name=request.proof_file_name,
            proof_content_type=request.proof_content_type,
            proof_size_bytes=request.proof_size_bytes,
            status=request.status,
            current_stage=request.current_stage,
            actions=[
                StudentOnDutyActionResponse(
                    stage=action.stage,
                    decision=action.decision,
                    remarks=action.remarks,
                    created_at=action.created_at,
                )
                for action in request.actions
            ],
            created_at=request.created_at,
            updated_at=request.updated_at,
        )

    def _request_query(self, *, include_proof: bool = False):
        stmt = select(StudentOnDutyRequest).options(
            selectinload(StudentOnDutyRequest.student),
            selectinload(StudentOnDutyRequest.section),
            selectinload(StudentOnDutyRequest.od_reason),
            selectinload(StudentOnDutyRequest.actions),
        )
        if not include_proof:
            stmt = stmt.options(defer(StudentOnDutyRequest.proof_data))
        return stmt

    async def submit(
        self,
        data: StudentOnDutyRequestCreate,
        *,
        user_id: uuid.UUID,
        proof: OnDutyProof,
    ) -> StudentOnDutyRequestResponse:
        student = await self._get_student_for_user(user_id)
        if not student.section_id:
            raise ConflictException("Your student account is not assigned to a class section.")
        if student.student_status not in {"ACTIVE", "ADMITTED"}:
            raise ConflictException("Only currently enrolled students can submit an On Duty request.")

        section, program, department, school_id = await self._section_context(student.section_id)
        if program.id != student.program_id:
            raise ConflictException("Your section does not belong to your current program.")
        if section.status.lower() != "active":
            raise ConflictException("Your class section is not active.")
        assignment = (
            await self.session.execute(
                select(ClassCoordinatorAssignment.id).where(
                    ClassCoordinatorAssignment.section_id == section.id
                )
            )
        ).scalar_one_or_none()
        if assignment is None:
            raise ConflictException("A class coordinator has not been assigned to your section yet.")
        if not school_id:
            raise ConflictException("Your class is not linked to a school, so an On Duty purpose cannot be selected.")
        od_reason = await OnDutyReasonService(self.session).validate_selection(
            school_id=school_id,
            reason_id=data.od_reason_id,
            is_other=data.od_reason_other,
        )

        request = StudentOnDutyRequest(
            student_id=student.id,
            section_id=section.id,
            department_id=department.id,
            school_id=school_id,
            start_date=data.start_date,
            end_date=data.end_date,
            reason=data.reason.strip(),
            od_reason_id=od_reason.id if od_reason else None,
            od_reason_other=data.od_reason_other,
            proof_file_name=proof.file_name,
            proof_content_type=proof.content_type,
            proof_size_bytes=proof.size_bytes,
            proof_data=proof.data,
            status="PENDING",
            current_stage="CLASS_COORDINATOR",
        )
        request.student = student
        request.section = section
        request.od_reason = od_reason
        self.session.add(request)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="student",
                action="STUDENT_OD_REQUEST_SUBMITTED",
                entity_type="STUDENT_ON_DUTY_REQUEST",
                entity_id=request.id,
                actor_id=user_id,
                org_unit_id=school_id or department.id,
                summary=f"Student submitted On Duty request {request.id}",
            )
        )
        return self._to_request_response(request)

    async def get_proof(
        self,
        request_id: uuid.UUID,
        *,
        user_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> OnDutyProof:
        request = (
            await self.session.execute(
                self._request_query(include_proof=True).where(StudentOnDutyRequest.id == request_id)
            )
        ).scalar_one_or_none()
        if not request:
            raise NotFoundException(f"On Duty request '{request_id}' was not found")

        is_requester = request.student.user_id == user_id
        if not is_requester:
            if request.status != "PENDING":
                raise AuthorizationException("Only the requester or current approver can access this proof.")
            role_codes = await self._active_role_codes(user_id)
            if request.current_stage == "CLASS_COORDINATOR":
                assigned = (
                    await self.session.execute(
                        select(ClassCoordinatorAssignment.id)
                        .join(Staff, Staff.id == ClassCoordinatorAssignment.staff_id)
                        .where(
                            ClassCoordinatorAssignment.section_id == request.section_id,
                            Staff.user_id == user_id,
                        )
                    )
                ).scalar_one_or_none()
                if "FACULTY" not in role_codes or assigned is None:
                    raise AuthorizationException("Only the assigned class coordinator can access this proof.")
            elif request.current_stage == "HOD":
                if "HOD" not in role_codes:
                    raise AuthorizationException("This proof is not available to your approval role.")
                self._assert_scope(request.department_id, scope_filter)
            elif request.current_stage == "DEAN":
                if "DEAN" not in role_codes:
                    raise AuthorizationException("This proof is not available to your approval role.")
                self._assert_scope(request.school_id or request.department_id, scope_filter)
            else:
                raise AuthorizationException("Only the requester or current approver can access this proof.")

        if (
            request.proof_data is None
            or request.proof_file_name is None
            or request.proof_content_type is None
            or request.proof_size_bytes is None
        ):
            raise ConflictException("The On Duty proof is unavailable.")
        await self.audit.record(
            AuditLogCreate(
                module="student",
                action="STUDENT_OD_PROOF_DOWNLOADED",
                entity_type="STUDENT_ON_DUTY_REQUEST",
                entity_id=request.id,
                actor_id=user_id,
                org_unit_id=request.school_id or request.department_id,
                summary=f"Downloaded proof for Student On Duty request {request.id}",
            )
        )
        return OnDutyProof(
            file_name=request.proof_file_name,
            content_type=request.proof_content_type,
            size_bytes=request.proof_size_bytes,
            data=request.proof_data,
        )

    async def list_mine(self, *, user_id: uuid.UUID) -> List[StudentOnDutyRequestResponse]:
        student = await self._get_student_for_user(user_id)
        requests = (
            await self.session.execute(
                self._request_query()
                .where(StudentOnDutyRequest.student_id == student.id)
                .order_by(StudentOnDutyRequest.created_at.desc())
            )
        ).scalars().all()
        return [self._to_request_response(request) for request in requests]

    async def list_for_review(
        self,
        *,
        user_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> List[StudentOnDutyRequestResponse]:
        role_codes = await self._active_role_codes(user_id)
        conditions = []
        unit_ids = scope_filter.all_unit_ids

        if "FACULTY" in role_codes:
            coordinator_sections = select(ClassCoordinatorAssignment.section_id).join(
                Staff,
                Staff.id == ClassCoordinatorAssignment.staff_id,
            ).where(Staff.user_id == user_id)
            conditions.append(
                and_(
                    StudentOnDutyRequest.current_stage == "CLASS_COORDINATOR",
                    StudentOnDutyRequest.section_id.in_(coordinator_sections),
                )
            )
        if "HOD" in role_codes:
            if scope_filter.is_unrestricted:
                conditions.append(StudentOnDutyRequest.current_stage == "HOD")
            elif unit_ids:
                conditions.append(
                    and_(
                        StudentOnDutyRequest.current_stage == "HOD",
                        StudentOnDutyRequest.department_id.in_(unit_ids),
                    )
                )
        if "DEAN" in role_codes:
            if scope_filter.is_unrestricted:
                conditions.append(StudentOnDutyRequest.current_stage == "DEAN")
            elif unit_ids:
                conditions.append(
                    and_(
                        StudentOnDutyRequest.current_stage == "DEAN",
                        or_(
                            StudentOnDutyRequest.school_id.in_(unit_ids),
                            StudentOnDutyRequest.department_id.in_(unit_ids),
                        ),
                    )
                )
        if not conditions:
            return []

        requests = (
            await self.session.execute(
                self._request_query()
                .where(StudentOnDutyRequest.status == "PENDING", or_(*conditions))
                .order_by(StudentOnDutyRequest.created_at.asc())
            )
        ).scalars().all()
        return [self._to_request_response(request) for request in requests]

    async def decide(
        self,
        request_id: uuid.UUID,
        data: StudentOnDutyDecision,
        *,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> StudentOnDutyRequestResponse:
        request = (
            await self.session.execute(
                self._request_query()
                .where(StudentOnDutyRequest.id == request_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if not request:
            raise NotFoundException(f"On Duty request '{request_id}' was not found")
        if request.status != "PENDING":
            raise ConflictException("Only pending On Duty requests can be decided")

        role_codes = await self._active_role_codes(actor_id)
        stage = request.current_stage
        if stage == "CLASS_COORDINATOR":
            assignment = (
                await self.session.execute(
                    select(ClassCoordinatorAssignment.id)
                    .join(Staff, Staff.id == ClassCoordinatorAssignment.staff_id)
                    .where(
                        ClassCoordinatorAssignment.section_id == request.section_id,
                        Staff.user_id == actor_id,
                    )
                )
            ).scalar_one_or_none()
            if "FACULTY" not in role_codes or assignment is None:
                raise AuthorizationException("Only the assigned class coordinator can review this request.")
            if data.decision == "FORWARD_TO_DEAN":
                raise ConflictException("Only the HOD can forward this request to the Dean.")
        elif stage == "HOD":
            if "HOD" not in role_codes:
                raise AuthorizationException("This request is awaiting HOD review.")
            self._assert_scope(request.department_id, scope_filter)
            if data.decision == "FORWARD_TO_DEAN" and not request.school_id:
                raise ConflictException("This request has no school assigned for Dean review.")
        elif stage == "DEAN":
            if "DEAN" not in role_codes:
                raise AuthorizationException("This request is awaiting Dean review.")
            self._assert_scope(request.school_id or request.department_id, scope_filter)
            if data.decision == "FORWARD_TO_DEAN":
                raise ConflictException("This request is already at the Dean stage.")
        else:
            raise ConflictException("This On Duty request has an invalid approval stage.")

        request.actions.append(
            StudentOnDutyAction(
                stage=stage,
                actor_id=actor_id,
                decision=data.decision,
                remarks=(data.remarks or "").strip() or None,
            )
        )
        if data.decision == "REJECTED":
            request.status = "REJECTED"
            request.current_stage = None
        elif data.decision == "FORWARD_TO_DEAN":
            request.current_stage = "DEAN"
        elif stage == "CLASS_COORDINATOR":
            request.current_stage = "HOD"
        else:
            request.status = "APPROVED"
            request.current_stage = None

        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="student",
                action=(
                    "STUDENT_OD_STAGE_APPROVED"
                    if data.decision == "APPROVED" and request.status == "PENDING"
                    else f"STUDENT_OD_{data.decision}"
                ),
                entity_type="STUDENT_ON_DUTY_REQUEST",
                entity_id=request.id,
                actor_id=actor_id,
                org_unit_id=request.school_id or request.department_id,
                summary=f"{stage.replace('_', ' ').title()} {data.decision.lower()} On Duty request {request.id}",
            )
        )
        return self._to_request_response(request)

    @staticmethod
    def _assert_scope(unit_id: Optional[uuid.UUID], scope_filter: ScopeQueryFilter) -> None:
        if scope_filter.is_unrestricted:
            return
        if not unit_id or unit_id not in scope_filter.all_unit_ids:
            raise AuthorizationException("You cannot review requests outside your authorized academic scope.")

    @staticmethod
    def _assert_org_unit_scope(
        department: OrganizationalUnit,
        scope_filter: ScopeQueryFilter,
        message: str,
    ) -> None:
        if scope_filter.is_unrestricted:
            return
        if not {department.id, department.parent_unit_id}.intersection(scope_filter.all_unit_ids):
            raise AuthorizationException(message)

    async def get_coordinator_directory(
        self,
        *,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        unit_ids = scope_filter.all_unit_ids
        sections_stmt = (
            select(
                Section,
                AcademicBatch,
                AcademicProgram,
                OrganizationalUnit,
                Staff,
            )
            .join(AcademicProgram, AcademicProgram.id == Section.program_id)
            .join(AcademicBatch, AcademicBatch.id == Section.batch_id)
            .join(
                OrganizationalUnit,
                OrganizationalUnit.id == AcademicProgram.department_id,
            )
            .outerjoin(
                ClassCoordinatorAssignment,
                ClassCoordinatorAssignment.section_id == Section.id,
            )
            .outerjoin(Staff, Staff.id == ClassCoordinatorAssignment.staff_id)
            .where(Section.status.ilike("active"))
            .order_by(
                OrganizationalUnit.name,
                AcademicProgram.program_name,
                AcademicBatch.batch_name,
                Section.section_name,
            )
        )
        if not scope_filter.is_unrestricted:
            if not unit_ids:
                sections_stmt = sections_stmt.where(False)
            else:
                sections_stmt = sections_stmt.where(
                    or_(
                        AcademicProgram.department_id.in_(unit_ids),
                        OrganizationalUnit.parent_unit_id.in_(unit_ids),
                    )
                )
        section_rows = (await self.session.execute(sections_stmt)).all()

        batches_stmt = (
            select(AcademicBatch, AcademicProgram, OrganizationalUnit)
            .join(AcademicProgram, AcademicProgram.id == AcademicBatch.program_id)
            .join(OrganizationalUnit, OrganizationalUnit.id == AcademicProgram.department_id)
            .where(func.lower(AcademicBatch.status) == "active")
            .order_by(
                OrganizationalUnit.name,
                AcademicProgram.program_name,
                AcademicBatch.batch_name,
            )
        )
        if not scope_filter.is_unrestricted:
            if not unit_ids:
                batches_stmt = batches_stmt.where(False)
            else:
                batches_stmt = batches_stmt.where(
                    or_(
                        AcademicProgram.department_id.in_(unit_ids),
                        OrganizationalUnit.parent_unit_id.in_(unit_ids),
                    )
                )
        batch_rows = (await self.session.execute(batches_stmt)).all()

        now = datetime.now(timezone.utc)
        faculty_stmt = (
            select(Staff)
            .join(UserRoleAssignment, UserRoleAssignment.user_id == Staff.user_id)
            .join(Role, Role.id == UserRoleAssignment.role_id)
            .where(
                Staff.employment_status.in_(("ACTIVE", "PROBATION")),
                Staff.user_id.is_not(None),
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                or_(
                    UserRoleAssignment.valid_to.is_(None),
                    UserRoleAssignment.valid_to >= now,
                ),
                Role.status == "ACTIVE",
                Role.code.in_(("FACULTY", "HOD")),
            )
            .distinct()
            .order_by(Staff.first_name, Staff.last_name)
        )
        if not scope_filter.is_unrestricted:
            if not unit_ids:
                faculty_stmt = faculty_stmt.where(False)
            else:
                faculty_stmt = faculty_stmt.where(
                    or_(Staff.school_id.in_(unit_ids), Staff.department_id.in_(unit_ids))
                )
        faculty = (await self.session.execute(faculty_stmt)).scalars().all()
        assigned_sections = {}
        if faculty:
            assignments = (
                await self.session.execute(
                    select(ClassCoordinatorAssignment.staff_id, ClassCoordinatorAssignment.section_id)
                    .where(ClassCoordinatorAssignment.staff_id.in_([item.id for item in faculty]))
                )
            ).all()
            assigned_sections = {staff_id: section_id for staff_id, section_id in assignments}

        sections = []
        for section, batch, program, department, staff in section_rows:
            sections.append(
                ClassCoordinatorSectionResponse(
                    section_id=section.id,
                    batch_id=batch.id,
                    department_id=department.id,
                    section_name=section.section_name,
                    capacity=section.capacity,
                    batch_name=batch.batch_name,
                    program_name=program.program_name,
                    department_name=department.name,
                    coordinator_staff_id=staff.id if staff else None,
                    coordinator_staff_code=staff.staff_id if staff else None,
                    coordinator_name=(
                        " ".join(
                            part
                            for part in (staff.first_name, staff.middle_name, staff.last_name)
                            if part
                        )
                        if staff
                        else None
                    ),
                )
            )
        faculty_response = [
            ClassCoordinatorCandidateResponse(
                staff_id=staff.id,
                staff_code=staff.staff_id,
                name=" ".join(
                    part for part in (staff.first_name, staff.middle_name, staff.last_name) if part
                ),
                designation=staff.designation,
                department_id=staff.department_id,
                assigned_section_id=assigned_sections.get(staff.id),
            )
            for staff in faculty
        ]
        batch_response = [
            ClassCoordinatorBatchResponse(
                batch_id=batch.id,
                batch_name=batch.batch_name,
                program_id=program.id,
                program_name=program.program_name,
                department_name=department.name,
                academic_year_id=batch.academic_year_id,
                current_semester_number=batch.current_semester_number,
                total_semesters=program.total_semesters,
            )
            for batch, program, department in batch_rows
        ]
        return ClassCoordinatorDirectoryResponse(
            sections=sections,
            batches=batch_response,
            faculty=faculty_response,
        )

    async def _get_assigned_class_context(
        self,
        user_id: uuid.UUID,
    ) -> Optional[Tuple[Section, AcademicBatch, AcademicProgram, OrganizationalUnit, Staff]]:
        return (
            await self.session.execute(
                select(Section, AcademicBatch, AcademicProgram, OrganizationalUnit, Staff)
                .join(
                    ClassCoordinatorAssignment,
                    ClassCoordinatorAssignment.section_id == Section.id,
                )
                .join(Staff, Staff.id == ClassCoordinatorAssignment.staff_id)
                .join(AcademicBatch, AcademicBatch.id == Section.batch_id)
                .join(AcademicProgram, AcademicProgram.id == Section.program_id)
                .join(OrganizationalUnit, OrganizationalUnit.id == AcademicProgram.department_id)
                .where(
                    Staff.user_id == user_id,
                    Staff.employment_status.in_(("ACTIVE", "PROBATION")),
                    func.lower(Section.status) == "active",
                )
            )
        ).first()

    async def get_my_class_roster(
        self,
        *,
        user_id: uuid.UUID,
        page: int,
        page_size: int,
    ) -> ClassCoordinatorRosterResponse:
        class_context = await self._get_assigned_class_context(user_id)
        if not class_context:
            return ClassCoordinatorRosterResponse(
                section=None,
                students=[],
                total=0,
                page=page,
                page_size=page_size,
            )

        section, batch, program, department, staff = class_context
        total = (
            await self.session.execute(
                select(func.count(Student.id)).where(Student.section_id == section.id)
            )
        ).scalar_one()
        students = (
            await self.session.execute(
                select(Student)
                .where(Student.section_id == section.id)
                .order_by(Student.roll_number.asc().nulls_last(), Student.admission_number)
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        ).scalars().all()
        await self.audit.record(
            AuditLogCreate(
                module="student",
                action="CLASS_STUDENT_ROSTER_VIEWED",
                entity_type="SECTION",
                entity_id=section.id,
                actor_id=user_id,
                org_unit_id=department.id,
                summary=f"Viewed student roster for class {section.section_name}",
            )
        )
        return ClassCoordinatorRosterResponse(
            section=ClassCoordinatorSectionResponse(
                section_id=section.id,
                batch_id=batch.id,
                department_id=department.id,
                section_name=section.section_name,
                capacity=section.capacity,
                batch_name=batch.batch_name,
                program_name=program.program_name,
                department_name=department.name,
                coordinator_staff_id=staff.id,
                coordinator_staff_code=staff.staff_id,
                coordinator_name=" ".join(
                    part
                    for part in (staff.first_name, staff.middle_name, staff.last_name)
                    if part
                ),
            ),
            students=[
                ClassCoordinatorRosterStudentResponse(
                    student_id=student.id,
                    admission_number=student.admission_number,
                    register_number=student.register_number,
                    roll_number=student.roll_number,
                    first_name=student.first_name,
                    middle_name=student.middle_name,
                    last_name=student.last_name,
                    current_semester=student.current_semester,
                    student_status=student.student_status,
                )
                for student in students
            ],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def get_my_class_student_detail(
        self,
        *,
        student_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Student:
        class_context = await self._get_assigned_class_context(user_id)
        if not class_context:
            raise NotFoundException("No active class coordinator assignment was found")
        section, _batch, _program, department, _staff = class_context
        student = (
            await self.session.execute(
                select(Student)
                .options(
                    selectinload(Student.academic_records),
                    selectinload(Student.enrollments),
                    selectinload(Student.lifecycle_events),
                )
                .where(
                    Student.id == student_id,
                    Student.section_id == section.id,
                )
            )
        ).scalar_one_or_none()
        if not student:
            raise NotFoundException("Student was not found in your assigned class")
        await self.audit.record(
            AuditLogCreate(
                module="student",
                action="CLASS_STUDENT_DOSSIER_VIEWED",
                entity_type="STUDENT",
                entity_id=student.id,
                actor_id=user_id,
                org_unit_id=department.id,
                summary=f"Viewed student dossier from class {section.section_name}",
            )
        )
        return student

    async def create_class_section(
        self,
        *,
        data: ClassSectionCreate,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        batch_row = (
            await self.session.execute(
                select(AcademicBatch, AcademicProgram, OrganizationalUnit)
                .join(AcademicProgram, AcademicProgram.id == AcademicBatch.program_id)
                .join(OrganizationalUnit, OrganizationalUnit.id == AcademicProgram.department_id)
                .where(
                    AcademicBatch.id == data.batch_id,
                    func.lower(AcademicBatch.status) == "active",
                )
                .with_for_update(of=AcademicBatch)
            )
        ).first()
        if not batch_row:
            raise NotFoundException("Active academic batch was not found")
        batch, program, department = batch_row
        self._assert_org_unit_scope(
            department,
            scope_filter,
            "You cannot create classes outside your authorized school.",
        )

        existing_section = (
            await self.session.execute(
                select(Section.id).where(
                    Section.batch_id == batch.id,
                    func.lower(Section.section_name) == data.section_name.lower(),
                    func.lower(Section.status) == "active",
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if existing_section:
            raise ConflictException(
                f"An active class named '{data.section_name}' already exists in this batch."
            )

        section = Section(
            batch_id=batch.id,
            program_id=program.id,
            academic_year_id=batch.academic_year_id,
            section_name=data.section_name,
            capacity=data.capacity,
            status="active",
        )
        self.session.add(section)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action="CLASS_SECTION_CREATED",
                entity_type="SECTION",
                entity_id=section.id,
                actor_id=actor_id,
                org_unit_id=department.id,
                summary=f"Created class {data.section_name} in batch {batch.batch_name}",
            )
        )
        return await self.get_coordinator_directory(scope_filter=scope_filter)

    async def deactivate_class_section(
        self,
        *,
        section_id: uuid.UUID,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        section, _program, department, _school_id = await self._section_context(section_id)
        self._assert_org_unit_scope(
            department,
            scope_filter,
            "You cannot delete classes outside your authorized school.",
        )

        active_students = (
            await self.session.execute(
                select(Student.id)
                .where(
                    Student.section_id == section_id,
                    func.upper(Student.student_status).in_(("ACTIVE", "ADMITTED")),
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if active_students:
            raise ConflictException(
                "Move currently enrolled students to another class before deleting this class."
            )

        pending_requests = (
            await self.session.execute(
                select(StudentOnDutyRequest.id)
                .where(
                    StudentOnDutyRequest.section_id == section_id,
                    StudentOnDutyRequest.status == "PENDING",
                )
                .limit(1)
            )
        ).scalar_one_or_none()
        if pending_requests:
            raise ConflictException(
                "Resolve pending Student On Duty requests before deleting this class."
            )

        assignment = (
            await self.session.execute(
                select(ClassCoordinatorAssignment)
                .where(ClassCoordinatorAssignment.section_id == section_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if assignment:
            await self.session.delete(assignment)
        section.status = "inactive"
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action="CLASS_SECTION_DELETED",
                entity_type="SECTION",
                entity_id=section.id,
                actor_id=actor_id,
                org_unit_id=department.id,
                summary=f"Deactivated class {section.section_name}; historical records were retained",
            )
        )
        return await self.get_coordinator_directory(scope_filter=scope_filter)

    async def update_class_section(
        self,
        *,
        section_id: uuid.UUID,
        data: ClassSectionUpdate,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        section, _program, department, _school_id = await self._section_context(section_id)
        self._assert_org_unit_scope(
            department,
            scope_filter,
            "You cannot edit classes outside your authorized school.",
        )
        if (section.status or "").lower() != "active":
            raise ConflictException("Only active classes can be edited.")

        updates = data.model_dump(exclude_unset=True)
        if "section_name" in updates:
            duplicate = (
                await self.session.execute(
                    select(Section.id)
                    .where(
                        Section.batch_id == section.batch_id,
                        Section.id != section.id,
                        func.lower(Section.section_name) == updates["section_name"].lower(),
                        func.lower(Section.status) == "active",
                    )
                    .limit(1)
                )
            ).scalar_one_or_none()
            if duplicate:
                raise ConflictException(
                    f"An active class named '{updates['section_name']}' already exists in this batch."
                )
        if "capacity" in updates:
            enrolled_count = (
                await self.session.execute(
                    select(func.count(Student.id)).where(
                        Student.section_id == section.id,
                        func.upper(Student.student_status).in_(("ACTIVE", "ADMITTED")),
                    )
                )
            ).scalar_one()
            if updates["capacity"] < enrolled_count:
                raise ConflictException(
                    f"Class capacity cannot be reduced below its {enrolled_count} enrolled students."
                )

        for field, value in updates.items():
            setattr(section, field, value)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action="CLASS_SECTION_UPDATED",
                entity_type="SECTION",
                entity_id=section.id,
                actor_id=actor_id,
                org_unit_id=department.id,
                summary=f"Updated class {section.section_name}",
            )
        )
        return await self.get_coordinator_directory(scope_filter=scope_filter)

    async def promote_batch_semester(
        self,
        *,
        batch_id: uuid.UUID,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        row = (
            await self.session.execute(
                select(AcademicBatch, AcademicProgram, OrganizationalUnit)
                .join(AcademicProgram, AcademicProgram.id == AcademicBatch.program_id)
                .join(OrganizationalUnit, OrganizationalUnit.id == AcademicProgram.department_id)
                .where(
                    AcademicBatch.id == batch_id,
                    func.lower(AcademicBatch.status) == "active",
                )
                .with_for_update(of=AcademicBatch)
            )
        ).first()
        if not row:
            raise NotFoundException("Active academic batch was not found.")
        batch, program, department = row
        self._assert_org_unit_scope(
            department,
            scope_filter,
            "You cannot promote a batch outside your authorized school.",
        )
        current_semester = batch.current_semester_number
        if current_semester >= program.total_semesters:
            raise ConflictException("This batch has already reached its final semester.")

        if not batch.academic_year_id:
            raise ConflictException("Assign this batch to an academic year before promoting it.")

        next_academic_year = None
        if current_semester % 2 == 0:
            current_academic_year = await self.session.get(AcademicYear, batch.academic_year_id)
            if not current_academic_year:
                raise NotFoundException("The batch's current academic year was not found.")
            next_academic_year = (
                await self.session.execute(
                    select(AcademicYear)
                    .where(
                        AcademicYear.university_id == current_academic_year.university_id,
                        AcademicYear.start_date > current_academic_year.end_date,
                        func.lower(AcademicYear.status) == "active",
                    )
                    .order_by(AcademicYear.start_date)
                    .limit(1)
                    .with_for_update()
                )
            ).scalar_one_or_none()
            if not next_academic_year:
                raise ConflictException(
                    "Create the next academic year before promoting this batch into its next year."
                )

        next_semester = current_semester + 1
        students = (
            await self.session.execute(
                select(Student)
                .where(
                    Student.batch_id == batch.id,
                    func.upper(Student.student_status).in_(("ACTIVE", "ADMITTED")),
                )
                .with_for_update()
            )
        ).scalars().all()
        for student in students:
            previous_semester = student.current_semester
            student.current_semester = next_semester
            self.session.add(
                StudentLifecycleEvent(
                    student_id=student.id,
                    event_type="SEMESTER_PROMOTION",
                    previous_status=student.student_status,
                    new_status=student.student_status,
                    reason=f"Promoted from semester {previous_semester} to semester {next_semester}.",
                    performed_by_id=actor_id,
                    metadata_json={
                        "batch_id": str(batch.id),
                        "previous_semester": previous_semester,
                        "new_semester": next_semester,
                    },
                )
            )
        batch.current_semester_number = next_semester
        if next_academic_year:
            batch.academic_year_id = next_academic_year.id
            sections = (
                await self.session.execute(
                    select(Section)
                    .where(Section.batch_id == batch.id)
                    .with_for_update()
                )
            ).scalars().all()
            for section in sections:
                section.academic_year_id = next_academic_year.id
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action="BATCH_SEMESTER_PROMOTED",
                entity_type="ACADEMIC_BATCH",
                entity_id=batch.id,
                actor_id=actor_id,
                org_unit_id=department.id,
                summary=(
                    f"Promoted batch {batch.batch_name} from semester {current_semester} "
                    f"to semester {next_semester}; {len(students)} students updated"
                ),
            )
        )
        return await self.get_coordinator_directory(scope_filter=scope_filter)

    async def assign_class_coordinator(
        self,
        *,
        section_id: uuid.UUID,
        staff_id: uuid.UUID,
        actor_id: uuid.UUID,
        scope_filter: ScopeQueryFilter,
    ) -> ClassCoordinatorDirectoryResponse:
        section, _program, department, school_id = await self._section_context(section_id)
        self._assert_org_unit_scope(
            department,
            scope_filter,
            "You cannot assign coordinators outside your authorized school.",
        )
        now = datetime.now(timezone.utc)
        eligible_role = exists(
            select(UserRoleAssignment.id)
            .join(Role, Role.id == UserRoleAssignment.role_id)
            .where(
                UserRoleAssignment.user_id == Staff.user_id,
                UserRoleAssignment.status == "ACTIVE",
                UserRoleAssignment.valid_from <= now,
                or_(
                    UserRoleAssignment.valid_to.is_(None),
                    UserRoleAssignment.valid_to >= now,
                ),
                Role.status == "ACTIVE",
                Role.code.in_(("FACULTY", "HOD")),
            )
        )
        staff = (
            await self.session.execute(
                select(Staff)
                .where(
                    Staff.id == staff_id,
                    Staff.employment_status.in_(("ACTIVE", "PROBATION")),
                    Staff.user_id.is_not(None),
                    eligible_role,
                )
                .with_for_update(of=Staff)
            )
        ).scalar_one_or_none()
        if not staff:
            raise NotFoundException("Eligible active HOD or faculty member was not found")
        if (
            not scope_filter.is_unrestricted
            and staff.school_id not in scope_filter.all_unit_ids
            and staff.department_id not in scope_filter.all_unit_ids
        ):
            raise AuthorizationException("You cannot assign faculty outside your authorized school.")

        assigned_elsewhere = (
            await self.session.execute(
                select(ClassCoordinatorAssignment)
                .where(ClassCoordinatorAssignment.staff_id == staff.id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if assigned_elsewhere and assigned_elsewhere.section_id != section_id:
            raise ConflictException("This HOD or faculty member is already assigned to another class.")

        assignment = (
            await self.session.execute(
                select(ClassCoordinatorAssignment)
                .where(ClassCoordinatorAssignment.section_id == section_id)
                .with_for_update()
            )
        ).scalar_one_or_none()
        if assignment:
            assignment.staff_id = staff.id
            assignment.assigned_by_id = actor_id
        else:
            assignment = ClassCoordinatorAssignment(
                section_id=section_id,
                staff_id=staff.id,
                assigned_by_id=actor_id,
            )
            self.session.add(assignment)
        await self.session.flush()
        await self.audit.record(
            AuditLogCreate(
                module="academic",
                action="CLASS_COORDINATOR_ASSIGNED",
                entity_type="CLASS_COORDINATOR_ASSIGNMENT",
                entity_id=assignment.id,
                actor_id=actor_id,
                org_unit_id=school_id or department.id,
                summary=f"Assigned faculty {staff.staff_id} as coordinator for section {section.section_name}",
            )
        )
        return await self.get_coordinator_directory(scope_filter=scope_filter)
