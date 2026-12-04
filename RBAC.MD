# RBAC.md

# Jeppiaar University — Role-Based Access Control and Authorization Framework
## Phase 4 Architecture & Governance Specification (Version 3.4 — Stage 4.3 Policy Decision Point & Contextual ABAC Refinement)

| Property | Details |
|---|---|
| Project | Jeppiaar University ERP |
| Document | Phase 4 Authorization, RBAC & Access Governance Architecture |
| Version | 3.4 (Stage 4.3 Final Verified Specification) |
| Status | Stage 4.1 & 4.2 Complete (FROZEN); Stage 4.3 Architecture Verified (Ready for Final Sign-off) |
| Model | Scoped RBAC + Dynamic ABAC + Organizational Scoping + Delegated Authority |
| Backend Framework | FastAPI (Python 3.12+) |
| ORM / Database | SQLAlchemy 2.x (Typed Async) / PostgreSQL 17 |
| Related Specifications | ORGANIZATIONAL_STRUCTURE.md, ARCHITECTURE.md, ROLES_AND_RESPONSIBILITIES.md |

---

# 1. Purpose & Executive Summary

Phase 3 established the foundational identity and organizational layer:
- **Who exists in the university** (`User`, `UserProfile`, `Student`, `Staff`).
- **Which organizational entities exist** (`University`, `OrganizationalUnit` — Schools, Departments, Functional Units, Batches, Sections).
- **Authentication and session tokens** (Argon2id hashing, Access Tokens, Refresh Token rotation, JWT blacklisting).

Phase 4 establishes the **access-governance and authorization engine**:
> **What can an authenticated identity do, on which institutional resources, within which organizational boundaries, under what contextual conditions, and with whose administrative approval?**

This architecture strictly decouples institutional job titles from authorization privileges, decouples permissions from specific departments, enforces optimistic concurrency control, ensures append-only auditability, and prevents privilege escalation while preserving legitimate self-service operations.

---

# 2. Core Architectural Principles: The 5 Disjoint Layers

A fatal flaw in standard ERP designs is conflating an employee's job title with application permissions or embedding organizational departments directly into role definitions. Jeppiaar University ERP enforces a strict conceptual and relational separation between **five disjoint entities**:

```mermaid
flowchart TD
    subgraph HR_Layer["1. HR / Payroll Layer (Phase 3)"]
        A["Staff Record<br/>(Staff.designation = 'Professor')"]
    end

    subgraph Governance_Layer["2. University Governance Layer"]
        B["Institutional Appointment<br/>(e.g., 'Head of Department')<br/>Statutory Office at Org Unit"]
    end

    subgraph Security_Template_Layer["3. Security Template Layer (Phase 4 - Stage 4.1)"]
        C["Application Role<br/>(e.g., 'HOD_ROLE')<br/>Scope-Agnostic Permission Bundle"]
        P["Permissions Catalog<br/>(domain:resource:action)<br/>Risk Level: LOW, STANDARD, SENSITIVE, CRITICAL"]
        P -->|mapped via role_permissions| C
    end

    subgraph Runtime_Binding_Layer["4. Runtime Authorization Layer (Phase 4 - Stage 4.2)"]
        D["User Role Assignment<br/>(User + Role + Scope + Dates)<br/>e.g., User 101 + HOD_ROLE + Scope: Dept CSE"]
    end

    subgraph Delegation_Layer["5. Operational Delegation Layer (Phase 4 - Stage 4.4)"]
        E["Temporary Delegation<br/>(Time-bounded transfer of specific authority)"]
    end

    A -.->|held by staff| B
    B ==>|authorizes creation of| D
    C -->|assigned via| D
    D -.->|temporarily transferred via| E
```

### 2.1 Layer 1: Staff Designation (HR & Payroll Rank)
- **Definition**: The contractual rank or employment designation of an employee (e.g., *Professor*, *Associate Professor*, *Assistant Professor*, *Junior Research Fellow*, *Lab Technician*, *Registrar*).
- **Location**: Stored on `Staff.designation` in the `staff` table (Phase 3).
- **Security Rule**: **Designation NEVER grants ERP permissions.** A "Professor" does not automatically have permission to alter grades or approve leaves. Permissions belong exclusively to Application Roles.

### 2.2 Layer 2: Institutional Appointment (Statutory & Administrative Office)
- **Definition**: An official institutional office held by an employee within a specific organizational unit according to university statutes (e.g., *Head of Department of CSE*, *Dean of School of Engineering and Technology*, *Controller of Examinations*, *Director of Research*).
- **Characteristics**: Has formal appointment orders, gazette references, tenure start/end dates, and acting/substantive flags.
- **Security Rule**: Appointments mandate *which* application roles should be provisioned for a staff member, but the appointment record itself is distinct from the security token.

### 2.3 Layer 3: Application Role (Functional Security Template)
- **Definition**: An abstract, reusable template grouping fine-grained atomic permissions (e.g., `DEPARTMENT_HEAD_ROLE`, `FACULTY_ROLE`, `EXAMINATION_OFFICER_ROLE`, `STUDENT_ROLE`, `FINANCE_OFFICER_ROLE`).
- **Characteristics**:
  - **Scope-Agnostic**: A role has **no hardcoded department, school, or user**. The `DEPARTMENT_HEAD_ROLE` is defined once and reused across Computer Science, Mechanical Engineering, Civil Engineering, and MBA.
  - **Catalog of Permissions**: Contains atomic permissions mapped via `role_permissions`.
  - **Versioning**: Contains an integer `version` incremented on every change.

### 2.4 Layer 4: User Role Assignment (Scoped Runtime Binding)
- **Definition**: The active binding between an authenticated `User` and an `Application Role`, restricted to an explicit **Organizational Scope**.
- **Location**: `user_role_assignments` table (implemented in Stage 4.2).
- **Attributes**:
  - `user_id`: The central identity (protected by `RESTRICT` on delete).
  - `role_id`: The abstract role (protected by `RESTRICT` on delete).
  - `scope_type`: `UNIVERSITY`, `SCHOOL`, `DEPARTMENT`, `PROGRAM`, `BATCH`, `SECTION`, `FUNCTIONAL_UNIT`, `SELF`.
  - `scope_unit_id`: The target `OrganizationalUnit.id` (UUID), or `NULL` for `UNIVERSITY` / `SELF`.
  - `valid_from` & `valid_to`: Time-boundary for the assignment.
  - `is_active`: Operational state.
  - Complete provenance audit trail: `assigned_by_id`, `approved_by_id`, approval metadata.

### 2.5 Layer 5: Temporary Delegation (Time-Bounded Operational Authority)
- **Definition**: An authorized, temporary transfer of specific operational duties from an appointment holder to an eligible subordinate or peer (e.g., Acting HOD for 14 calendar days while the substantive HOD is on academic leave).
- **Security Invariants**:
  - Never transfers login credentials, passwords, or primary authentication tokens.
  - Confined strictly to specified permissions and explicit dates (`valid_from` to `valid_to`).
  - Does not allow sub-delegation (delegates cannot further delegate).
  - Automatically expires at `valid_to` without human intervention.
  - Immediately revocable at any time by the delegator or higher authority.

---

# 3. Permission Architecture

## 3.1 Strict Standard Naming Convention: `domain:resource:action`

All permissions across the entire Jeppiaar University ERP must strictly adhere to the colon-delimited, lowercase 3-segment standard:

$$\mathbf{domain} : \mathbf{resource} : \mathbf{action}$$

- **`domain`**: The broad functional module (e.g., `identity`, `org`, `student`, `staff`, `academic`, `exam`, `finance`, `placement`, `hostel`, `access`, `audit`).
- **`resource`**: The specific entity or aggregate root within that domain (e.g., `profile`, `unit`, `enrollment`, `attendance`, `marks`, `fee`, `role`, `assignment`).
- **`action`**: The exact operation permitted (e.g., `read`, `create`, `update`, `delete`, `mark`, `verify`, `approve`, `reject`, `publish`, `manage`, `export`, `delegate`).

*No dots (`.`), no underscores in delimiters, no arbitrary 4th or 5th levels.*

## 3.2 Canonical Action Taxonomy

| Action | Semantics & Execution Boundary |
|---|---|
| `read` | Retrieve and inspect authorized records within permitted scope. |
| `create` | Instantiate a new draft or official record within permitted scope. |
| `update` | Modify existing editable attributes of a record within permitted scope. |
| `delete` | Soft-delete or archive an eligible record (subject to retention rules). |
| `mark` | Enter operational records (e.g., marking daily student attendance). |
| `verify` | First-level administrative verification / checking of entered data. |
| `approve` | Formal statutory or administrative authorization of a workflow step. |
| `reject` | Formal rejection of a submitted request or workflow step. |
| `publish` | Make finalized records visible to students or the public (e.g., exam results). |
| `manage` | Full lifecycle management across draft, edit, and configuration states. |
| `export` | Extract data in bulk (CSV, Excel, PDF) — audited as high-sensitivity. |
| `delegate` | Grant approved operational authority to another user temporarily. |

## 3.3 Permission Risk Classification

Every permission in the ERP is categorized into one of four mandatory **Risk Levels**:

| Risk Level | Operational Meaning | Governance & Control Requirements |
|---|---|---|
| **`LOW`** | Routine self-service or informational reads. | Standard access logging; no secondary approvals; eligible for automated self-service assignment. |
| **`STANDARD`** | Day-to-day operational tasks (marking attendance, syllabus drafting, roster queries). | Scoped authorization evaluation; standard audit trail. |
| **`SENSITIVE`** | Administrative changes, student status updates, financial collections, personal identifiable information (PII). | Heightened audit logging; restricted to designated roles; periodic access certification. |
| **`CRITICAL`** | Apex statutory operations, exam result publication, tuition fee refunds, account suspensions, system role management. | **Mandatory Two-Person Quorum**; strict Separation of Duties; immediate security alerting; break-glass tracking. |

> [!NOTE]
> Risk classification influences review frequencies, approval gates, and audit severity. It is an auxiliary governance attribute and **never** a substitute for deterministic authorization policy evaluation.

## 3.4 Institutional Permission Catalog

Below is the canonical catalog of permissions enforced by the ERP:

### Domain: `access` (RBAC, Authorization & Governance)
- `access:role:read` (`STANDARD`): View role definitions and associated permission sets.
- `access:role:create` (`SENSITIVE`): Create a new configurable institutional role.
- `access:role:update` (`SENSITIVE`): Update an existing configurable role (optimistic lock protected).
- `access:role:delete` (`SENSITIVE`): Soft-deprecate an unused configurable role (RESTRICT on history).
- `access:role:manage` (`CRITICAL`): Administer system roles and critical permission mappings.
- `access:permission:read` (`LOW`): View available permissions catalog.
- `access:assignment:read` (`STANDARD`): View user role assignments.
- `access:assignment:create` (`SENSITIVE`): Assign an approved role with scope to a user.
- `access:assignment:revoke` (`SENSITIVE`): Revoke or deactivate an active user role assignment.
- `access:delegation:create` (`SENSITIVE`): Create a time-bounded operational delegation.
- `access:delegation:revoke` (`SENSITIVE`): Terminate a delegation before its scheduled expiry.

### Domain: `identity` (User Authentication & Accounts)
- `identity:user:read` (`STANDARD`): View user account identity status and profile summaries.
- `identity:user:create` (`SENSITIVE`): Provision a new user account linked to student or staff.
- `identity:user:update` (`STANDARD`): Update user profile details and contact information.
- `identity:user:activate` (`SENSITIVE`): Activate a pending user account.
- `identity:user:suspend` (`CRITICAL`): Suspend or lock a compromised user account.
- `identity:user:reinstate` (`CRITICAL`): Reinstate a suspended user account.
- `identity:password:reset` (`SENSITIVE`): Trigger an administrative password reset.

### Domain: `org` (University Hierarchy & Structure)
- `org:university:read` (`LOW`): View university profile and governance metadata.
- `org:university:update` (`CRITICAL`): Update institutional contact and charter information.
- `org:unit:read` (`LOW`): View organizational units (Schools, Departments, Centres).
- `org:unit:create` (`SENSITIVE`): Create new academic schools, departments, or units.
- `org:unit:update` (`SENSITIVE`): Update organizational unit structure and affiliations.
- `org:program:read` (`LOW`): View academic degree programs and curricula.
- `org:program:manage` (`SENSITIVE`): Create and modify degree programs and specializations.
- `org:batch:read` (`LOW`): View academic batches and sections.
- `org:batch:manage` (`STANDARD`): Create and manage student batches and section allocations.

### Domain: `student` (Student Lifecycle)
- `student:profile:read` (`STANDARD`): View student biodata, admission records, and enrollment within scope.
- `student:profile:create` (`STANDARD`): Register newly admitted students.
- `student:profile:update` (`STANDARD`): Update student demographic or guardian information.
- `student:status:update` (`SENSITIVE`): Transition student lifecycle (Active, Suspended, Graduated, Alumnus).
- `student:record:export` (`SENSITIVE`): Export student rosters and institutional records.

### Domain: `staff` (Staff & Faculty Records)
- `staff:profile:read` (`STANDARD`): View staff employment details and institutional records.
- `staff:profile:create` (`SENSITIVE`): Onboard new academic or administrative staff members.
- `staff:profile:update` (`STANDARD`): Update staff designations, department allocations, qualifications.
- `staff:status:update` (`CRITICAL`): Transition staff employment status (Active, On Leave, Relieved).

