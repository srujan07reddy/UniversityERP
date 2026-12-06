import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import logger
from app.database.session import get_db_session

# Ensure full SQLAlchemy mapper registry resolution
import app.platform.organization.models  # noqa: F401
import app.platform.identity.models  # noqa: F401
import app.domains.students.models  # noqa: F401
import app.domains.staff.models  # noqa: F401

from app.platform.access_control.models import (
    Permission,
    Role,
    RolePermission,
    RoleVersionHistory,
    SoDConflictRule,
)


# ==============================================================================
# Canonical Permissions Catalog (domain:resource:action)
# ==============================================================================

CANONICAL_PERMISSIONS: List[Dict[str, Any]] = [
    # --- access domain ---
    {
        "code": "access:role:read",
        "domain": "access",
        "resource": "role",
        "action": "read",
        "display_name": "View Roles",
        "description": "View defined institutional roles and their permission catalogs.",
        "risk_level": "STANDARD",
    },
    {
        "code": "access:role:create",
        "domain": "access",
        "resource": "role",
        "action": "create",
        "display_name": "Create Role",
        "description": "Create new custom or configurable institutional roles.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:role:update",
        "domain": "access",
        "resource": "role",
        "action": "update",
        "display_name": "Update Role",
        "description": "Update configurable role metadata or attached permissions.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:role:delete",
        "domain": "access",
        "resource": "role",
        "action": "delete",
        "display_name": "Deprecate Role",
        "description": "Soft-deprecate unused configurable roles.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:role:manage",
        "domain": "access",
        "resource": "role",
        "action": "manage",
        "display_name": "Manage System Roles",
        "description": "Statutory administration of foundational system roles and governance policies.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "access:permission:read",
        "domain": "access",
        "resource": "permission",
        "action": "read",
        "display_name": "Read Permissions",
        "description": "Inspect available institutional permissions catalog.",
        "risk_level": "LOW",
    },
    {
        "code": "access:assignment:read",
        "domain": "access",
        "resource": "assignment",
        "action": "read",
        "display_name": "View Role Assignments",
        "description": "View user-to-role organizational assignments.",
        "risk_level": "STANDARD",
    },
    {
        "code": "access:assignment:create",
        "domain": "access",
        "resource": "assignment",
        "action": "create",
        "display_name": "Assign Role to User",
        "description": "Bind an approved role and organizational scope to a user account.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:assignment:revoke",
        "domain": "access",
        "resource": "assignment",
        "action": "revoke",
        "display_name": "Revoke Role Assignment",
        "description": "Revoke or deactivate an active user role assignment.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:delegation:create",
        "domain": "access",
        "resource": "delegation",
        "action": "create",
        "display_name": "Create Temporary Delegation",
        "description": "Delegate operational duties to an authorized individual for a bounded duration.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:delegation:revoke",
        "domain": "access",
        "resource": "delegation",
        "action": "revoke",
        "display_name": "Revoke Delegation",
        "description": "Terminate a temporary delegation before its scheduled expiry.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:policy:read",
        "domain": "access",
        "resource": "policy",
        "action": "read",
        "display_name": "View Authorization Policies",
        "description": "Inspect contextual ABAC policy definitions and version history.",
        "risk_level": "STANDARD",
    },
    {
        "code": "access:policy:create",
        "domain": "access",
        "resource": "policy",
        "action": "create",
        "display_name": "Create Authorization Policy",
        "description": "Author a new authorization policy in DRAFT status.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:policy:update",
        "domain": "access",
        "resource": "policy",
        "action": "update",
        "display_name": "Update Authorization Policy",
        "description": "Modify conditions or metadata of an existing authorization policy.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:policy:approve",
        "domain": "access",
        "resource": "policy",
        "action": "approve",
        "display_name": "Approve Authorization Policy",
        "description": "Approve a policy version and bind cryptographic content hash.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "access:policy:activate",
        "domain": "access",
        "resource": "policy",
        "action": "activate",
        "display_name": "Activate Authorization Policy",
        "description": "Promote an approved policy version to ACTIVE enforcement.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "access:policy:deactivate",
        "domain": "access",
        "resource": "policy",
        "action": "deactivate",
        "display_name": "Deactivate Authorization Policy",
        "description": "Deprecate and deactivate an active authorization policy.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "access:policy:rollback",
        "domain": "access",
        "resource": "policy",
        "action": "rollback",
        "display_name": "Rollback Authorization Policy",
        "description": "Roll back policy conditions to a prior immutable version.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "access:certification:manage",
        "domain": "access",
        "resource": "certification",
        "action": "manage",
        "display_name": "Manage Access Certification Campaigns",
        "description": "Launch and close periodic access certification campaigns.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "access:certification:review",
        "domain": "access",
        "resource": "certification",
        "action": "review",
        "display_name": "Review Access Certification Items",
        "description": "Certify or revoke user role assignments during periodic access reviews.",
        "risk_level": "SENSITIVE",
    },

    # --- identity domain ---
    {
        "code": "identity:user:read",
        "domain": "identity",
        "resource": "user",
        "action": "read",
        "display_name": "Read User Identity",
        "description": "View institutional user account details and status.",
        "risk_level": "STANDARD",
    },
    {
        "code": "identity:user:create",
        "domain": "identity",
        "resource": "user",
        "action": "create",
        "display_name": "Provision User Account",
        "description": "Create a new institutional user identity for student or staff.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "identity:user:update",
        "domain": "identity",
        "resource": "user",
        "action": "update",
        "display_name": "Update User Identity",
        "description": "Update user profile details and institutional contact information.",
        "risk_level": "STANDARD",
    },
    {
        "code": "identity:profile-form:manage",
        "domain": "identity",
        "resource": "profile_form",
        "action": "manage",
        "display_name": "Manage Role Profile Forms",
        "description": "Configure editable profile fields and custom form fields for institutional roles.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "identity:user:activate",
        "domain": "identity",
        "resource": "user",
        "action": "activate",
        "display_name": "Activate User Account",
        "description": "Activate pending user accounts upon verification.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "identity:user:suspend",
        "domain": "identity",
        "resource": "user",
        "action": "suspend",
        "display_name": "Suspend User Account",
        "description": "Lock or suspend compromised accounts or disciplinary cases.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "identity:user:reinstate",
        "domain": "identity",
        "resource": "user",
        "action": "reinstate",
        "display_name": "Reinstate User Account",
        "description": "Restore active status to previously suspended user accounts.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "identity:password:reset",
        "domain": "identity",
        "resource": "password",
        "action": "reset",
        "display_name": "Reset Password",
        "description": "Trigger an administrative password reset for a user account.",
        "risk_level": "SENSITIVE",
    },

    # --- org domain ---
    {
        "code": "org:university:read",
        "domain": "org",
        "resource": "university",
        "action": "read",
        "display_name": "View University Profile",
        "description": "View university charter details and organizational overview.",
        "risk_level": "LOW",
    },
    {
        "code": "org:university:update",
        "domain": "org",
        "resource": "university",
        "action": "update",
        "display_name": "Update University Profile",
        "description": "Modify university charter details, official contacts, and address.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "org:unit:read",
        "domain": "org",
        "resource": "unit",
        "action": "read",
        "display_name": "View Organizational Units",
        "description": "Inspect Schools, Departments, and Functional Units.",
        "risk_level": "LOW",
    },
    {
        "code": "org:unit:create",
        "domain": "org",
        "resource": "unit",
        "action": "create",
        "display_name": "Create Organizational Unit",
        "description": "Establish a new academic School, Department, or administrative centre.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "org:unit:update",
        "domain": "org",
        "resource": "unit",
        "action": "update",
        "display_name": "Update Organizational Unit",
        "description": "Modify organizational unit structure, parent units, or leadership links.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "org:program:read",
        "domain": "org",
        "resource": "program",
        "action": "read",
        "display_name": "View Academic Programs",
        "description": "View degree programs and specializations.",
        "risk_level": "LOW",
    },
    {
        "code": "org:program:manage",
        "domain": "org",
        "resource": "program",
        "action": "manage",
        "display_name": "Manage Academic Programs",
        "description": "Create and modify academic programs and graduation credit schemas.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "org:batch:read",
        "domain": "org",
        "resource": "batch",
        "action": "read",
        "display_name": "View Batches & Sections",
        "description": "View student cohort batches and class sections.",
        "risk_level": "LOW",
    },
    {
        "code": "org:batch:manage",
        "domain": "org",
        "resource": "batch",
        "action": "manage",
        "display_name": "Manage Batches & Sections",
        "description": "Configure academic year batches, semesters, and section allocations.",
        "risk_level": "STANDARD",
    },

    # --- student domain ---
    {
        "code": "student:profile:read",
        "domain": "student",
        "resource": "profile",
        "action": "read",
        "display_name": "Read Student Profile",
        "description": "View student biodata, admission records, and academic progress within scope.",
        "risk_level": "STANDARD",
    },
    {
        "code": "student:od:request",
        "domain": "student",
        "resource": "od",
        "action": "request",
        "display_name": "Submit Student On Duty Requests",
        "description": "Submit and view personal student On Duty requests.",
        "risk_level": "LOW",
    },
    {
        "code": "student:od:read",
        "domain": "student",
        "resource": "od",
        "action": "read",
        "display_name": "Review Student On Duty Requests",
        "description": "View student On Duty requests assigned to the current approval stage.",
        "risk_level": "STANDARD",
    },
    {
        "code": "student:od:decide",
        "domain": "student",
        "resource": "od",
        "action": "decide",
        "display_name": "Decide Student On Duty Requests",
        "description": "Approve, reject, or route student On Duty requests at the assigned approval stage.",
        "risk_level": "STANDARD",
    },
    {
        "code": "student:profile:create",
        "domain": "student",
        "resource": "profile",
        "action": "create",
        "display_name": "Create Student Record",
        "description": "Register newly admitted students into the ERP.",
        "risk_level": "STANDARD",
    },
    {
        "code": "student:profile:update",
        "domain": "student",
        "resource": "profile",
        "action": "update",
        "display_name": "Update Student Profile",
        "description": "Update student biodata, contact, or guardian records.",
        "risk_level": "STANDARD",
    },
    {
        "code": "student:status:update",
        "domain": "student",
        "resource": "status",
        "action": "update",
        "display_name": "Update Student Lifecycle Status",
        "description": "Transition student status (Active, Suspended, Graduated, Alumnus, Withdrawn).",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "student:record:export",
        "domain": "student",
        "resource": "record",
        "action": "export",
        "display_name": "Export Student Records",
        "description": "Bulk export student rosters and sensitive academic data.",
        "risk_level": "SENSITIVE",
    },

    # --- staff domain ---
    {
        "code": "staff:profile:read",
        "domain": "staff",
        "resource": "profile",
        "action": "read",
        "display_name": "Read Staff Profile",
        "description": "View staff employment details, qualifications, and department affiliations.",
        "risk_level": "STANDARD",
    },
    {
        "code": "staff:profile:cross-school-read",
        "domain": "staff",
        "resource": "profile",
        "action": "cross_school_read",
        "display_name": "View Cross-School Faculty Candidates",
        "description": "View minimal active faculty details outside the assigned school when requesting a visiting affiliation.",
        "risk_level": "STANDARD",
    },
    {
        "code": "staff:profile:create",
        "domain": "staff",
        "resource": "profile",
        "action": "create",
        "display_name": "Onboard Staff Member",
        "description": "Create official employment master record for academic or administrative staff.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "staff:profile:update",
        "domain": "staff",
        "resource": "profile",
        "action": "update",
        "display_name": "Update Staff Record",
        "description": "Update staff designations, qualifications, and department allocations.",
        "risk_level": "STANDARD",
    },
    {
        "code": "staff:status:update",
        "domain": "staff",
        "resource": "status",
        "action": "update",
        "display_name": "Update Staff Employment Status",
        "description": "Transition employment status (Active, On Leave, Relieved, Terminated).",
        "risk_level": "CRITICAL",
    },
    {
        "code": "staff:leave:request",
        "domain": "staff",
        "resource": "leave",
        "action": "request",
        "display_name": "Submit Staff Leave Requests",
        "description": "Submit and view personal staff leave requests.",
        "risk_level": "LOW",
    },
    {
        "code": "staff:leave:read",
        "domain": "staff",
        "resource": "leave",
        "action": "read",
        "display_name": "View Staff Leave Approval Queue",
        "description": "View staff leave requests awaiting the current approval role within its scope.",
        "risk_level": "STANDARD",
    },
    {
        "code": "staff:leave:decide",
        "domain": "staff",
        "resource": "leave",
        "action": "decide",
        "display_name": "Decide Staff Leave Requests",
        "description": "Approve or reject staff leave requests awaiting the current approval role.",
        "risk_level": "STANDARD",
    },

    # --- academic domain ---
    {
        "code": "academic:coordinator:manage",
        "domain": "academic",
        "resource": "coordinator",
        "action": "manage",
        "display_name": "Manage Class Coordinators",
        "description": "Assign teaching faculty as class coordinators within the authorized school scope.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:od-reason:manage",
        "domain": "academic",
        "resource": "on_duty_reason",
        "action": "manage",
        "display_name": "Manage School On Duty Purposes",
        "description": "Create or deactivate the On Duty purposes available to applicants in the authorized school.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:course:read",
        "domain": "academic",
        "resource": "course",
        "action": "read",
        "display_name": "View Courses & Syllabus",
        "description": "Inspect course catalogs, syllabi, credits, and prerequisites.",
        "risk_level": "LOW",
    },
    {
        "code": "academic:course:manage",
        "domain": "academic",
        "resource": "course",
        "action": "manage",
        "display_name": "Manage Courses",
        "description": "Define and configure courses, curriculum revisions, and faculty allocations.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:timetable:read",
        "domain": "academic",
        "resource": "timetable",
        "action": "read",
        "display_name": "View Timetables",
        "description": "View classroom and laboratory schedules.",
        "risk_level": "LOW",
    },
    {
        "code": "academic:timetable:manage",
        "domain": "academic",
        "resource": "timetable",
        "action": "manage",
        "display_name": "Manage Timetables",
        "description": "Draft, publish, and alter semester class timetables and room allocations.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:attendance:read",
        "domain": "academic",
        "resource": "attendance",
        "action": "read",
        "display_name": "View Attendance",
        "description": "View student attendance rosters, logs, and aggregated percentages.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:attendance:mark",
        "domain": "academic",
        "resource": "attendance",
        "action": "mark",
        "display_name": "Mark Attendance",
        "description": "Record daily class or laboratory student attendance.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:attendance:verify",
        "domain": "academic",
        "resource": "attendance",
        "action": "verify",
        "display_name": "Verify Attendance",
        "description": "Scrutinize and verify flagged attendance discrepancies.",
        "risk_level": "STANDARD",
    },
    {
        "code": "academic:attendance:approve",
        "domain": "academic",
        "resource": "attendance",
        "action": "approve",
        "display_name": "Approve Attendance Condonation",
        "description": "Formally sanction medical condonations or semester attendance shortages.",
        "risk_level": "SENSITIVE",
    },

    # --- exam domain ---
    {
        "code": "exam:schedule:read",
        "domain": "exam",
        "resource": "schedule",
        "action": "read",
        "display_name": "View Exam Schedules",
        "description": "View examination schedules and student seating assignments.",
        "risk_level": "LOW",
    },
    {
        "code": "exam:schedule:manage",
        "domain": "exam",
        "resource": "schedule",
        "action": "manage",
        "display_name": "Manage Exam Schedules",
        "description": "Create and publish university examination schedules.",
        "risk_level": "STANDARD",
    },
    {
        "code": "exam:hall:allocate",
        "domain": "exam",
        "resource": "hall",
        "action": "allocate",
        "display_name": "Allocate Exam Halls",
        "description": "Assign exam halls, invigilation duties, and seating matrices.",
        "risk_level": "STANDARD",
    },
    {
        "code": "exam:paper:manage",
        "domain": "exam",
        "resource": "paper",
        "action": "manage",
        "display_name": "Manage Question Papers",
        "description": "Access secure question paper repositories and manuscript authoring.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "exam:marks:enter",
        "domain": "exam",
        "resource": "marks",
        "action": "enter",
        "display_name": "Enter Marks",
        "description": "Enter internal assessment or end-semester raw examination marks.",
        "risk_level": "STANDARD",
    },
    {
        "code": "exam:marks:verify",
        "domain": "exam",
        "resource": "marks",
        "action": "verify",
        "display_name": "Verify Marks",
        "description": "Scrutinize and verify entered marks against answer scripts.",
        "risk_level": "STANDARD",
    },
    {
        "code": "exam:marks:approve",
        "domain": "exam",
        "resource": "marks",
        "action": "approve",
        "display_name": "Approve Marks",
        "description": "Formal sign-off by HOD or Board of Studies on semester marks.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "exam:results:process",
        "domain": "exam",
        "resource": "results",
        "action": "process",
        "display_name": "Process Results",
        "description": "Execute university grading algorithms, grade moderation, and GPA calculations.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "exam:results:publish",
        "domain": "exam",
        "resource": "results",
        "action": "publish",
        "display_name": "Publish Results",
        "description": "Officially publish finalized examination results to student portals.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "exam:revaluation:manage",
        "domain": "exam",
        "resource": "revaluation",
        "action": "manage",
        "display_name": "Manage Revaluation",
        "description": "Process student revaluation, retotalling, and script photocopy requests.",
        "risk_level": "STANDARD",
    },

    # --- finance domain ---
    {
        "code": "finance:fee:read",
        "domain": "finance",
        "resource": "fee",
        "action": "read",
        "display_name": "View Fee Structures",
        "description": "View student fee structures, dues, receipts, and payment ledgers.",
        "risk_level": "STANDARD",
    },
    {
        "code": "finance:fee:create",
        "domain": "finance",
        "resource": "fee",
        "action": "create",
        "display_name": "Configure Fee Structures",
        "description": "Define academic tuition, hostel, and transport fee slabs.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "finance:fee:collect",
        "domain": "finance",
        "resource": "fee",
        "action": "collect",
        "display_name": "Collect Fees",
        "description": "Record offline/online fee collections and generate official receipts.",
        "risk_level": "STANDARD",
    },
    {
        "code": "finance:fee:verify",
        "domain": "finance",
        "resource": "fee",
        "action": "verify",
        "display_name": "Reconcile Payments",
        "description": "Reconcile payment gateway settlements and bank scroll statements.",
        "risk_level": "STANDARD",
    },
    {
        "code": "finance:fee:refund",
        "domain": "finance",
        "resource": "fee",
        "action": "refund",
        "display_name": "Authorize Refunds",
        "description": "Authorize and disburse tuition or hostel caution deposit refunds.",
        "risk_level": "CRITICAL",
    },
    {
        "code": "finance:waiver:approve",
        "domain": "finance",
        "resource": "waiver",
        "action": "approve",
        "display_name": "Approve Scholarships & Waivers",
        "description": "Sanction student tuition fee concessions and institutional scholarships.",
        "risk_level": "CRITICAL",
    },

    # --- audit domain ---
    {
        "code": "audit:log:read",
        "domain": "audit",
        "resource": "log",
        "action": "read",
        "display_name": "View Audit Logs",
        "description": "Inspect system authorization and authentication audit ledgers.",
        "risk_level": "SENSITIVE",
    },
    {
        "code": "audit:log:export",
        "domain": "audit",
        "resource": "log",
        "action": "export",
        "display_name": "Export Audit Trails",
        "description": "Export tamper-evident audit records for regulatory compliance reviews.",
        "risk_level": "CRITICAL",
    },
    # Phase 8: Placements, Research & IQAC, Mentorship, Isolated Wellbeing, & Campus Operations
    {"code": "placement:drive:read", "domain": "placement", "resource": "drive", "action": "read", "display_name": "View Placement Drives", "description": "View corporate placement drives and eligibility.", "risk_level": "LOW"},
    {"code": "placement:drive:manage", "domain": "placement", "resource": "drive", "action": "manage", "display_name": "Manage Placement Drives", "description": "Create companies, drives, and record interview outcomes.", "risk_level": "STANDARD"},
    {"code": "placement:offer:verify", "domain": "placement", "resource": "offer", "action": "verify", "display_name": "Verify Placement Offers", "description": "Verify and seal corporate job offers.", "risk_level": "SENSITIVE"},
    {"code": "research:project:read", "domain": "research", "resource": "project", "action": "read", "display_name": "View Research & IQAC", "description": "View research grants, publications, and IQAC metrics.", "risk_level": "LOW"},
    {"code": "research:project:manage", "domain": "research", "resource": "project", "action": "manage", "display_name": "Manage Research Grants", "description": "Create and manage funded research projects and publications.", "risk_level": "STANDARD"},
    {"code": "research:iqac:manage", "domain": "research", "resource": "iqac", "action": "manage", "display_name": "Manage IQAC Accreditation", "description": "Submit and verify NAAC/NBA accreditation evidence.", "risk_level": "SENSITIVE"},
    {"code": "mentorship:session:read", "domain": "mentorship", "resource": "session", "action": "read", "display_name": "View Academic Mentorship", "description": "View academic advisor assignments and meeting logs.", "risk_level": "LOW"},
    {"code": "mentorship:session:manage", "domain": "mentorship", "resource": "session", "action": "manage", "display_name": "Manage Academic Mentorship", "description": "Assign mentors and record advisory check-ins.", "risk_level": "STANDARD"},
    {"code": "wellbeing:case:read", "domain": "wellbeing", "resource": "case", "action": "read", "display_name": "View Confidential Counselling", "description": "Strictly isolated access to assigned psychological counselling cases.", "risk_level": "CRITICAL"},
    {"code": "wellbeing:case:manage", "domain": "wellbeing", "resource": "case", "action": "manage", "display_name": "Manage Confidential Counselling", "description": "Create and record confidential clinical counselling sessions.", "risk_level": "CRITICAL"},
    {"code": "operations:facility:read", "domain": "operations", "resource": "facility", "action": "read", "display_name": "View Campus Facilities", "description": "View hostel rooms, transport routes, and library catalog.", "risk_level": "LOW"},
    {"code": "operations:hostel:manage", "domain": "operations", "resource": "hostel", "action": "manage", "display_name": "Manage Hostel Allocations", "description": "Manage hostel blocks, rooms, and bed allocations.", "risk_level": "STANDARD"},
    {"code": "operations:transport:manage", "domain": "operations", "resource": "transport", "action": "manage", "display_name": "Manage Transport Routes", "description": "Manage bus routes and student transport passes.", "risk_level": "STANDARD"},
    {"code": "operations:library:manage", "domain": "operations", "resource": "library", "action": "manage", "display_name": "Manage Library Circulation", "description": "Catalog books and issue or return library loans.", "risk_level": "STANDARD"},
    # Phase 9: Integration & Intelligence
    {"code": "analytics:report:read", "domain": "analytics", "resource": "report", "action": "read", "display_name": "View Executive Analytics", "description": "Read cross-domain institutional KPIs and report snapshots.", "risk_level": "LOW"},
    {"code": "analytics:report:manage", "domain": "analytics", "resource": "report", "action": "manage", "display_name": "Manage Scheduled Reports", "description": "Configure and execute scheduled KPI reports.", "risk_level": "STANDARD"},
    {"code": "communications:campaign:manage", "domain": "communications", "resource": "campaign", "action": "manage", "display_name": "Manage Broadcast Campaigns", "description": "Dispatch automated institutional multi-channel campaigns.", "risk_level": "STANDARD"},
    {"code": "attendance:biometric:sync", "domain": "attendance", "resource": "biometric", "action": "sync", "display_name": "Sync Biometric Terminals", "description": "Ingest hardware biometric attendance punches.", "risk_level": "SENSITIVE"},
]


