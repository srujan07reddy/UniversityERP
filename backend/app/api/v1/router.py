from fastapi import APIRouter
from app.api.v1.health import router as health_router
from app.api.v1.endpoints.system import router as system_router
from app.platform.organization.router import router as organization_router
from app.platform.identity.router import router as identity_router
from app.platform.identity.profile_form_router import router as profile_form_router
from app.platform.identity.auth_router import router as auth_router
from app.domains.students.router import router as students_router
from app.domains.staff.router import router as staff_router
from app.platform.access_control.router import router as access_control_router
from app.platform.audit.router import router as audit_router
from app.platform.notifications.router import router as notifications_router
from app.platform.workflows.router import router as workflows_router
from app.domains.academics.router import router as academics_router
from app.domains.attendance.router import router as attendance_router
from app.domains.examinations.router import router as examinations_router
from app.domains.finance.router import router as finance_router
from app.domains.placements.router import router as placements_router
from app.domains.research.router import router as research_router
from app.domains.mentorship.router import router as mentorship_router
from app.domains.wellbeing.router import router as wellbeing_router
from app.domains.hostel.router import router as hostel_router
from app.domains.transport.router import router as transport_router
from app.domains.library.router import router as library_router
from app.domains.communications.router import router as communications_router
from app.domains.staff.leave_router import router as staff_leave_router
from app.domains.students.on_duty_router import (
    coordinator_router as class_coordinator_router,
    reason_admin_router as on_duty_reason_admin_router,
    router as student_on_duty_router,
)

api_v1_router = APIRouter()

# Register core platform and infrastructure endpoints
api_v1_router.include_router(health_router)
api_v1_router.include_router(system_router)
api_v1_router.include_router(organization_router)
api_v1_router.include_router(identity_router)
api_v1_router.include_router(profile_form_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(access_control_router)
api_v1_router.include_router(audit_router)
api_v1_router.include_router(notifications_router)
api_v1_router.include_router(workflows_router)
api_v1_router.include_router(students_router)
api_v1_router.include_router(staff_router)
api_v1_router.include_router(staff_leave_router)
api_v1_router.include_router(student_on_duty_router)
api_v1_router.include_router(class_coordinator_router)
api_v1_router.include_router(on_duty_reason_admin_router)
api_v1_router.include_router(academics_router)
api_v1_router.include_router(attendance_router)
api_v1_router.include_router(examinations_router)
api_v1_router.include_router(finance_router)
api_v1_router.include_router(placements_router)
api_v1_router.include_router(research_router)
api_v1_router.include_router(mentorship_router)
api_v1_router.include_router(wellbeing_router)
api_v1_router.include_router(hostel_router)
api_v1_router.include_router(transport_router)
api_v1_router.include_router(library_router)
api_v1_router.include_router(communications_router)