### Domain: `academic` (Curriculum, Timetable & Attendance)
- `academic:course:read` (`LOW`): View course catalogs, syllabi, and prerequisites.
- `academic:course:manage` (`STANDARD`): Define and update course specifications and credit schemas.
- `academic:timetable:read` (`LOW`): View academic schedules and room allocations.
- `academic:timetable:manage` (`STANDARD`): Generate and update semester class timetables.
- `academic:attendance:read` (`STANDARD`): View student attendance percentages and session logs.
- `academic:attendance:mark` (`STANDARD`): Record daily classroom or laboratory attendance.
- `academic:attendance:verify` (`STANDARD`): Verify and correct flagged attendance discrepancies.
- `academic:attendance:approve` (`SENSITIVE`): Departmental approval of semester attendance condonation.

### Domain: `exam` (Examinations, Evaluation & Results)
- `exam:schedule:read` (`LOW`): View examination timetables and seating plans.
- `exam:schedule:manage` (`STANDARD`): Create and publish university examination schedules.
- `exam:hall:allocate` (`STANDARD`): Allocate examination halls, invigilators, and seating matrices.
- `exam:paper:manage` (`CRITICAL`): Manage examination question paper authoring and secure vaults.
- `exam:marks:enter` (`STANDARD`): Enter continuous assessment or end-semester raw marks.
- `exam:marks:verify` (`STANDARD`): Scrutinize and verify entered marks against physical scripts.
- `exam:marks:approve` (`SENSITIVE`): Departmental or board-level sign-off on semester marks.
- `exam:results:process` (`SENSITIVE`): Execute grading algorithms, GPA/CGPA calculations.
- `exam:results:publish` (`CRITICAL`): Officially publish results to student portals.
- `exam:revaluation:manage` (`STANDARD`): Process revaluation and script photocopy requests.

### Domain: `finance` (Tuition Fees, Payroll & Transactions)
- `finance:fee:read` (`STANDARD`): View student fee structures, dues, and payment ledgers.
- `finance:fee:create` (`SENSITIVE`): Configure academic fee structures and instalment slabs.
- `finance:fee:collect` (`STANDARD`): Issue receipts and record offline/online fee collections.
- `finance:fee:verify` (`STANDARD`): Reconcile bank statements and merchant gateway settlements.
- `finance:fee:refund` (`CRITICAL`): Authorize and disburse tuition or hostel fee refunds.
- `finance:waiver:approve` (`CRITICAL`): Sanction scholarships, concessions, or fee waivers.

### Domain: `audit` (Compliance & Security Monitoring)
- `audit:log:read` (`SENSITIVE`): Inspect system security, authentication, and authorization logs.
- `audit:log:export` (`CRITICAL`): Export tamper-evident audit trails for regulatory compliance.

---

# 4. Role Model & Governance

## 4.1 System Roles vs. Configurable Roles

The ERP recognizes two distinct categories of roles:

| Dimension | System Roles (`is_system = True`) | Configurable Roles (`is_system = False`) |
|---|---|---|
| **Origin** | Seeded during database initialization. | Created by authorized administrators via API. |
| **Immutability** | `code`, core permissions, and status cannot be modified via standard APIs. | Name, description, status, and permissions can be updated. |
| **Deletability** | Hard deletion and deactivation are strictly prohibited. | Can be soft-deprecated if unused. |
| **Use Cases** | Foundational roles (`SYSTEM_ADMIN`, `REGISTRAR`, `DEAN`, `HOD`, `FACULTY`, `STUDENT`). | Ad-hoc committees, NIRF Task Force, Cultural Fest Coordinators. |

## 4.2 System-Role Protection & Break-Glass Protocol

To prevent catastrophic system lockout or privilege stripping:
1. **API Guard**: Any `PUT /api/v1/access-control/roles/{id}` or `DELETE /api/v1/access-control/roles/{id}` targeting an `is_system = True` role must immediately fail with `403 Forbidden` (`SystemRoleProtectedError`).
2. **Break-Glass Mechanism**: Modifying a system role's baseline permissions requires:
   - A dedicated break-glass administrative credential with multi-factor quorum.
   - Dual authorization (two administrators signing the request).
   - An immutable incident ticket reference.
   - An alert sent to the Registrar and Internal Audit cell.
3. **Last Administrator Protection**: The ERP prohibits the revocation, deactivation, or demotion of the final remaining active account holding `SYSTEM_ADMIN` / `access:role:manage` with `UNIVERSITY` scope. Any transaction that would reduce the active apex administrator count to zero is rejected at the database/service layer (`LastAdministratorProtectionError`).

## 4.3 Configurable Role Lifecycle

Configurable roles move through a formal governance lifecycle:

```mermaid
stateDiagram-v2
    [*] --> DRAFT: Created by Admin
    DRAFT --> ACTIVE: Approved & Published
    ACTIVE --> DEPRECATED: Flagged for Sunset
    DEPRECATED --> ARCHIVED: No Active Assignments
    DEPRECATED --> ACTIVE: Re-activated
    ARCHIVED --> [*]
```

- **DRAFT**: Being composed; cannot be assigned to users.
- **ACTIVE**: Available for assignment to users within permitted organizational scopes.
- **DEPRECATED**: Existing assignments continue until expiration, but no new assignments can be created.
- **ARCHIVED**: Completely deactivated and retired; preserved purely for historical audit.

## 4.4 Append-Only Role Version History

Every modification to a role (whether updating description, toggling status, or modifying its permission mappings) must write an immutable record to `role_version_history`:
- `id`: Unique history record ID (UUID).
- `role_id`: The role being tracked (Foreign Key with `ondelete="RESTRICT"`).
- `version`: The integer version number of the role resulting from this mutation.
- `name`: Role name at this version.
- `description`: Role description at this version.
- `status`: Role status (`DRAFT`, `ACTIVE`, `DEPRECATED`, `ARCHIVED`).
- `permissions_snapshot`: JSONB array of strings containing the exact sorted permission codes attached at this version (e.g., `["student:profile:read", "student:profile:create"]`).
- `change_type`: Reason for event (`CREATED`, `METADATA_UPDATED`, `PERMISSIONS_UPDATED`, `STATUS_CHANGED`, `PERMISSIONS_SEEDED`).
- `changed_by_id`: User ID of the administrator making the mutation (UUID).
- `changed_at`: Timestamp with timezone (`DateTime(timezone=True)`).
- `change_reason`: Mandatory explanation provided by the administrator.

## 4.5 Optimistic Concurrency Control (OCC)

To prevent race conditions and lost updates when multiple administrators manage roles simultaneously:
1. The `roles` table maintains a `version: int` column (default = 1).
2. Any client updating a role must supply the `current_version` they read.
3. The database update executes atomically:
   ```sql
   UPDATE roles 
   SET name = :name, description = :description, version = version + 1, updated_at = NOW()
   WHERE id = :role_id AND version = :current_version;
   ```
4. If the update affects 0 rows, another administrator has updated the role in the interim. The service immediately rolls back and raises `409 Conflict` (`OptimisticLockException`), directing the client to reload the latest state before retrying.

## 4.6 Anti-Cascading Deletion Policy & Phase 3 Zero-Cascade Alignment

- Deleting roles that have historical assignments or version records is **strictly forbidden**.
- Foreign keys on `role_version_history.role_id` and `user_role_assignments.role_id` are configured with `ondelete="RESTRICT"`.
- Foreign key on `user_role_assignments.user_id` is configured with `ondelete="RESTRICT"`. Hard deletion of a user who has held role assignments is blocked; historical audit trails are permanently preserved.
- While `role_permissions` join table uses `ondelete="CASCADE"` for active mappings, **every mutation to `role_permissions` must FIRST create an immutable snapshot in `role_version_history` within the exact same database transaction**.
- The service layer strictly rejects hard-delete requests for roles, steering administrators to soft deprecation (`status = "DEPRECATED"`).

---

# 5. Organizational Scope Architecture (Stage 4.2 Foundation)

## 5.1 Decoupling Scope from Role Definitions

Organizational scope is **not an attribute of a Role**. A Role is an abstract capability bundle. Scope belongs strictly to the **`UserRoleAssignment`**:

```mermaid
classDiagram
    class Role {
        +UUID id
        +string code
        +string name
        +bool is_system
        +int version
    }

    class UserRoleAssignment {
        +UUID id
        +UUID user_id
        +UUID role_id
        +ScopeType scope_type
        +UUID scope_unit_id
        +DateTime valid_from
        +DateTime valid_to
        +bool is_active
    }

    class OrganizationalUnit {
        +UUID id
        +string code
        +string unit_type
        +UUID parent_unit_id
    }

    Role "1" <-- "many" UserRoleAssignment : specifies role
    OrganizationalUnit "0..1" <-- "many" UserRoleAssignment : bounds scope to
```

## 5.2 Supported Scope Types

| Scope Type | Scope Unit ID Value | Operational Access Boundary |
|---|---|---|
| `UNIVERSITY` | `NULL` | Entire institution across all schools and departments. |
| `SCHOOL` | `UUID` of School | The assigned School and all Departments under it. |
| `DEPARTMENT` | `UUID` of Department | The assigned Department, its programs, batches, and sections. |
| `PROGRAM` | `UUID` of Program Unit | The assigned Degree Program (e.g., B.Tech Cyber Security). |
| `BATCH` | `UUID` of Batch Unit | The assigned Student Cohort (e.g., 2023–2027 Batch). |
| `SECTION` | `UUID` of Section Unit | The assigned Class Section (e.g., Section A). |
| `FUNCTIONAL_UNIT`| `UUID` of Unit | The assigned functional unit (e.g., COE, IQAC, Placement Cell).|
| `SELF` | `NULL` | Restricted exclusively to the user's own identity records. |

## 5.3 Formalized Scope Inheritance Rules

Downward scope inheritance must not be treated as a blanket recursive tree traversal. The ERP enforces explicit inheritance rules across organizational boundaries:

```mermaid
flowchart TD
    subgraph Academic_Hierarchy["Academic Line Hierarchy (Inheritance Permitted)"]
        U["University"] --> S["School (e.g., SET)"]
        S --> D["Department (e.g., CSE)"]
        D --> P["Program (e.g., B.Tech Cyber)"]
        P --> B["Batch (e.g., 2023-2027)"]
        B --> SEC["Section (e.g., Section A)"]
    end

    subgraph Functional_Units["Statutory & Functional Units (No Automatic Inheritance)"]
        COE["Office of COE"]
        FIN["Internal Finance"]
        IQAC["IQAC Cell"]
        MED["Health & Counselling"]
    end

    U -.->|requires explicit scoped assignment| COE
    U -.->|requires explicit scoped assignment| FIN
    S -.x|INHERITANCE BLOCKED| COE
    D -.x|INHERITANCE BLOCKED| FIN
```

### Explicit Inheritance Rules:
1. **Academic Line Hierarchy (`ACADEMIC_LINE`)**:
   - Downward inheritance applies **only** along the direct parental chain: `University` $\to$ `School` $\to$ `Department` $\to$ `Program` $\to$ `Batch` $\to$ `Section`.
   - A Dean with `SCHOOL` scope on School of Engineering & Technology (SET) automatically inherits supervisory access (`read`, `verify`) to Department of CSE, Mech, and Civil under SET.
2. **Exclusion of Functional and Statutory Units (`FUNCTIONAL_UNIT`)**:
   - Central functional units (e.g., Office of COE, Internal Finance, IQAC, Placement Cell, Health Centre) **do not inherit from Schools or Departments, nor do Schools or Departments inherit from them**.
   - A Dean or HOD does NOT gain access to examination question vaults or university refund ledgers simply by virtue of school/department hierarchy. Access requires an explicit, separate `FUNCTIONAL_UNIT` scoped role assignment.
3. **Explicit Matrix Relationships (`OrganizationalRelationship`)**:
   - Matrix and coordination relationships between units (modeled in Phase 3 `organizational_relationships`) do **not** confer automatic hierarchical access. Cross-unit collaboration requires either a dedicated assignment or a specifically evaluated relationship policy check.
4. **Inheritance Restrictions on Sensitive Categories**:
   - Certain sensitive categories (e.g., psychological counselling notes, malpractice committee deliberations, sexual harassment inquiry files) **explicitly disable downward inheritance**. A Dean cannot view confidential student counselling notes even within their own school unless explicitly assigned as a committee member.
5. **Resource Ownership Precedence**:
   - For granular operational actions (e.g., entering attendance or continuous assessment marks), **explicit resource ownership takes precedence** over hierarchical inheritance. A faculty member assigned to Course Section A marks attendance; a Dean or HOD has oversight visibility (`academic:attendance:read`, `academic:attendance:verify`) but cannot overwrite attendance records without an authorized delegation or administrative override workflow.
6. **Independence of Multiple Assignments**:
   - When a user holds multiple active assignments (e.g., Faculty at Department CSE and Examination Coordinator at School level), the assignments are evaluated independently as separate authorization contexts. Privileges from the School-level assignment **never bleed** into unauthorized departments, and departmental restrictions do not limit authorized school-level actions.

---

# 6. Security Invariants & Access Governance Guardrails

## 6.1 Protection Against Self-Privilege Escalation

A critical security vulnerability in enterprise systems is an administrator granting themselves elevated privileges or expanding their own organizational scope.