# ==============================================================================
# Canonical System Roles Catalog
# ==============================================================================

CANONICAL_SYSTEM_ROLES: List[Dict[str, Any]] = [
    {
        "code": "SYSTEM_ADMIN",
        "name": "System Administrator",
        "description": "Apex technical and security administrator with governance privileges across the institution.",
        "permissions": [
            "access:role:read", "access:role:create", "access:role:update", "access:role:manage",
            "access:permission:read", "access:assignment:read", "access:assignment:create",
            "access:assignment:revoke", "access:delegation:create", "access:delegation:revoke",
            "access:policy:read", "access:policy:create", "access:policy:update",
            "access:policy:approve", "access:policy:activate", "access:policy:deactivate",
            "access:policy:rollback",
            "access:certification:manage", "access:certification:review",
            "identity:user:read", "identity:user:create", "identity:user:update", "identity:user:activate",
            "identity:user:suspend", "identity:user:reinstate", "identity:password:reset",
            "identity:profile-form:manage",
            "org:university:read", "org:university:update", "org:unit:read", "org:unit:create",
            "org:unit:update", "org:program:read", "org:program:manage", "org:batch:read", "org:batch:manage",
            "student:profile:read", "staff:profile:read",
            "academic:attendance:read", "exam:schedule:read", "finance:fee:read",
            "audit:log:read", "audit:log:export", "analytics:report:read", "analytics:report:manage",
            "communications:campaign:manage", "attendance:biometric:sync",
        ],
    },
    {
        "code": "REGISTRAR",
        "name": "Registrar",
        "description": "Apex institutional officer for university governance, academic administration, and student records.",
        "permissions": [
            "access:role:read", "access:assignment:read",
            "identity:user:read", "identity:user:activate",
            "org:university:read", "org:unit:read", "org:program:read", "org:batch:read",
            "student:profile:read", "student:profile:update",
            "student:status:update", "student:record:export",
            "staff:profile:read", "staff:profile:create", "staff:profile:update", "staff:status:update",
            "academic:course:read", "academic:attendance:read", "academic:attendance:approve",
            "exam:schedule:read", "exam:results:publish",
            "audit:log:read",
        ],
    },
    {
        "code": "COE",
        "name": "Controller of Examinations",
        "description": "University-wide examination authority overseeing schedules, mark verification, result processing, and publication.",
        "permissions": [
            "access:role:read", "access:assignment:read",
            "org:unit:read", "org:program:read", "org:batch:read",
            "student:profile:read",
            "academic:course:read",
            "exam:schedule:read", "exam:marks:approve", "exam:results:process", "exam:results:publish",
            "audit:log:read",
        ],
    },
    {
        "code": "DEAN",
        "name": "Dean of School",
        "description": "Academic executive overseeing all constituent departments, curricula, and staff in a school.",
        "permissions": [
            "access:role:read", "access:assignment:read",
            "org:unit:read", "org:program:read", "org:batch:read",
            "student:profile:read", "student:record:export",
            "staff:profile:read", "staff:profile:cross-school-read",
            "academic:course:read", "academic:course:manage", "academic:timetable:read", "academic:timetable:manage",
            "staff:leave:request", "staff:leave:read", "staff:leave:decide",
            "student:od:read", "student:od:decide", "academic:coordinator:manage",
            "academic:od-reason:manage",
            "academic:attendance:read", "academic:attendance:approve",
            "exam:schedule:read", "exam:marks:verify", "exam:marks:approve", "exam:results:process",
        ],
    },
    {
        "code": "HOD",
        "name": "Head of Department",
        "description": "Departmental academic administrator managing departmental curriculum, faculty assignments, and students.",
        "permissions": [
            "access:role:read", "access:assignment:read",
            "org:unit:read", "org:program:read", "org:batch:read", "org:batch:manage",
            "student:profile:read",
            "staff:profile:read", "staff:leave:request",
            "student:od:read", "student:od:decide",
            "academic:course:read", "academic:course:manage", "academic:timetable:read",
            "academic:timetable:manage", "academic:attendance:read", "academic:attendance:verify",
            "exam:schedule:read", "exam:marks:verify", "exam:marks:approve",
        ],
    },
    {
        "code": "STAFF",
        "name": "Staff Member",
        "description": "University employee with access to personal staff services, including leave requests.",
        "permissions": [
            "org:unit:read", "staff:leave:request",
        ],
    },
    {
        "code": "FACULTY",
        "name": "Faculty Member",
        "description": "Teaching faculty conducting classroom instruction, marking attendance, and entering continuous assessment.",
        "permissions": [
            "org:unit:read", "org:program:read", "org:batch:read",
            "student:profile:read",
            "academic:course:read", "academic:timetable:read",
            "academic:attendance:read", "academic:attendance:mark",
            "exam:schedule:read", "exam:marks:enter",
            "staff:leave:request",
            "student:od:read", "student:od:decide",
        ],
    },
    {
        "code": "STUDENT",
        "name": "Student",
        "description": "Enrolled student with self-service personal profile, attendance, course, and exam results access.",
        "permissions": [
            "org:university:read", "org:unit:read", "org:program:read",
            "student:profile:read", "student:od:request", "student:od:read",
            "academic:course:read", "academic:timetable:read", "academic:attendance:read",
            "exam:schedule:read",
            "finance:fee:read",
        ],
    },
    {
        "code": "EXECUTIVE",
        "name": "University Executive",
        "description": "University-wide executive authority for final staff leave approvals and student OD escalations.",
        "permissions": [
            "org:university:read", "org:unit:read", "org:program:read",
            "staff:leave:read", "staff:leave:decide",
        ],
    },
]


