from app.domains.academics.models import CourseEnrollment, CourseOffering, TimetableSlot
from app.domains.academics.router import router
from app.domains.academics.services import AcademicsService

__all__ = ["CourseOffering", "CourseEnrollment", "TimetableSlot", "AcademicsService", "router"]