### Separation of Legitimate Self-Service vs. Privileged Escalation
The system strictly distinguishes between:
1. **Self-Service / Personal Scope Operations** (`SELF` Scope):
   - Legitimate operations on a user's own profile (e.g., updating personal phone number, changing account password, viewing personal academic transcripts, checking fee payment status).
   - In these operations, $\mathbf{actor\_id} == \mathbf{target\_user\_id}$ is **expected, valid, and permitted** when the user's role assignment contains the appropriate self-service permission.
2. **Privileged Authorization Operations**:
   - Role creation, modification, or deactivation (`access:role:*`).
   - Role assignment creation, modification, or revocation (`access:assignment:*`).
   - Scope unit expansion or elevation.
   - Approval of access requests or delegation grants.
   - Permission grant/revocation on roles held by the actor.

### The Refined Anti-Self-Escalation Invariant:
$$\forall \text{ op} \in \mathbf{PrivilegedAuthorizationOperations}: \quad \mathbf{actor\_id} \neq \mathbf{target\_user\_id}$$

1. **Role Assignment Prohibition**: An administrator cannot create, modify, or extend a role assignment for their own user account.
2. **Scope Expansion Prohibition**: An administrator cannot broaden their own organizational scope unit.
3. **Approval Prohibition**: An administrator cannot approve an access request, role change, or delegation in which they are the requester or beneficiary.
4. **Service-Layer Enforcement**:
   ```python
   if operation_type in PRIVILEGED_AUTHORIZATION_OPERATIONS and target_user_id == current_user.id:
       logger.security_alert(
           "Self-privilege escalation attempt detected and blocked",
           actor_id=current_user.id,
           target_role=assignment_data.role_id,
           operation=operation_type,
       )
       raise SelfPrivilegeEscalationError(
           "Administrators are strictly prohibited from modifying their own roles, scopes, or authorization grants."
       )
   ```
5. **Violation Consequence**: Rejection with `403 Forbidden` and immediate recording in the security audit ledger.

## 6.2 Privileged Permission Containment & Two-Person Approval Model

### The Containment Rule
An administrator cannot grant any role or permission that they do not personally hold in active status. An administrator with departmental authority cannot provision university-wide authority.

### Two-Person Approval Data Requirements
Operations involving `CRITICAL` permissions (e.g., `access:role:manage`, `exam:results:publish`, `finance:fee:refund`, `identity:user:suspend`) require a **Two-Person Quorum**.

To satisfy governance without relying on an oversimplified single column, Phase 4 defines the comprehensive approval data model:
- `requester_id`: UUID, FK to `users.id` (Who initiated the operation/request).
- `recommender_id`: Optional[UUID], FK to `users.id` (E.g., Department Head endorsing the request).
- `approver_id`: UUID, FK to `users.id` (Statutory institutional authority who sanctioned the operation).
- `execution_identity_id`: UUID, FK to `users.id` (The system agent or administrator who executed the change).
- `approval_status`: Enum (`DRAFT`, `PENDING_REVIEW`, `RECOMMENDED`, `APPROVED`, `REJECTED`, `EXPIRED`, `CANCELLED`).
- `requested_at`: `DateTime(timezone=True)`.
- `decided_at`: Optional[`DateTime(timezone=True)`].
- `enacted_at`: Optional[`DateTime(timezone=True)`].
- `justification`: `Text` (Mandatory explanation for institutional records).
- `rejection_reason`: Optional[`Text`].
- `sod_validation_passed`: `Boolean` (True if Separation of Duties check found no toxic combinations).
- `sod_conflict_notes`: Optional[`Text`].

> [!IMPORTANT]
> **Phase Boundary Principle**: Phase 4 establishes the authorization constraints, data model entities, and verification gates for two-person approvals. The configurable multi-stage workflow engine (routing matrices, notification dispatch, conditional escalation) is implemented in **Phase 5 (Workflows & Business Processes)**.

## 6.3 Separation of Duties (SoD) Incompatible Permissions

The ERP prevents toxic combinations of permissions from being granted to the same user:

| Permitted Primary Action | Incompatible Secondary Action | Rationale |
|---|---|---|
| `exam:marks:enter` | `exam:marks:verify` | An examiner cannot independently verify their own entered marks. |
| `exam:marks:verify` | `exam:results:publish` | A verifier cannot publish results without external sign-off. |
| `finance:fee:collect` | `finance:fee:refund` | A cashier cannot issue cash refunds without independent approval. |
| `student:profile:create` | `student:status:update` | Registrar desk cannot unilaterally graduate or expel students. |

## 6.4 Immediate Revocation, Source of Truth & Cache Invalidation

1. **Database as Single Source of Truth**:
   - Access decisions are evaluated against live database records (or an invalidable sub-second distributed cache).
   - JWT tokens represent **Identity Claims**, not unrevokable permission grants. Long-lived JWT tokens must **NEVER** be treated as the final source of permissions.
2. **Immediate Revocation Guarantee**:
   - Revoking a `UserRoleAssignment` or deactivating a `User` takes effect immediately. The very next incoming API request reflects the revocation.
3. **Cache Invalidation Protocol**:
   - Any mutation to a role, role permissions, or user assignment synchronously evicts all cached authorization entries for the affected identities.
4. **Field-Level Authorization**:
   - Confidential attributes (e.g., Aadhaar number, PAN number, salary breakdown, psychiatric counselling notes) are guarded by field-level serialization policies evaluated after general endpoint authorization.

## 6.5 Controlled, Versioned & Idempotent Seeding Architecture

### Prohibition of Lifespan / Startup Seeding
Permission seeding must **NEVER** run automatically during FastAPI application startup (`lifespan` handler):
- Runtime startup seeding causes race conditions across multiple Gunicorn/Uvicorn workers.
- It masks database migration failures and slows container restart times.
- It pollutes test execution and breaks test database isolation.

### Seeding Specification
- Seeding is executed exclusively through a controlled CLI command or explicit migration script:
  ```powershell
  python -m app.platform.access_control.seed
  ```
- **Idempotency Guarantee**:
  - Checks if permission exists by `code`. If exists, updates `description`, `display_name`, and `risk_level`; if not, inserts new row.
  - Checks if system role exists by `code`. If exists, synchronizes core permission mappings; if not, inserts role at `version = 1`.
  - Never deletes unreferenced permissions or custom roles automatically.
  - Can be run 100 times sequentially without altering IDs, generating duplicates, or changing active user assignments.

---

# 7. Database Architecture & Data Models

## 7.1 Entity-Relationship Overview

```mermaid
erDiagram
    users ||--o{ user_role_assignments : has
    roles ||--o{ user_role_assignments : assigned_as
    roles ||--o{ role_permissions : contains
    permissions ||--o{ role_permissions : mapped_to
    roles ||--o{ role_version_history : versioned_in
    organizational_units ||--o{ user_role_assignments : scopes
    users ||--o{ delegations : delegator
    users ||--o{ delegations : delegatee

    roles {
        uuid id PK
        string code UK
        string name
        string description
        string status
        boolean is_system
        int version
        datetime created_at
        datetime updated_at
    }

    permissions {
        uuid id PK
        string code UK
        string domain
        string resource
        string action
        string display_name
        string description
        string risk_level
        boolean is_active
        datetime created_at
    }

    role_permissions {
        uuid id PK
        uuid role_id FK
        uuid permission_id FK
        datetime granted_at
        uuid granted_by_id FK
    }

    role_version_history {
        uuid id PK
        uuid role_id FK
        int version
        string name
        string description
        string status
        jsonb permissions_snapshot
        string change_type
        uuid changed_by_id FK
        datetime changed_at
        string change_reason
    }

    user_role_assignments {
        uuid id PK
        uuid user_id FK
        uuid role_id FK
        string scope_type
        uuid scope_unit_id FK
        datetime valid_from
        datetime valid_to
        string status
        uuid assigned_by_id FK
        uuid approved_by_id FK
    }

    delegations {
        uuid id PK
        uuid delegator_id FK
        uuid delegatee_id FK
        uuid role_id FK
        string scope_type
        uuid scope_unit_id FK
        datetime valid_from
        datetime valid_to
        string status
        string reason
    }
```

## 7.2 Stage 4.1 Models (The Role & Permission Registry)

### 1. `Permission` Model (`permissions`)
```python
class Permission(AuditBaseModel):
    """
    Atomic authorization primitive representing a discrete operation.
    Enforces domain:resource:action naming convention and risk classification.
    """
    __tablename__ = "permissions"
    __table_args__ = (
        UniqueConstraint("code", name="uq_permissions_code"),
        Index("ix_permissions_domain_resource", "domain", "resource"),
        Index("ix_permissions_risk_level", "risk_level"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    # Strictly domain:resource:action (e.g., student:profile:read)
    domain: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    resource: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    action: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    display_name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    risk_level: Mapped[str] = mapped_column(String(20), default="STANDARD", nullable=False, index=True)
    # Risk Levels: LOW, STANDARD, SENSITIVE, CRITICAL
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    # Relationships
    role_associations: Mapped[List["RolePermission"]] = relationship(
        back_populates="permission",
        cascade="all, delete-orphan",
    )
```

### 2. `Role` Model (`roles`)
```python
class Role(AuditBaseModel):
    """
    Scope-agnostic collection of permissions.
    Maintains an integer version for Optimistic Concurrency Control (OCC).
    """
    __tablename__ = "roles"
    __table_args__ = (
        UniqueConstraint("code", name="uq_roles_code"),
    )

    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False, index=True)
    # Statuses: DRAFT, ACTIVE, DEPRECATED, ARCHIVED
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    # System roles cannot be deleted or stripped of core permissions
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    # Optimistic locking counter

    # Relationships
    permissions_association: Mapped[List["RolePermission"]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
    )
    version_history: Mapped[List["RoleVersionHistory"]] = relationship(
        back_populates="role",
        passive_deletes="all",  # RESTRICT delete enforcement
        order_by="RoleVersionHistory.version.desc()",
    )
    assignments: Mapped[List["UserRoleAssignment"]] = relationship(
        back_populates="role",
        passive_deletes="all",  # RESTRICT delete enforcement
    )
```

### 3. `RolePermission` Model (`role_permissions`)
```python
class RolePermission(AuditBaseModel):
    """
    Many-to-many join table mapping permissions to roles with provenance metadata.
    Mutations strictly require an append-only snapshot in role_version_history in the same transaction.
    """
    __tablename__ = "role_permissions"
    __table_args__ = (
        UniqueConstraint("role_id", "permission_id", name="uq_role_permission"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    permission_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("permissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    granted_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    # Relationships
    role: Mapped["Role"] = relationship(back_populates="permissions_association")
    permission: Mapped["Permission"] = relationship(back_populates="role_associations")
```

### 4. `RoleVersionHistory` Model (`role_version_history`)
```python
class RoleVersionHistory(AuditBaseModel):
    """
    Append-only audit ledger recording every mutation to a role.
    Guarantees forensic compliance and historical role reconstruction.
    """
    __tablename__ = "role_version_history"
    __table_args__ = (
        UniqueConstraint("role_id", "version", name="uq_role_version_history_version"),
        Index("ix_role_version_history_role_version", "role_id", "version"),
    )

    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False)
    permissions_snapshot: Mapped[List[str]] = mapped_column(JSONB, nullable=False)
    # Sorted JSONB array of strings: ["student:profile:read", "student:profile:update"]
    change_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # Types: CREATED, METADATA_UPDATED, PERMISSIONS_UPDATED, STATUS_CHANGED, SEEDED
    changed_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    change_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    role: Mapped["Role"] = relationship(back_populates="version_history")
```

## 7.3 Stage 4.2 Preparation Contract (`UserRoleAssignment`)

```python
class UserRoleAssignment(AuditBaseModel):
    """
    Active binding connecting a User to a Role bounded by an Organizational Scope.
    Implemented in Stage 4.2.
    """
    __tablename__ = "user_role_assignments"
    __table_args__ = (
        Index("ix_user_role_assignment_active", "user_id", "role_id", "status"),
        Index("ix_user_role_assignment_scope", "scope_type", "scope_unit_id"),
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=False,
        index=True,
    )
    role_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("roles.id", ondelete="RESTRICT"),  # Zero-cascade safety
        nullable=False,
        index=True,
    )
    scope_type: Mapped[str] = mapped_column(String(50), default="PERSONAL", nullable=False, index=True)
    # Types: UNIVERSITY, SCHOOL, DEPARTMENT, PROGRAM, BATCH, SECTION, FUNCTIONAL_UNIT, PERSONAL
    scope_unit_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("organizational_units.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_to: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(50), default="ACTIVE", nullable=False, index=True)
    # Statuses: ACTIVE, INACTIVE, REVOKED, EXPIRED

    assigned_by_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    revocation_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Relationships
    user: Mapped["User"] = relationship(foreign_keys=[user_id])
    role: Mapped["Role"] = relationship(back_populates="assignments")
    scope_unit: Mapped[Optional["OrganizationalUnit"]] = relationship(foreign_keys=[scope_unit_id])
```

---

# 8. Stage 4.1 Detailed Implementation Plan: Role & Permission Architecture

Stage 4.1 implements the central Role and Permission registry, versioning engine, and idempotent seeding.