# ==============================================================================
# Idempotent Seeding Logic
# ==============================================================================

async def seed_access_control(session: AsyncSession, actor_id: Optional[uuid.UUID] = None) -> Tuple[int, int]:
    """
    Idempotent seeder:
    1. Synchronizes canonical permissions (upsert by code).
    2. Synchronizes foundational system roles (upsert by code, marks is_system=True).
    3. Maps canonical permissions to system roles without touching custom roles.
    4. Records version history for newly seeded roles.

    Returns (permissions_seeded_count, roles_seeded_count).
    """
    # 1. Seed Permissions
    permissions_seeded = 0
    perm_map: Dict[str, Permission] = {}

    for p_data in CANONICAL_PERMISSIONS:
        stmt = select(Permission).where(Permission.code == p_data["code"])
        result = await session.execute(stmt)
        existing = result.scalars().first()

        if existing:
            # Update metadata if changed
            existing.display_name = p_data["display_name"]
            existing.description = p_data["description"]
            existing.risk_level = p_data["risk_level"]
            existing.is_active = True
            perm_map[p_data["code"]] = existing
        else:
            new_perm = Permission(
                code=p_data["code"],
                domain=p_data["domain"],
                resource=p_data["resource"],
                action=p_data["action"],
                display_name=p_data["display_name"],
                description=p_data["description"],
                risk_level=p_data["risk_level"],
                is_active=True,
            )
            session.add(new_perm)
            perm_map[p_data["code"]] = new_perm
            permissions_seeded += 1

    await session.flush()

    # Re-query all permissions for mapping
    all_perms_stmt = select(Permission)
    all_perms_res = await session.execute(all_perms_stmt)
    all_perms_dict = {p.code: p for p in all_perms_res.scalars().all()}

    # 2. Seed System Roles
    roles_seeded = 0
    for r_data in CANONICAL_SYSTEM_ROLES:
        stmt = select(Role).where(Role.code == r_data["code"])
        result = await session.execute(stmt)
        existing_role = result.scalars().first()

        target_perms = [
            all_perms_dict[code]
            for code in r_data["permissions"]
            if code in all_perms_dict
        ]
        target_perm_ids = {p.id for p in target_perms}

        if existing_role:
            existing_role.name = r_data["name"]
            existing_role.description = r_data["description"]
            existing_role.is_system = True
            role = existing_role
        else:
            role = Role(
                code=r_data["code"],
                name=r_data["name"],
                description=r_data["description"],
                status="ACTIVE",
                is_system=True,
                version=1,
            )
            session.add(role)
            await session.flush()
            roles_seeded += 1

            # Insert initial version history for newly seeded role
            history_entry = RoleVersionHistory(
                role_id=role.id,
                version=1,
                name=role.name,
                description=role.description,
                status=role.status,
                permissions_snapshot=sorted(r_data["permissions"]),
                change_type="SEEDED",
                changed_by_id=actor_id,
                changed_at=datetime.now(timezone.utc),
                change_reason="Initial system role seeding",
            )
            session.add(history_entry)

        # Synchronize mappings: query existing role_permissions
        rp_stmt = select(RolePermission).where(RolePermission.role_id == role.id)
        rp_res = await session.execute(rp_stmt)
        existing_rps = list(rp_res.scalars().all())
        existing_perm_ids = {rp.permission_id for rp in existing_rps}

        # Add missing mappings
        for perm in target_perms:
            if perm.id not in existing_perm_ids:
                session.add(RolePermission(
                    role_id=role.id,
                    permission_id=perm.id,
                    granted_by_id=actor_id,
                ))

    # 3. Seed Canonical Separation of Duties (SoD) Conflict Rules (Stage 4.4)
    canonical_sod_rules = [
        {
            "rule_code": "SOD_EXAM_ENTER_VERIFY",
            "name": "Examiner Marks Entry vs Verification",
            "primary_permission": "exam:marks:enter",
            "incompatible_permission": "exam:marks:verify",
            "scope_mode": "OVERLAPPING",
            "severity": "CRITICAL",
            "rationale": "An examiner cannot independently verify their own entered marks.",
        },
        {
            "rule_code": "SOD_EXAM_VERIFY_PUBLISH",
            "name": "Marks Verification vs Result Publication",
            "primary_permission": "exam:marks:verify",
            "incompatible_permission": "exam:results:publish",
            "scope_mode": "OVERLAPPING",
            "severity": "CRITICAL",
            "rationale": "A verifier cannot publish results without external sign-off.",
        },
        {
            "rule_code": "SOD_FINANCE_COLLECT_REFUND",
            "name": "Fee Collection vs Fee Refund",
            "primary_permission": "finance:fee:collect",
            "incompatible_permission": "finance:fee:refund",
            "scope_mode": "OVERLAPPING",
            "severity": "CRITICAL",
            "rationale": "A cashier cannot issue cash refunds without independent approval.",
        },
        {
            "rule_code": "SOD_STUDENT_CREATE_STATUS",
            "name": "Student Profile Creation vs Lifecycle Status Transition",
            "primary_permission": "student:profile:create",
            "incompatible_permission": "student:status:update",
            "scope_mode": "OVERLAPPING",
            "severity": "HIGH",
            "rationale": "Admissions desk cannot unilaterally graduate or expel students.",
        },
    ]

    for s_data in canonical_sod_rules:
        s_stmt = select(SoDConflictRule).where(SoDConflictRule.rule_code == s_data["rule_code"])
        existing_rule = (await session.execute(s_stmt)).scalars().first()
        if existing_rule:
            existing_rule.name = s_data["name"]
            existing_rule.primary_permission = s_data["primary_permission"]
            existing_rule.incompatible_permission = s_data["incompatible_permission"]
            existing_rule.scope_mode = s_data["scope_mode"]
            existing_rule.severity = s_data["severity"]
            existing_rule.rationale = s_data["rationale"]
            existing_rule.is_active = True
        else:
            session.add(SoDConflictRule(**s_data, is_active=True))

    await session.commit()
    logger.info(f"Access Control seeding complete: {permissions_seeded} new perms, {roles_seeded} new roles")
    return permissions_seeded, roles_seeded


async def main():
    async with get_db_session() as session:
        perms_count, roles_count = await seed_access_control(session)
        print(f"Seeding completed successfully: {perms_count} new permissions, {roles_count} new roles.")


if __name__ == "__main__":
    asyncio.run(main())