## 8.1 Package Organization
```text
backend/app/platform/access_control/
├── __init__.py
├── models.py          # Permission (with risk_level), Role (with OCC version), RolePermission, RoleVersionHistory
├── schemas.py         # Pydantic v2 schemas for Roles, Permissions, Version History
├── repositories.py    # PermissionRepository, RoleRepository, RoleVersionHistoryRepository
├── services.py        # RoleService, PermissionService (Atomic OCC, guards, history)
├── seed.py            # Idempotent permission and system role seeder script
├── router.py          # REST endpoints for Roles and Permissions
├── exceptions.py      # AccessControlException, OptimisticLockException, SystemRoleProtectedError
└── events.py          # Audit event emitters for role mutations
```

## 8.2 Pydantic v2 Schemas (DTO Contracts)

### Permission Schemas
```python
class PermissionBase(BaseModel):
    code: str = Field(..., pattern=r"^[a-z]+:[a-z]+:[a-z]+$", example="student:profile:read")
    domain: str
    resource: str
    action: str
    display_name: str
    description: Optional[str] = None
    risk_level: str = Field(default="STANDARD", pattern=r"^(LOW|STANDARD|SENSITIVE|CRITICAL)$")

class PermissionCreate(PermissionBase):
    pass

class PermissionResponse(PermissionBase):
    id: uuid.UUID
    is_active: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)
```

### Role Schemas
```python
class RoleCreate(BaseModel):
    code: str = Field(..., pattern=r"^[A-Z0-9_]+$", example="LAB_COORDINATOR_ROLE")
    name: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = None
    permission_codes: List[str] = Field(default_factory=list)

class RoleUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[str] = None
    current_version: int = Field(..., description="Expected current version for OCC")
    change_reason: str = Field(..., min_length=5, description="Audit reason for role change")

class RolePermissionUpdate(BaseModel):
    permission_codes: List[str] = Field(..., description="Complete target set of permission codes")
    current_version: int = Field(..., description="Expected current version for OCC")
    change_reason: str = Field(..., min_length=5, description="Audit reason for permission change")

class RoleResponse(BaseModel):
    id: uuid.UUID
    code: str
    name: str
    description: Optional[str]
    status: str
    is_system: bool
    version: int
    permissions: List[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)

class RoleVersionHistoryResponse(BaseModel):
    id: uuid.UUID
    role_id: uuid.UUID
    version: int
    name: str
    description: Optional[str]
    status: str
    permissions_snapshot: List[str]
    change_type: str
    changed_by_id: Optional[uuid.UUID]
    changed_at: datetime
    change_reason: Optional[str]
    model_config = ConfigDict(from_attributes=True)
```

## 8.3 REST API Endpoints Contract

All endpoints are registered under `/api/v1/access-control`:

| Method | Endpoint | Request Body | Description |
|---|---|---|---|
| `GET` | `/permissions` | None | List all available permissions (filterable by `domain`, `action`, `risk_level`, `is_active`). |
| `POST` | `/permissions` | `PermissionCreate` | Register a new permission (governance administrator only). |
| `GET` | `/roles` | None | List roles (filterable by `status`, `is_system`). |
| `POST` | `/roles` | `RoleCreate` | Create a new configurable role (initializes at `version = 1`). |
| `GET` | `/roles/{role_id}` | None | Get detailed role data including active permissions. |
| `PUT` | `/roles/{role_id}` | `RoleUpdate` | Update role metadata (enforces OCC via `current_version`). |
| `PUT` | `/roles/{role_id}/permissions` | `RolePermissionUpdate` | Update role permissions (enforces OCC and records history). |
| `GET` | `/roles/{role_id}/history` | None | Retrieve append-only version history for the specified role. |
| `DELETE` | `/roles/{role_id}` | None | Soft-deprecate a configurable role (`RESTRICT` on active history/assignments). |

## 8.4 Service Layer Business Logic & Invariants

1. **System-Role Guard**:
   ```python
   if role.is_system:
       raise SystemRoleProtectedError(f"System role '{role.code}' cannot be modified or deleted via standard APIs.")
   ```
2. **Optimistic Concurrency Control Check**:
   ```python
   if role.version != update_data.current_version:
       raise OptimisticLockException(
           f"Role version conflict: expected version {update_data.current_version}, but current version is {role.version}."
       )
   ```
3. **Atomic Transaction & History Appending**:
   Within a single `session.begin_nested()`:
   - Synchronize permissions join table.
   - Increment `role.version = role.version + 1`.
   - Insert new row into `role_version_history` capturing `permissions_snapshot`, `changed_by_id`, `change_reason`.
   - Commit transaction.

## 8.5 Idempotent Seeding Architecture (`seed.py`)

A canonical file `seed.py` defines:
1. `CANONICAL_PERMISSIONS`: List of dicts representing all foundational permissions (`domain:resource:action`, with `risk_level`).
2. `CANONICAL_SYSTEM_ROLES`: List of dicts representing system roles (`SYSTEM_ADMIN`, `REGISTRAR`, `DEAN`, `HOD`, `FACULTY`, `STUDENT`) with their standard permission codes.

Execution logic:
```python
async def seed_access_control(session: AsyncSession, system_user_id: uuid.UUID) -> SeedResult:
    # 1. Upsert permissions (insert new, update description & risk_level if changed)
    # 2. Upsert system roles (insert new with is_system=True, version=1)
    # 3. Synchronize system role permissions without deleting custom assignments
    # 4. Write initial version history for newly seeded roles
    # 5. Commit and return counts (permissions_seeded, roles_seeded)
```

## 8.6 Stage 4.1 Comprehensive Test Suite (10 Test Categories)

Stage 4.1 testing will implement `backend/tests/test_stage41_roles_permissions.py` covering:

1. **Permission Catalog Integrity**: Verify permissions adhere strictly to `domain:resource:action` regex and valid `risk_level`.
2. **Role Creation & Version Initialization**: Creating a configurable role initializes `version = 1` and creates a corresponding record in `role_version_history`.
3. **Optimistic Concurrency Control (OCC) Verification**:
   - Two concurrent workers attempt to update the same role with `current_version = 1`.
   - First worker succeeds (`version -> 2`).
   - Second worker receives `409 Conflict` (`OptimisticLockException`).
4. **Append-Only History Preservation**:
   - Mutating a role 3 times produces exactly 4 sequential history records (`version` 1, 2, 3, 4).
   - Validates that `permissions_snapshot` correctly captures the state at each version.
5. **System-Role Protection**:
   - Attempting to update or delete `is_system = True` role (`SYSTEM_ADMIN`, `REGISTRAR`) returns `403 Forbidden`.
6. **Anti-Cascading Deletion Enforcement**:
   - Attempting to issue a hard delete against a role with version history fails with foreign key `RESTRICT`.
7. **Inactive Permission Resolution**:
   - Marking a permission `is_active = False` removes it from active role resolution.
8. **Inactive Role Resolution**:
   - A role in `DEPRECATED` or `ARCHIVED` status cannot be assigned to new users.
9. **Protection Against Privileged Self-Escalation**:
   - An administrator attempting to assign a role to their own user account (`actor_id == user_id`) is rejected with `403 Forbidden`, while self-service profile updates are permitted.
10. **Idempotent Seeder Verification**:
    - Running `seed_access_control` twice results in identical database counts with 0 duplicate rows and 0 errors.

---

# 9. Phase 4 Six-Stage Roadmap

The approved six-stage roadmap for Phase 4 is preserved in its entirety:

```mermaid
flowchart LR
    S1["Stage 4.1<br/>Role & Permission<br/>Registry"] --> S2["Stage 4.2<br/>Organizational Scope<br/>Management"]
    S2 --> S3["Stage 4.3<br/>Attribute-Based &<br/>Contextual Auth (ABAC)"]
    S3 --> S4["Stage 4.4<br/>Separation of Duties<br/>& Delegated Authority"]
    S4 --> S5["Stage 4.5<br/>Central Auth Engine<br/>& FastAPI Enforcer"]
    S5 --> S6["Stage 4.6<br/>Governance, Verification<br/>& Integration Testing"]
```

### Stage 4.1 — Role & Permission Registry *(Current Implementation Focus)*
- **Responsibility Boundary**: Pure role and permission catalog management, OCC versioning, append-only history, idempotent seed engine, system role protection.
- **Entities**: `Permission` (with `risk_level`), `Role`, `RolePermission`, `RoleVersionHistory`.

### Stage 4.2 — Organizational Scope Management
- **Responsibility Boundary**: Complete scoped role assignments and organizational scope resolution engine.
- **Entities**: `UserRoleAssignment` (with zero-cascade `RESTRICT` FKs), scope hierarchy traversal engine (Academic Line vs. Functional Units), multiple assignments resolver.

### Stage 4.3 — Attribute-Based & Contextual Authorization (ABAC)
- **Responsibility Boundary**: Resource ownership validation, temporal conditions (academic calendar windows, marks entry deadlines), environmental attributes.

### Stage 4.4 — Separation of Duties & Delegated Authority
- **Responsibility Boundary**: Two-person approval data model implementation, `Delegation` model, time-bounded operational transfer, SoD conflict detection matrix.

### Stage 4.5 — Central Authorization Engine & Enforcement Layer
- **Responsibility Boundary**: Unified FastAPI dependency (`require_permission`), high-performance policy evaluation pipeline, database query scope filters, cache invalidation hooks.

### Stage 4.6 — Governance, Verification & Integration
- **Responsibility Boundary**: Periodic access certification workflows, tamper-evident authorization audit logs, full university end-to-end integration test suite.

---

# 10. Audit, Compliance, & Acceptance Criteria

### Stage 4.1 Acceptance Criteria
1. All permissions follow `domain:resource:action` format strictly and include a valid `risk_level` (`LOW`, `STANDARD`, `SENSITIVE`, `CRITICAL`).
2. System roles cannot be modified or deleted through standard endpoints.
3. Every role mutation writes an immutable row to `role_version_history`.
4. Stale role updates trigger `409 Conflict` via Optimistic Concurrency Control.
5. Foreign key `RESTRICT` prevents cascading deletion of roles and role history.
6. Privileged self-escalation attempts are unconditionally rejected while self-service profile operations are preserved.
7. Seeding can be run repeatedly without duplicating permissions or system roles.
8. All automated test scenarios pass cleanly with 100% compliance.
9. Zero regressions across existing Phase 2 and Phase 3 test suites.
*Status: COMPLETED & FROZEN (11/11 tests passing).*

### Stage 4.2 Acceptance Criteria
1. Scope is decoupled from roles and anchored on `UserRoleAssignment`.
2. Hierarchical downward inheritance operates strictly along the authoritative `ACADEMIC_LINE` (`University` -> `School` -> `Department` -> `Program` -> `Batch` -> `Section`).
3. Functional units (`COE`, `Finance`, `IQAC`, `Placement`) are strictly isolated and do not inherit from or into academic schools.
4. Concurrency-safe row-level locking (`SELECT ... FOR UPDATE`) guarantees Last Administrator Protection against simultaneous revocations.
5. Temporal assignment boundaries automatically exclude expired or future-dated assignments.
6. Anti-self-escalation prevents self-assignment and self-revocation with `403 Forbidden`.
7. Scope query endpoints (`/assignments`, `/effective-scopes`) prevent IDOR and information leakage.
8. All foreign keys enforce zero-cascade deletion (`RESTRICT`).
*Status: COMPLETED & FROZEN (15/15 tests passing, 144/144 full suite passing).*

### Stage 4.3 Acceptance Criteria (Version 3.4 Final Verified)
1. Declarative policies are governed by a strictly validated, versioned Policy DSL (rejection of arbitrary code, eval, or unknown operators).
2. Attribute Registry centrally governs all allowed attribute paths, data types, authoritative sources, resolvers, and permitted operators, strictly rejecting unregistered attributes, incompatible operators, or values violating resource limits.
3. Policy effect semantics are strictly typed (`PERMIT` vs `DENY`), producing explicit evaluation outcomes (`PERMIT`, `DENY`, `NOT_APPLICABLE`, `INDETERMINATE`).
4. Combining algorithm implements Deny-Overrides with Default-Deny: any `DENY` or `INDETERMINATE` yields final `DENY`, requiring at least one `PERMIT` for approval.
5. Missing authoritative attributes unconditionally evaluate to `INDETERMINATE` -> `DENY` (`MISSING_ATTRIBUTE`).
6. Authoritative Resource Resolution (Contract 1) is strictly decoupled from Action-Specific Ownership Authorization (Contract 2), verifying existence, type, institutional context, and organizational linkage, while ownership is enforced only when mandated by policy.
7. Anti-enumeration protections distinguish external response masking (uniform `403 Forbidden`) from timing side-channel mitigation (constant-time synthetic database execution).
8. Personal resource ownership (`OWNERSHIP_SELF`) and organizational scope boundary (`SCOPE_SELF`) are formally separated in concepts, data models, and identifiers.
9. Domain-module integration contracts (`IResourceOwnershipResolver`, `IInstitutionalContextResolver`, `ITemporalWindowResolver`) decouple access control from owning domain tables, with explicit lifecycle hooks and fail-secure error handling.
10. Policy approval provenance binds approval evidence, approver identity, author, editor, and activation identity cryptographically to the exact policy version and canonical content hash (`content_hash`), enforcing strict multi-party Separation of Duties (author cannot approve even after third-party edits).
11. Verifiable authorization cache consistency closes the DB-commit/Valkey race via PostgreSQL as the authoritative version source, transactional outbox synchronization, post-commit version fencing, `AUTHORITATIVE_DB_FALLBACK`, and deterministic multiple-role cache fingerprints (`role_vector_hash`).
12. Concurrency ordering ensures version reads, cache reads, and DB evaluations prevent stale authorization reads during mutations; long-running critical transactions use dual authorization.
13. Environmental context derivation enforces trusted proxy CIDR traversal with strict hop limits (`MAX_PROXY_HOPS`), rejects malformed, empty, or ambiguous forwarding chains (no unsafe fallback to first hop), validates verified campus CIDRs (rejecting unverified placeholders), and enforces live session validation alongside MFA assurance (AAL2) and freshness (15-minute window).
14. Audit integrity and policy version history enforce database-level write-once immutability (`REVOKE UPDATE, DELETE`) and privilege separation between `erp_migrations` and `erp_app`.
15. All 45 automated security scenarios (S43-01 through S43-45) and concurrent revocation/authorization stress tests pass cleanly.
16. Zero regressions across existing test suites (144/144 baseline passing from frozen Stages 4.1 & 4.2).

---

# 11. Stage 4.3 Architecture: Policy Decision Point (PDP) & Contextual ABAC Framework (Version 3.4)

Stage 4.3 constructs the university's centralized **Policy Decision Point (PDP)**. It elevates the authorization system from static role/scope checks into a dynamic, context-aware policy engine.

The core question Stage 4.3 answers:
> **Can this authenticated user perform this specific operation on this specific resource under the current institutional, temporal, and environmental conditions?**

---

## 11.1 The XACML-Aligned Policy Decision Architecture

Stage 4.3 aligns strictly with the standard XACML architectural pattern:

```mermaid
flowchart TD
    Client["Client / User Agent"] -->|1. HTTP Request with Bearer Token| PEP["Policy Enforcement Point (PEP)<br/>(FastAPI Dependency / Route Guard)"]
    PEP -->|2. Authorize(Subject, Action, Resource, RequestContext)| PDP["Policy Decision Point (PDP)<br/>(Deterministic Policy Engine)"]
    PDP -->|3. Query Authoritative Facts| PIP["Policy Information Point (PIP)<br/>(PostgreSQL Authoritative Fact Resolver)"]
    PIP -->|4. SQL Query Verified Relational State| DB[("PostgreSQL 17 Database<br/>(Users, Units, Assignments, Allocations, Deadlines)")]
    DB -->|5. Verified Institutional Facts| PIP
    PIP -->|6. Authoritative Attributes| PDP
    PAP["Policy Administration Point (PAP)<br/>(Versioned Policies & Provenance)"] -->|7. Active Versioned Policies| PDP
    PDP -->|8. Decision (ALLOW / DENY) + Forensic Evidence| PEP
    PEP -->|9. Audit Log Event| Audit["AccessControlAuditEvent<br/>(Immutable Security Ledger)"]
    PEP -->|10. Allow Route Handler / Raise 403 Forbidden| Client

    subgraph Sync_Infra["Consistency & Synchronization Layer"]
        DB -->|Outbox Records| Outbox[("access_control_outbox<br/>Transactional Outbox Table")]
        Outbox -->|Outbox Sync Worker| Cache[("Valkey 8 / Redis<br/>Versioned Namespaces")]
        PEP -.->|Cache Check / Bypass| Cache
    end
```

### Component Roles & Responsibilities:
1. **Policy Enforcement Point (PEP)**:
   - Resides at the API route boundary (`require_policy` FastAPI dependency) and service layer methods.
   - Extracts subject identity from verified JWT tokens.
   - Extracts target resource identifiers from request path parameters.
   - Dispatches `AuthorizationRequest` to the PDP.
   - Enforces the returned decision: executes endpoint if `ALLOW`, raises `403 Forbidden` (`AuthorizationException`) if `DENY`.
2. **Policy Decision Point (PDP)**:
   - The centralized, deterministic evaluation engine.
   - Implements **Default-Deny** and **Deny-Overrides** combining algorithms with explicit policy effects (`PERMIT`, `DENY`, `NOT_APPLICABLE`, `INDETERMINATE`).
   - Evaluates RBAC permissions, organizational scope boundaries, resource ownership, temporal windows, and environmental conditions in a deterministic sequence.
3. **Policy Information Point (PIP)**:
   - The authoritative data acquisition layer connecting to PostgreSQL and domain modules via typed protocols.
   - Resolves true subject assignments, active roles, resource ownership allocations, student enrollments, course instructor rosters, and academic deadlines.
   - **Crucial Invariant**: The PIP reads facts exclusively from verified databases and trusted system clocks; it never trusts client-supplied authorization claims.
4. **Policy Administration Point (PAP)**:
   - Stores declarative policy definitions in PostgreSQL.
   - Enforces Optimistic Concurrency Control (`version: int`) and cryptographic content hashing (`content_hash`) on policy definitions.
   - Maintains an append-only `policy_version_history` ledger with complete approval provenance.
   - Governs policy activation, deprecation, rollback, and rule updates under strict separation of duties.

---

## 11.2 Authoritative Database Facts vs. Tainted Client Context (The Anti-Spoofing Invariant)

A primary security flaw in poorly designed ABAC systems is trusting context parameters supplied by the client (e.g. passing `{"is_owner": true, "department_id": "..."}` in request headers or body).

The ERP strictly enforces the **Anti-Spoofing Invariant**:

$$\mathbf{Context}_{\text{authz}} = \mathbf{PIP}(\text{Subject}_{\text{JWT}}, \text{Resource}_{\text{UUID}}, \text{SystemTime}) \cup \mathbf{Sanitize}(\text{ClientMetadata})$$

```mermaid
flowchart LR
    subgraph Client_Tainted["Tainted / Untrusted Client Input"]
        C1["Request Body (JSON)"]
        C2["Query Parameters"]
        C3["HTTP Headers (Spoofable)"]
    end

    subgraph PIP_Authoritative["Authoritative Database Facts (PIP)"]
        DB1["Verified JWT Claims (sub, amr, auth_time, mfa_time)"]
        DB2["PostgreSQL Relational DB<br/>(UserRoleAssignment, CourseAllocation, StudentEnrollment)"]
        DB3["NTP Server Clock (UTC)"]
    end

    subgraph Sanitizer["Context Filter & Sanitizer"]
        Strip["Strip any client-asserted claims:<br/>is_owner, role, dept, scope, approval"]
    end

    subgraph PDP_In["PDP Evaluation Input"]
        PDP_Facts["Authoritative Context<br/>(100% Proven Facts)"]
    end

    Client_Tainted --> Sanitizer
    Sanitizer -->|Only Target UUID & Action| PDP_In
    PIP_Authoritative -->|Authoritative Subject, Resource, Time| PDP_In
```

### Strict Attribute Classification:

| Attribute Category | Origin | Trust Level | Sanitization & Enforcement Invariant |
|---|---|---|---|
| **Subject Identity** | Verified JWT `sub` Claim | **Authoritative** | Extracted from cryptographically validated token. Cannot be overridden. |
| **Subject Roles & Scopes** | PostgreSQL `user_role_assignments` via PIP | **Authoritative** | Queried directly from database; temporal and revocation filters applied. |
| **Resource Ownership** | PostgreSQL relational join via Domain Resolvers | **Authoritative** | Evaluated via registered domain resolvers; client assertions stripped. |
| **Resource Scope** | PostgreSQL resource table via PIP | **Authoritative** | Derived from authoritative `org_unit_id` on the resource record. |
| **Temporal State** | Server Clock (NTP UTC) + DB Deadlines | **Authoritative** | Server-side `datetime.now(timezone.utc)`; client timestamps discarded. |
| **Session & MFA State** | Verified JWT Claims (`amr`, `auth_time`, `mfa_time`) | **Authoritative** | Assurance levels (AAL1/AAL2) and freshness verified against server clock. |
| **Network IP** | Reverse Proxy `X-Forwarded-For` (Validated) | **Corroborated** | Only accepted after strict right-to-left traversal of trusted proxy CIDRs. |
| **Device User-Agent** | HTTP Request Header | **Tainted / Coarse** | Browser user agent string used for anomaly logging only; never auth decisions. |
| **Client-Asserted Claims** | Request body / Custom headers | **STRICTLY PROHIBITED** | Claims like `is_owner: true` are discarded and trigger security telemetry. |

---

## 11.3 Centrally Governed Attribute Registry, Type Safety & Scope vs. Ownership Separation

Syntactic path validation (e.g. checking that an attribute path starts with `resource.`) is insufficient; an attacker or rogue administrator could otherwise author policies referencing fictitious or untrusted attributes (e.g. `resource.is_super_admin`, `subject.fake_dept`).

The ERP establishes a **Centrally Governed Attribute Registry** where every evaluatable attribute is formally declared, typed, and bound to an authoritative resolver.

### 11.3.1 Conceptual Separation: Resource Ownership (OWNERSHIP_SELF) vs. Organizational Scope (SCOPE_SELF)
To prevent architectural confusion:
- **`SCOPE_SELF` (Organizational Scope Boundary)**: An authorization assignment constraint defining that the assigned role applies strictly to the subject's own institutional identity (e.g. a Student role assigned with scope `SELF`).
- **`OWNERSHIP_SELF` (Resource Ownership Fact)**: An objective factual relationship verified by the PIP asserting that the target database resource belongs directly to the authenticated subject (e.g., `resource.owner_id == subject.id` or `resource.student_id == subject.student_id`).
- These concepts are maintained as distinct data types, database columns, and validation routines.

### 11.3.2 Attribute Definition Specification
```python
from enum import Enum
from typing import Any, Callable, Optional, Set
from pydantic import BaseModel


class DataType(str, Enum):
    STRING = "STRING"
    UUID = "UUID"
    INTEGER = "INTEGER"
    BOOLEAN = "BOOLEAN"
    DATETIME = "DATETIME"
    IP_NETWORK = "IP_NETWORK"


class AttributeSensitivity(str, Enum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class AttributeDefinition(BaseModel):
    attribute_path: str
    data_type: DataType
    authoritative_source: str
    resolver_name: str
    permitted_operators: Set[str]
    is_nullable: bool = False
    sensitivity: AttributeSensitivity = AttributeSensitivity.INTERNAL
    missing_value_behavior: str = "INDETERMINATE"  # Resolves to INDETERMINATE -> DENY
```

### 11.3.3 Canonical Attribute Catalog
The Attribute Registry enforces a closed, registered schema:

| Attribute Path | Data Type | Nullable? | Authoritative Source | Permitted Operators | Missing Value Behavior |
|---|---|---|---|---|---|
| `subject.id` | `UUID` | No | JWT Claims (`sub`) | `EQUALS`, `NOT_EQUALS`, `IN`, `NOT_IN` | `INDETERMINATE` |
| `subject.user_type` | `STRING` | No | DB: `users.user_type` | `EQUALS`, `NOT_EQUALS`, `IN`, `NOT_IN` | `INDETERMINATE` |
| `subject.account_status` | `STRING` | No | DB: `users.status` | `EQUALS`, `NOT_EQUALS`, `IS_ACTIVE` | `INDETERMINATE` |
| `subject.staff_id` | `UUID` | Yes | DB: `staff.id` | `EQUALS`, `EXISTS` | `INDETERMINATE` |
| `subject.student_id` | `UUID` | Yes | DB: `students.id` | `EQUALS`, `EXISTS` | `INDETERMINATE` |
| `subject.assigned_roles` | `STRING` | No | DB: `user_role_assignments` | `CONTAINS`, `IN`, `EQUALS` | `INDETERMINATE` |
| `subject.mfa_freshness_seconds` | `INTEGER` | Yes | JWT: `now() - mfa_time` | `LESS_THAN`, `GREATER_THAN` | `INDETERMINATE` |
| `subject.assurance_level` | `STRING` | No | JWT: `amr` claim parsing | `EQUALS`, `IN` | `INDETERMINATE` |
| `resource.id` | `UUID` | No | Request URL Target | `EQUALS`, `NOT_EQUALS`, `IN` | `INDETERMINATE` |
| `resource.resource_type` | `STRING` | No | Endpoint Contract | `EQUALS`, `IN` | `INDETERMINATE` |
| `resource.university_id` | `UUID` | No | Domain Entity | `EQUALS` | `INDETERMINATE` |
| `resource.org_unit_id` | `UUID` | **Yes** | Domain Entity (Null for Univ-Wide) | `EQUALS`, `IN`, `EXISTS` | `INDETERMINATE` |
| `resource.lifecycle_status`| `STRING` | No | Domain Entity | `EQUALS`, `IN`, `NOT_EQUALS` | `INDETERMINATE` |
| `resource.is_owner` | `BOOLEAN` | No | Domain Ownership Resolver | `EQUALS`, `IS_ACTIVE` | `INDETERMINATE` |
| `resource.owner_id` | `UUID` | **Yes** | Domain Ownership Resolver | `EQUALS`, `NOT_EQUALS`, `EXISTS`| `INDETERMINATE` |
| `action.action_code` | `STRING` | No | PEP Route Declaration | `EQUALS`, `IN` | `INDETERMINATE` |
| `action.domain` | `STRING` | No | Permission Catalog | `EQUALS`, `IN` | `INDETERMINATE` |
| `action.risk_level` | `STRING` | No | Permission Catalog | `EQUALS`, `IN`, `GREATER_THAN`| `INDETERMINATE` |
| `environment.system_time` | `DATETIME` | No | NTP Clock (UTC) | `WITHIN_WINDOW`, `GREATER_THAN`, `LESS_THAN` | `INDETERMINATE` |
| `environment.client_ip` | `IP_NETWORK` | No | Verified Proxy Traversal | `CIDR_MATCHES`, `EQUALS` | `INDETERMINATE` |
| `environment.is_campus` | `BOOLEAN` | No | Verified Proxy Traversal | `EQUALS`, `IS_ACTIVE` | `INDETERMINATE` |
| `environment.session_mfa` | `BOOLEAN` | No | Session Token Claims | `EQUALS`, `IS_ACTIVE` | `INDETERMINATE` |

### 11.3.4 Type-Specific Parsing & Null vs. Missing Values
1. **Type-Specific Value Parsing**:
   - `UUID`: Validated via strict regex `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$`.
   - `STRING`: Length constrained to $[1, 255]$ characters; control characters stripped.
   - `INTEGER`: Parsed as standard signed 32-bit integer (`-2147483648` to `2147483647`).
   - `BOOLEAN`: Strict JSON boolean literal (`true` or `false`); string coercions like `"true"` are rejected.
   - `DATETIME`: Strict ISO-8601 UTC string (`YYYY-MM-DDTHH:MM:SSZ`).
   - `IP_NETWORK`: Valid IPv4 or IPv6 CIDR format validated via Python `ipaddress.ip_network(strict=False)`.
2. **Null vs. Missing Value Semantics**:
   - **`Null` Value**: The attribute exists and was successfully queried by the PIP, but its authoritative database value is legitimately `None` (e.g. a University-wide policy document has `org_unit_id = None`; an unallocated script bundle has `owner_id = None`).
     - Evaluating an equality or comparison check against a `Null` value yields `False` (unless testing `EXISTS`, which yields `False`).
     - A `Null` value does **not** cause evaluation failure or indeterminate status.
   - **`Missing` Value**: The attribute could not be acquired (e.g. domain module failed, database connection timed out, or unmapped attribute).
     - Any condition evaluation depending on a `Missing` value yields **`INDETERMINATE`** $\implies \mathbf{DENY}$.

---

## 11.4 Restricted Policy DSL, Complete Deterministic Semantics & Resource Limits

To eliminate arbitrary code execution vulnerabilities, policy condition rules are written in a strictly typed, declarative Policy DSL validated via Pydantic. Dynamic Python `eval`, `exec`, or arbitrary SQL expressions are **strictly prohibited**.

### 11.4.1 Supported Condition & Logical Operators
```python
from enum import Enum


class ConditionOperator(str, Enum):
    EQUALS = "EQUALS"
    NOT_EQUALS = "NOT_EQUALS"
    IN = "IN"
    NOT_IN = "NOT_IN"
    CONTAINS = "CONTAINS"
    EXISTS = "EXISTS"
    IS_ACTIVE = "IS_ACTIVE"
    WITHIN_WINDOW = "WITHIN_WINDOW"
    CIDR_MATCHES = "CIDR_MATCHES"
    GREATER_THAN = "GREATER_THAN"
    LESS_THAN = "LESS_THAN"


class LogicalOperator(str, Enum):
    ALL_OF = "ALL_OF"  # Boolean AND
    ANY_OF = "ANY_OF"  # Boolean OR
    NONE_OF = "NONE_OF"  # Boolean NOT-AND
```

### 11.4.2 Deterministic Logical Operator Truth Tables & Evaluation Semantics
To ensure two independent PDP implementations evaluate identical policies with 100% mathematical consistency:

1. **`ALL_OF` (Logical AND)**:
   - Evaluates child rules sequentially.
   - Short-circuits immediately to `False` on the first `False` child.
   - If any child evaluates to `INDETERMINATE` and no child evaluates to `False`, the group evaluates to **`INDETERMINATE`**.
   - Evaluates to `True` if and only if **all** children evaluate to `True`.
   - Empty group: **Strictly Prohibited** at validation time (`422 Unprocessable Entity`).
2. **`ANY_OF` (Logical OR)**:
   - Evaluates child rules sequentially.
   - Short-circuits immediately to `True` on the first `True` child.
   - If any child evaluates to `INDETERMINATE` and no child evaluates to `True`, the group evaluates to **`INDETERMINATE`**.
   - Evaluates to `False` if and only if **all** children evaluate to `False`.
   - Empty group: **Strictly Prohibited** at validation time (`422 Unprocessable Entity`).
3. **`NONE_OF` (Logical NOT-AND)**:
   - Inverts group results: evaluates child rules sequentially.
   - Short-circuits immediately to `False` on the first `True` child.
   - If any child evaluates to `INDETERMINATE` and no child evaluates to `True`, the group evaluates to **`INDETERMINATE`**.
   - Evaluates to `True` if and only if **all** children evaluate to `False`.
   - Empty group: **Strictly Prohibited** at validation time (`422 Unprocessable Entity`).

### 11.4.3 Operator-Specific Missing-Value Behavior Matrix
| Operator | Actual Value is `Missing` / Resolver Error | Actual Value is `Null` (Legitimately None in DB) |
|---|---|---|
| `EQUALS` | `INDETERMINATE` | `False` (unless expected is None) |
| `NOT_EQUALS` | `INDETERMINATE` | `True` (if expected is non-null) |
| `IN` | `INDETERMINATE` | `False` |
| `NOT_IN` | `INDETERMINATE` | `True` |
| `CONTAINS` | `INDETERMINATE` | `False` |
| `EXISTS` | `False` | `False` |
| `IS_ACTIVE` | `INDETERMINATE` | `False` |
| `WITHIN_WINDOW` | `INDETERMINATE` | `False` |
| `CIDR_MATCHES` | `INDETERMINATE` | `False` |
| `GREATER_THAN` | `INDETERMINATE` | `False` |
| `LESS_THAN` | `INDETERMINATE` | `False` |

### 11.4.4 Strict Pydantic DSL Schema & Bounded Resource Limits
```python
from typing import Any, List, Optional, Union
from pydantic import BaseModel, Field, field_validator


class ConditionRule(BaseModel):
    attribute_path: str = Field(..., description="Target registered attribute path")
    operator: ConditionOperator
    expected_value: Union[str, int, float, bool, list[str], list[int], None] = Field(
        ..., description="Expected value for comparison"
    )

    @field_validator("expected_value")
    @classmethod
    def validate_resource_bounds(cls, v: Any) -> Any:
        if isinstance(v, str) and len(v) > 255:
            raise ValueError("String values cannot exceed 255 characters")
        if isinstance(v, list) and len(v) > 50:
            raise ValueError("List values cannot exceed 50 items")
        return v


class ConditionGroup(BaseModel):
    logical_operator: LogicalOperator = LogicalOperator.ALL_OF
    rules: list[ConditionRule] = Field(default_factory=list)
    nested_groups: list["ConditionGroup"] = Field(default_factory=list)

    @field_validator("rules")
    @classmethod
    def validate_max_rules(cls, v: list[ConditionRule]) -> list[ConditionRule]:
        if len(v) > 10:
            raise ValueError("Condition groups cannot exceed 10 rules per group")
        return v

    @field_validator("nested_groups")
    @classmethod
    def validate_nesting_and_emptiness(cls, v: list["ConditionGroup"]) -> list["ConditionGroup"]:
        # Enforce max depth = 2
        for group in v:
            if group.nested_groups:
                raise ValueError("Condition groups cannot exceed nesting depth of 2")
        return v

    def model_post_init(self, __context: Any) -> None:
        # Enforce non-empty group invariant
        if len(self.rules) == 0 and len(self.nested_groups) == 0:
            raise ValueError("Condition group cannot be empty; must contain at least 1 rule or nested group")


class PolicyDSLSchema(BaseModel):
    dsl_version: str = Field("1.0", pattern=r"^1\.[0-9]+$")
    root_group: ConditionGroup

    def model_post_init(self, __context: Any) -> None:
        # Enforce policy-wide rule budget limit (max 25 total rules)
        total_rules = len(self.root_group.rules) + sum(len(g.rules) for g in self.root_group.nested_groups)
        if total_rules > 25:
            raise ValueError(f"Total policy rules ({total_rules}) exceeds budget limit of 25")
```

### 11.4.5 DSL Versioning & Compatibility Strategy
1. **Immutable Schema Tagging**: Every policy stores its `dsl_version` (e.g., `"1.0"`).
2. **Compatibility Strategy**:
   - The PDP maintains versioned condition evaluators (`ConditionEvaluatorV1`).
   - If an application upgrade introduces DSL v1.1, existing v1.0 policies continue executing under `ConditionEvaluatorV1` without breaking.
   - If a policy record contains an unrecognized or deprecated DSL version that has been retired, the evaluator treats it as `INDETERMINATE`, which safely combines to `DENY` (`FAIL_SECURE_DENY`). Policies never fail open.

---

## 11.5 Explicit Policy Effect Semantics & Combining Algorithm

To prevent ambiguous evaluation outcomes, policies declare explicit effects, and evaluations return distinct, typed outcomes.

### 11.5.1 Policy Definition Model
```python
class PolicyEffect(str, Enum):
    PERMIT = "PERMIT"
    DENY = "DENY"


class Policy(AuditBaseModel):
    __tablename__ = "policies"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    code: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    target_action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    target_resource_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    
    # Explicit Policy Effect
    effect: Mapped[PolicyEffect] = mapped_column(String(20), default=PolicyEffect.PERMIT, nullable=False)
    
    # DSL Schema & Conditions
    dsl_version: Mapped[str] = mapped_column(String(10), default="1.0", nullable=False)
    conditions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # SHA-256 of canonical conditions
    
    status: Mapped[str] = mapped_column(String(50), default="DRAFT", nullable=False, index=True)
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Complete Approval Provenance
    created_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    updated_by_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    approved_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
    approved_version: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    approved_content_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    approval_evidence: Mapped[Optional[dict[str, Any]]] = mapped_column(JSONB, nullable=True)
    activated_by_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True)
```

### 11.5.2 Evaluation Outcomes
When an individual policy evaluates against an `AuthorizationRequest`:

| Outcome | Meaning | Combining Action |
|---|---|---|
| **`PERMIT`** | The policy effect is `PERMIT`, and all condition rules were successfully satisfied. | Votes to allow; continues check. |
| **`DENY`** | The policy effect is `DENY`, and all condition rules were satisfied (an explicit denial rule). | **Immediate Final Denial.** |
| **`NOT_APPLICABLE`** | The policy's conditions did not match the request context. | Ignored in combining (neither permits nor denies). |
| **`INDETERMINATE`** | Required authoritative attribute missing, resolver error, or evaluation exception. | **Immediate Final Denial.** |

### 11.5.3 Combining Algorithm: Deny-Overrides with Default-Deny
The PDP combining algorithm follows strict mathematical rules:

```mermaid
flowchart TD
    Start["Retrieve All Matching Active Policies"] --> MatchCheck{"Matching Policies Count > 0?"}
    MatchCheck -->|No| DefaultDeny["DENY: DEFAULT_DENY (No applicable policy)"]
    MatchCheck -->|Yes| Loop["Evaluate Next Matching Policy"]

    Loop --> EvalOutcome{"Policy Outcome"}
    EvalOutcome -->|DENY| FinalDeny1["DENY: EXPLICIT_POLICY_DENY"]
    EvalOutcome -->|INDETERMINATE| FinalDeny2["DENY: EVALUATION_INDETERMINATE (Fail-Secure)"]
    EvalOutcome -->|NOT_APPLICABLE| NextCheck{"More Policies?"}
    EvalOutcome -->|PERMIT| RecordPermit["Record Valid PERMIT Vote"] --> NextCheck

    NextCheck -->|Yes| Loop
    NextCheck -->|No| VoteCheck{"Count(PERMIT) >= 1?"}

    VoteCheck -->|No| FinalDeny3["DENY: NO_APPLICABLE_PERMIT"]
    VoteCheck -->|Yes| PrereqCheck["Verify Prerequisites:<br/>RBAC Permission + Scope Containment"]

    PrereqCheck -->|Prereqs Passed| FinalAllow["ALLOW: PERMITTED"]
    PrereqCheck -->|Prereq Failed| FinalDeny4["DENY: PREREQUISITE_FAILED"]
```

1. **Any applicable `DENY` $\implies$ Final `DENY`**.
2. **Any `INDETERMINATE` $\implies$ Final `DENY`**.
3. **Zero applicable `PERMIT` $\implies$ Final `DENY` (`DEFAULT_DENY`)**.
4. **At least one `PERMIT`, zero `DENY`, zero `INDETERMINATE` $\implies$ proceed with core prerequisites**.
5. **All core RBAC permissions and scope containment pass $\implies$ Final `ALLOW`**.

---

## 11.6 Separation of Resource Resolution from Ownership Authorization

In a large ERP, authorization checks must strictly separate **Resource Resolution (Contract 1)** from **Ownership Authorization (Contract 2)**. A resource must be verified for existence, institutional context, and organizational hierarchy regardless of the action; however, ownership is only enforced when required by the action-specific policy.

### 11.6.1 Contract 1: Authoritative Resource Resolution
Before any policy evaluation, the PIP resolves the resource to confirm its validity:
1. **Existence**: Target entity exists in PostgreSQL.
2. **Type Match**: Entity table strictly matches the requested resource type contract.
3. **Institutional Boundary**: Resource belongs to the active `university_id`.
4. **Organizational Hierarchy**: If `resource.org_unit_id` is non-null, it must link to a valid unit within the active organizational hierarchy.

### 11.6.2 Contract 2: Action-Specific Ownership Authorization
- **Conditional Enforcement**: Ownership is **only** evaluated if the matching active policy contains an explicit condition referencing `resource.is_owner` or `resource.owner_id`.
- **Examples**:
  - *Non-Ownership Operation*: A Dean viewing overall department course statistics (`academic:curriculum:read`) passes Resource Resolution and **skips** Ownership Verification.
  - *Ownership Operation*: A Faculty member marking attendance (`academic:attendance:mark`) requires `resource.is_owner == True`, triggering domain allocation verification (`course_section_faculty`).
- **Canonical Ownership Identity**:
  - Self-ownership is canonically standardized as **`OWNERSHIP_SELF`** (e.g. `resource.owner_id == subject.id` or `resource.student_id == subject.student_id`). The terms `PERSONAL` and `OWNERSHIP_PERSONAL` are deprecated.

### 11.6.3 Anti-Enumeration Protections: Response Masking vs. Timing Side-Channels
To prevent attackers from discovering the existence of sensitive resources:
1. **Response Masking**: To external API callers, any resource authorization failure returns a uniform, opaque **`403 Forbidden` (`ACCESS_DENIED`)**. External clients cannot discern whether the resource ID exists, is owned by another party, or is outside their scope.
2. **Timing Side-Channel Mitigation**: If a resource is not found during Contract 1, the PIP executes a **constant-time synthetic database execution** (`SELECT 1 FROM pg_sleep(0.005)` or a fixed-cost query) ensuring that non-existent IDs do not return measurably faster than existent unauthorized IDs.
3. **Forensic Audit Distinction**: The secure internal audit log records the exact internal failure code (`RESOURCE_NOT_FOUND`, `OWNERSHIP_MISMATCH`, or `INSTITUTIONAL_MISMATCH`) for incident response.

---

## 11.7 Domain-Module Integration Contracts & Temporal Window Resolver

To preserve clean modularity, the access control platform (`app/platform/access_control`) **does not own** academic course allocations, student mentorship pairings, or examination bundles. Those tables belong to their respective domain modules.

### 11.7.1 The Domain Integration Protocols
```python
import typing
from datetime import datetime
import uuid
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession


class ResourceOwnershipFact(BaseModel):
    is_owner: bool
    ownership_type: str  # OWNERSHIP_SELF, INSTRUCTIONAL, MENTORSHIP, EVALUATOR, NONE
    owner_id: Optional[uuid.UUID] = None
    allocation_status: str = "ACTIVE"
    metadata: dict[str, typing.Any] = {}


class ResourceContextFact(BaseModel):
    exists: bool
    resource_type: str
    resource_id: uuid.UUID
    university_id: uuid.UUID
    org_unit_id: Optional[uuid.UUID] = None  # Explicitly nullable for univ-wide resources
    lifecycle_status: str
    metadata: dict[str, typing.Any] = {}


class TemporalWindowFact(BaseModel):
    is_open: bool
    window_name: str
    starts_at: Optional[datetime] = None
    ends_at: Optional[datetime] = None
    server_time: datetime
    reason: Optional[str] = None


class IResourceOwnershipResolver(typing.Protocol):
    async def resolve_ownership(
        self,
        session: AsyncSession,
        subject_id: uuid.UUID,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceOwnershipFact:
        ...

    async def check_health(self, session: AsyncSession) -> bool:
        ...


class IInstitutionalContextResolver(typing.Protocol):
    async def resolve_context(
        self,
        session: AsyncSession,
        resource_type: str,
        resource_id: uuid.UUID,
    ) -> ResourceContextFact:
        ...


class ITemporalWindowResolver(typing.Protocol):
    """
    Protocol implemented by Academic Calendar / Exam Controller modules
    to verify operational submission windows.
    """
    async def is_window_open(
        self,
        session: AsyncSession,
        action: str,
        resource_type: str,
        resource_id: uuid.UUID,
        evaluation_time: datetime,
    ) -> TemporalWindowFact:
        ...
```

### 11.7.2 Resolver Lifecycle & Partial Failure Handling
1. **Registration Lifecycle**: Domain modules register resolvers during FastAPI application startup (`lifespan` hook).
2. **Partial Module Failure / Timeout Handling**:
   - If a domain resolver raises an unhandled database exception or times out (timeout threshold: 500ms):
   - The resolver yields `INDETERMINATE`.
   - The PDP combines this into an unconditional **`DENY` (`FAIL_SECURE_DENY`)**.
   - The authorization system never assumes ownership upon subsystem failure.
3. **Unregistered Resolver Behavior**:
   - If an authorization request targets a `resource_type` without a registered resolver in `PIPResolverRegistry`, the evaluation immediately yields `DENY` (`RESOLVER_NOT_REGISTERED`).

---

## 11.8 Policy Administration Governance (PAP) & Complete Approval Provenance

A user who can modify policies can potentially grant themselves access to the entire ERP. Strict administrative governance and immutable provenance tracking are mandatory.

### 11.8.1 Cryptographic Content Hash & Approval Provenance
1. **Canonical Content Hashing**:
   - Any policy creation or modification calculates a canonical SHA-256 hash of its conditions:
     $$\mathbf{content\_hash} = \text{SHA256}(\text{CanonicalJSON}(\text{conditions}))$$
2. **Multi-Party Separation of Duties (SoD) Invariants**:
   - **Author Independence**: The original author can **never** approve any version of the policy, even if subsequent edits were made by another party:
     $$\text{approved\_by\_id} \neq \text{policy.created\_by\_id}$$
   - **Editor Independence**: The administrator who made the most recent edits cannot approve the policy version:
     $$\text{approved\_by\_id} \neq \text{policy.updated\_by\_id}$$
   - **Activator Independence**: The administrator activating the policy must be independent of both the author and the editor:
     $$\text{activated\_by\_id} \neq \text{policy.updated\_by\_id} \land \text{activated\_by\_id} \neq \text{policy.created\_by\_id}$$
3. **Version & Content Hash Binding**:
   - An approval record is strictly bound to $(v, \mathbf{content\_hash})$.
   - If conditions are modified post-approval, `version` increments and `content_hash` changes. The policy drops immediately to `DRAFT` / `PENDING_APPROVAL` status and **cannot be activated** until re-approved by an authorized independent reviewer.

### 11.8.2 Administrative Permissions & Separation of Duties
| Permission Code | Description | Risk Level |
|---|---|---|
| `access:policy:create` | Author a new authorization policy in `DRAFT` status | `SENSITIVE` |
| `access:policy:update` | Modify conditions of an existing policy (increments version) | `SENSITIVE` |
| `access:policy:approve` | Approve a policy version and record cryptographic hash | `CRITICAL` |
| `access:policy:activate` | Promote an approved policy to `ACTIVE` status | `CRITICAL` |
| `access:policy:deactivate` | Deactivate an active policy (`is_active = False`) | `CRITICAL` |
| `access:policy:rollback` | Roll back policy conditions to a prior version | `CRITICAL` |
| `access:policy:read` | Inspect policy definitions and version history | `STANDARD` |

---

## 11.9 Verifiable Cache Consistency, Outbox Synchronization & Revocation Invariant

High-throughput authorization caching in Valkey (Redis) must avoid synchronization race conditions with PostgreSQL transactions.

### 11.9.1 Authoritative Version Source & Transactional Outbox
1. **PostgreSQL as Single Source of Truth**:
   - Authoritative versions reside strictly in PostgreSQL: `users.authz_version`, `roles.version`, and `policies.version`.
2. **Transactional Outbox (`access_control_outbox`)**:
   - Every assignment mutation, role modification, or policy change writes an outbox record **in the exact same database transaction**:
     ```sql
     INSERT INTO access_control_outbox (event_type, aggregate_type, aggregate_id, authoritative_version)
     VALUES ('ROLE_MUTATED', 'ROLE', '8f8b89e3-...', 4);
     ```
3. **Closing the Commit-Sync Race & Post-Commit Version Fencing**:
   - *Synchronous Fast-Path*: The HTTP mutation handler issues an atomic version increment to Valkey before returning HTTP 200.
   - *Guaranteed Outbox Worker*: A background worker polls unacknowledged outbox events, guaranteeing Valkey catches up within $<50\text{ms}$ under any network partition.
4. **Stale Cache Detection & Uncertainty Handling (`AUTHORITATIVE_DB_FALLBACK`)**:
   - If Valkey version counter cannot be confirmed, if an unacknowledged outbox record exists for the user/role, or if cache connectivity is lost:
   - The PEP unconditionally enters **`AUTHORITATIVE_DB_FALLBACK`** (cache bypass with direct PDP evaluation against PostgreSQL).
   - If PostgreSQL cannot be queried $\implies \mathbf{DENY}$ (`FAIL_SECURE_DENY`).
5. **The Revocation Guarantee Invariant**:
   $$\forall \text{ request } R \text{ initiated at } t_{\text{req}} > t_{\text{commit}}(\text{revocation}), \text{Decision}(R) \text{ is evaluated against authoritative post-revocation state and CANNOT use the revoked assignment.}$$

### 11.9.2 Deterministic Multiple-Role Cache Fingerprint (`role_vector_hash`)
A university user frequently possesses multiple roles (e.g. `FACULTY` + `HOD` + `PROCTOR`). If a cache key referenced only a single granting role, mutating one of the user's other roles would leak stale decisions.

The authorization cache incorporates a **Composite Role Vector Fingerprint**:

$$\mathbf{RoleVectorHash} = \text{SHA256}\left(\bigoplus_{i} \text{Sort}(\text{role\_id}_i : \text{rv}_i)\right)$$

$$\mathbf{CacheKey} = \text{authz:u:}\{\text{user\_id}\}\text{:v}\{\text{uav}\}\text{:rf:}\{\text{role\_vector\_hash}\}\text{:p:}\{\text{gpv}\}\text{:}\{\text{action}\}\text{:}\{\text{resource\_id}\}\text{:}\{\text{context\_hash}\}$$

- If an administrator revokes a permission from role `FACULTY` (assigned to 500 users), that role's `rv` increments in PostgreSQL and Valkey.
- The `role_vector_hash` for every user holding `FACULTY` instantly changes.
- Consequently, all cached decisions for all 500 users become instantaneous cache misses without requiring expensive fan-out key deletions.

### 11.9.3 Strict Concurrency & Ordering Guarantees
1. **Evaluation Order**: Read current `(uav, role_vector_hash, gpv)` $\to$ query cache key $\to$ on miss, evaluate PDP $\to$ write cache key with current versions. Any in-flight evaluation with old version writes to a dead key.
2. **Dual Authorization for Critical Operations**: Operations with `risk_level == "CRITICAL"` unconditionally bypass cache. Long-running transactions perform an **Entry Check** at route ingress and a **Pre-Commit Check** immediately before `session.commit()`.

---

## 11.10 Environmental Context Trust Model, Proxy Hop Limits & Verified Campus CIDRs

### 11.10.1 Verified Campus Network Configuration vs. Illustrative Placeholders
In prior specifications, example IP ranges were used as placeholders. In v3.4, the architecture explicitly establishes that **unverified placeholder CIDRs cannot be used as authoritative campus identity in production**.

The platform defines a centrally managed `NetworkZone` registry:
- Configuration model: `NetworkZone(zone_code, name, cidr_blocks, verification_status, approved_by, effective_date)`.
- Status Lifecycle: `PLACEHOLDER` $\to$ `PENDING_VERIFICATION` $\to$ `VERIFIED`.
- **Enforcement Invariant**: Only network zones with `verification_status == "VERIFIED"` satisfy the `environment.is_campus` or `CIDR_MATCHES` policy conditions. Unverified placeholder CIDRs unconditionally evaluate to `False`.
- Illustrative Placeholders (Pending University Network Audit):
  - *Main Campus Administrative Intranet*: `10.10.0.0/16` (Placeholder)
  - *Dental College & Hospital*: `10.20.0.0/16` (Placeholder)
  - *Medical Campus & Teaching Hospital*: `10.30.0.0/16` (Placeholder)
  - *Data Center & Server DMZ*: `172.16.0.0/20` (Placeholder)

### 11.10.2 Strict Forwarding Chain Parsing Algorithm & Hop Limits
The PEP extracts the authoritative client IP using strict right-to-left traversal across `TRUSTED_PROXY_NETWORKS`, completely rejecting malformed, empty, or ambiguous forwarding chains, and enforcing a strict maximum hop count (`MAX_PROXY_HOPS`):

```python
def extract_verified_client_ip(
    request: Request,
    trusted_proxies: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
    max_hops: int = 5
) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    peer_ip = ipaddress.ip_address(request.client.host)
    
    # 1. If direct peer is not a trusted proxy, it is an untrusted direct client
    if not any(peer_ip in net for net in trusted_proxies):
        # Ignore X-Forwarded-For entirely; client cannot assert its own IP
        return peer_ip

    # 2. Peer is a trusted proxy: X-Forwarded-For is mandatory
    xff_header = request.headers.get("X-Forwarded-For")
    if not xff_header or not xff_header.strip():
        raise EmptyForwardedHeaderException("Missing or empty X-Forwarded-For from trusted proxy")

    raw_hops = [h.strip() for h in xff_header.split(",")]
    if not raw_hops or any(h == "" for h in raw_hops):
        raise MalformedForwardedHeaderException("Empty hop in X-Forwarded-For header")

    # Enforce maximum hop limit
    if len(raw_hops) > max_hops:
        raise ExcessiveProxyHopsException(f"Forwarding chain length ({len(raw_hops)}) exceeds limit ({max_hops})")

    try:
        parsed_hops = [ipaddress.ip_address(h) for h in raw_hops]
    except ValueError:
        raise MalformedForwardedHeaderException("Invalid IP address in X-Forwarded-For header")

    # 3. Traverse right-to-left: first untrusted hop is genuine client IP
    for hop in reversed(parsed_hops):
        if not any(hop in net for net in trusted_proxies):
            return hop

    # 4. Ambiguous Chain Rejection: all hops belong to trusted proxies
    # No external client IP present; reject request rather than guessing
    raise AmbiguousProxyChainException("All hops in forwarding chain are trusted proxies; client IP ambiguous")
```

### 11.10.3 Live Session Validation & MFA Assurance Semantics
- Evaluated from verified JWT claims:
  - `amr` (Authentication Method Reference): `["pwd"]` $\to$ `AAL1`; `["pwd", "mfa_totp"]` $\to$ `AAL2`.
  - `mfa_time`: Unix epoch timestamp of second-factor verification.
  - `mfa_freshness_seconds = current_utc_epoch - mfa_time`.
- **Live Session Validation Invariant**:
  - For `CRITICAL` risk operations (e.g. publishing exam results, approving high-value fee refunds):
  - In addition to checking `subject.assurance_level == "AAL2"` and `subject.mfa_freshness_seconds <= 900` (15 minutes), the PEP executes a **Live Session Validation** against the active session store (`user_refresh_tokens`). If the session has been revoked, suspended, or logged out, access is denied immediately regardless of JWT token expiration.

---

## 11.11 Privacy-Preserving Forensic Audit Evidence & Database-Level Privilege Separation

### 11.11.1 Structured Audit Payload Schema
```python
class AuthorizationAuditPayload(BaseModel):
    decision_id: uuid.UUID = Field(default_factory=uuid.uuid4)
    subject_id: uuid.UUID
    action: str
    resource_type: str
    resource_id: Optional[uuid.UUID] = None
    matched_policy_ids: list[str] = Field(default_factory=list)
    decision: str  # ALLOW or DENY
    decision_code: str  # PERMITTED, OWNERSHIP_MISMATCH, TEMPORAL_WINDOW_EXPIRED, etc.
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    correlation_id: str
    reason: str
    redacted_evidence: dict[str, Any] = Field(default_factory=dict)
```

### 11.11.2 Privacy Redaction Invariants
- **Permitted Redacted Evidence**: `{"deadline_passed": true, "user_scope": "DEPT_CSE", "resource_scope": "DEPT_ECE", "client_ip": "10.14.2.1", "is_campus_network": true, "session_age_minutes": 14}`.
- **Strictly Prohibited & Redacted from Logs**: Raw request bodies, student counseling notes, disciplinary records, medical history, passwords, bearer tokens, bank account numbers, or exam question papers.

### 11.11.3 Database User Privilege Separation & Write-Once Immutability
1. **Database Role Privilege Separation**:
   - `erp_migrations` user: Owns schema definitions; has `CREATE, ALTER, DROP, REFERENCES, INDEX` (DDL) + DML. Used only by Alembic migration CLI in controlled deployment pipelines.
   - `erp_app` user: Operational application user; has `SELECT, INSERT, UPDATE, DELETE` on operational business tables; has `SELECT, INSERT` on audit and history tables; **`UPDATE` and `DELETE` on audit and history are revoked**; **DDL privileges are completely revoked**.
2. **Database Write-Once Triggers**:
   ```sql
   CREATE OR REPLACE FUNCTION prevent_audit_and_history_tampering()
   RETURNS TRIGGER AS $$
   BEGIN
       RAISE EXCEPTION 'Audit records and policy version history are immutable and cannot be updated or deleted.';
   END;
   $$ LANGUAGE plpgsql;

   CREATE TRIGGER trg_immutable_audit
   BEFORE UPDATE OR DELETE ON access_control_audit_events
   FOR EACH ROW EXECUTE FUNCTION prevent_audit_and_history_tampering();

   CREATE TRIGGER trg_immutable_policy_history
   BEFORE UPDATE OR DELETE ON policy_version_history
   FOR EACH ROW EXECUTE FUNCTION prevent_audit_and_history_tampering();
   ```

---

## 11.12 Comprehensive Security Verification & Test Matrix (45 Scenarios)

Stage 4.3 implementation will be verified against a comprehensive 45-scenario security test matrix:

| Test ID | Category | Scenario Description | Expected Decision |
|---|---|---|---|
| **S43-01** | **RBAC Prerequisite** | Subject lacks required permission in assigned roles. | `DENY` (`PERMISSION_MISSING`) |
| **S43-02** | **Scope Prerequisite** | Subject has permission, but target resource unit is outside assigned scope. | `DENY` (`SCOPE_MISMATCH`) |
| **S43-03** | **Default-Deny** | Resource type has no configured policy. | `DENY` (`DEFAULT_DENY`) |
| **S43-04** | **BOLA / IDOR Prevention** | Faculty A attempts to mark attendance for Faculty B's allocated course section. | `DENY` (`OWNERSHIP_MISMATCH`) |
| **S43-05** | **Valid Ownership** | Faculty A marks attendance for their own allocated course section. | `ALLOW` (`PERMITTED`) |
| **S43-06** | **Self-Service Ownership** | Student views their own academic transcript record. | `ALLOW` (`PERMITTED`) |
| **S43-07** | **Horizontal Privilege Escalation** | Student A attempts to view Student B's academic transcript record. | `DENY` (`OWNERSHIP_MISMATCH`) |
| **S43-08** | **Temporal Window Expiration** | Faculty attempts to submit marks after official semester deadline. | `DENY` (`TEMPORAL_WINDOW_EXPIRED`) |
| **S43-09** | **Temporal Window Active** | Faculty submits marks within open submission window. | `ALLOW` (`PERMITTED`) |
| **S43-10** | **Client Attribute Spoofing** | Request payload injects `{"is_owner": true, "department_id": "..."}`. | Stripped by PIP; `DENY` (`OWNERSHIP_MISMATCH`) |
| **S43-11** | **Network CIDR Restriction** | Sensitive exam vault accessed from non-campus IP address. | `DENY` (`ENVIRONMENT_RESTRICTED`) |
| **S43-12** | **Account Inactive Guard** | Suspended user attempts operation with valid historical assignment. | `DENY` (`ACCOUNT_INACTIVE`) |
| **S43-13** | **Fail-Secure on DB Failure** | Simulated PIP database failure returns closed denial. | `DENY` (`FAIL_SECURE_DENY`) |
| **S43-14** | **Synchronous Cache Invalidation** | Role assignment revocation immediately forces subsequent check to deny. | `DENY` (`PERMISSION_MISSING`) |
| **S43-15** | **Audit Trail Integrity** | Every ALLOW/DENY decision logs full forensic evidence payload. | Verified Log Event |
| **S43-16** | **Conflicting Policy Decisions** | Multiple active policies match; one PERMIT, one DENY. | `DENY` (`DENY_OVERRIDE`) |
| **S43-17** | **Missing Authoritative Attribute** | Policy condition requires an attribute that is unresolvable or NULL in DB. | `DENY` (`MISSING_ATTRIBUTE`) |
| **S43-18** | **Malformed Policy Condition** | Admin submits policy with invalid operator, raw SQL, or excessive nesting. | Rejected with `422 Unprocessable Entity` |
| **S43-19** | **PAP Governance & SoD** | Admin attempts to activate a policy they authored without second approval. | `403 Forbidden` (`SOD_VIOLATION`) |
| **S43-20** | **Revocation During Cached Request** | Role revoked while client holds cached authorization. | Atomic bump forces Cache MISS; `DENY` |
| **S43-21** | **Spoofed Forwarding Header** | Untrusted peer IP sends forged `X-Forwarded-For: 10.0.0.1`. | Header ignored; direct peer IP evaluated; `DENY` |
| **S43-22** | **Cross-Institutional Boundary** | Target resource belongs to another university tenant context. | `DENY` (`INSTITUTIONAL_MISMATCH`) |
| **S43-23** | **Concurrent Policy Mutation OCC** | Two admins update same policy concurrently with stale version. | First succeeds; second gets `409 Conflict` |
| **S43-24** | **Privacy Preservation in Audit** | Evaluation on student counseling or grade card logs audit event. | PII/Sensitive content redacted from payload |
| **S43-25** | **Unexpected Engine Error** | Python runtime exception raised during condition evaluation. | Caught by PEP; `DENY` (`FAIL_SECURE_DENY`) |
| **S43-26** | **Role Mutation Cache Invalidation** | Role permission revoked; all 500 assigned users instantly lose access. | `DENY` (`PERMISSION_MISSING`) via `rv` bump |
| **S43-27** | **Explicit Policy Effect Semantics** | Verify outcomes for `PERMIT`, `DENY`, `NOT_APPLICABLE`, `INDETERMINATE`. | Correctly combines to `ALLOW` or `DENY` |
| **S43-28** | **Attribute Registry Enforcement** | Admin attempts to author policy referencing unregistered attribute. | Rejected with `422 Unprocessable Entity` |
| **S43-29** | **DSL Schema Compatibility** | Policy with incompatible/obsolete DSL version evaluated by engine. | Evaluates to `INDETERMINATE` -> `DENY` |
| **S43-30** | **Concurrent Authz vs Revocation** | High-concurrency race: authorization read during simultaneous revocation. | Zero stale `ALLOW` returned across 50 tasks |
| **S43-31** | **Authoritative Version Outbox Sync** | Assignment revoked; outbox record committed in same DB transaction. | Cache syncs via outbox; subsequent call misses |
| **S43-32** | **Multiple-Role Cache Fingerprint** | User holds multiple roles; mutating one role invalidates composite fingerprint. | Cache MISS via altered `role_vector_hash` |
| **S43-33** | **Decoupled Resolution vs Ownership** | Non-ownership operation on valid resource passes without ownership check. | `ALLOW` (`PERMITTED`) |
| **S43-34** | **Policy Provenance & Content Hash** | Policy conditions edited; content hash changes; unapproved activation fails. | `403 Forbidden` (`UNAPPROVED_HASH`) |
| **S43-35** | **Ambiguous Forwarding Chain** | Forwarding chain contains only trusted proxies without client IP. | Rejected with `400 Bad Request` |
| **S43-36** | **DSL Resource Limits & Empty Group** | Admin authors policy with empty condition group or >10 rules. | Rejected with `422 Unprocessable Entity` |
| **S43-37** | **MFA Freshness & Assurance Check** | Critical action accessed with MFA session age > 15 minutes. | `DENY` (`ENVIRONMENT_RESTRICTED`) |
| **S43-38** | **Database Privilege Immutability** | Database user `erp_app` attempts UPDATE or DELETE on audit table. | PostgreSQL trigger aborts transaction |
| **S43-39** | **Verifiable Revocation Fencing** | Request initiated after committed revocation transaction cannot evaluate to ALLOW using stale cache. | `DENY` (`PERMISSION_MISSING` / `AUTHORITATIVE_FENCE`) |
| **S43-40** | **SoD Author Independence** | Original policy author attempts to approve or activate policy after modifications by a second editor. | `403 Forbidden` (`SOD_AUTHOR_INDEPENDENCE_VIOLATION`) |
| **S43-41** | **Approval Content Hash Invalidation** | Draft policy approved; author or editor modifies conditions before activation; activation attempted. | `403 Forbidden` (`UNAPPROVED_CONTENT_HASH`) |
| **S43-42** | **Proxy Hop Limit Enforcement** | Client request presents `X-Forwarded-For` chain with >5 proxy hops exceeding `MAX_PROXY_HOPS`. | Rejected with `400 Bad Request` (`EXCESSIVE_PROXY_HOPS`) |
| **S43-43** | **Unverified Campus CIDR Rejection** | Request matches illustrative placeholder campus CIDR in non-verified production environment. | Evaluates to `False`; `DENY` (`ENVIRONMENT_RESTRICTED`) |
| **S43-44** | **DSL Truth Table Determinism** | Exhaustive verification of `ALL_OF`, `ANY_OF`, `NONE_OF` truth tables including `INDETERMINATE` propagation. | Deterministic evaluation matches formal specification |
| **S43-45** | **Live Session Revocation Guard** | Revoked session in database attempts `CRITICAL` action with valid unexpired JWT MFA claims. | `DENY` (`SESSION_REVOKED` / `MFA_INVALID`) |

### Concurrency Stress Test Requirement:
- A dedicated concurrency test will execute simultaneous role assignment revocation, role permission mutation, and authorization evaluation under `asyncio.gather` across 50 concurrent tasks to verify that zero stale `ALLOW` decisions are ever leaked under race conditions.

---

**Document Approval**: Architecture Specification v3.4 Completed — Stage 4.3 Policy Decision Point Architecture Refined. Ready for Final Sign-off.
