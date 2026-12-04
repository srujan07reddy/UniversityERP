from typing import Any, List, Optional
from fastapi import status
from app.core.exceptions import BaseAppException, ConflictException, NotFoundException, AuthorizationException


class AccessControlException(BaseAppException):
    """Base exception for all authorization and access-control errors."""
    def __init__(
        self,
        message: str = "Access control error",
        code: str = "ACCESS_CONTROL_ERROR",
        status_code: int = status.HTTP_400_BAD_REQUEST,
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, code=code, status_code=status_code, details=details)


class OptimisticLockException(ConflictException):
    """Raised when concurrent modification of a role is detected via stale version counter."""
    def __init__(
        self,
        message: str = "Role version conflict: concurrent modification detected",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "OPTIMISTIC_LOCK_CONFLICT"


class SystemRoleProtectedError(AuthorizationException):
    """Raised when an operation attempts to mutate or delete an immutable system role."""
    def __init__(
        self,
        message: str = "System roles cannot be modified or deleted via standard APIs",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "SYSTEM_ROLE_PROTECTED"


class SelfPrivilegeEscalationError(AuthorizationException):
    """Raised when an administrative actor attempts to modify or elevate their own roles or scopes."""
    def __init__(
        self,
        message: str = "Self-privilege escalation prohibited: administrators cannot assign or elevate their own roles",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "SELF_PRIVILEGE_ESCALATION"


class RoleNotFoundError(NotFoundException):
    """Raised when a specified role ID or code does not exist."""
    def __init__(
        self,
        message: str = "The specified role was not found",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "ROLE_NOT_FOUND"


class PermissionNotFoundError(NotFoundException):
    """Raised when a specified permission ID or code does not exist."""
    def __init__(
        self,
        message: str = "The specified permission was not found",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "PERMISSION_NOT_FOUND"


class RoleDeletionRestrictedError(ConflictException):
    """Raised when role deletion is blocked by dependent history, assignments, or system protection."""
    def __init__(
        self,
        message: str = "Role cannot be hard-deleted because historical records or assignments exist. Use deprecation instead.",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "ROLE_DELETION_RESTRICTED"


class RoleAssignmentNotFoundError(NotFoundException):
    """Raised when a specified role assignment ID is not found."""
    def __init__(
        self,
        message: str = "The specified user role assignment was not found",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "ROLE_ASSIGNMENT_NOT_FOUND"


class DuplicateAssignmentError(ConflictException):
    """Raised when an active role assignment already exists for the same user, role, and scope."""
    def __init__(
        self,
        message: str = "An active assignment for this role and scope already exists for the user",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "DUPLICATE_ROLE_ASSIGNMENT"


class InvalidScopeError(AccessControlException):
    """Raised when an invalid scope type or scope unit combination is requested."""
    def __init__(
        self,
        message: str = "Invalid scope configuration",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, code="INVALID_SCOPE_CONFIGURATION", status_code=422, details=details)


class LastAdministratorProtectionError(AuthorizationException):
    """Raised when an operation would eliminate or demote the last remaining active apex administrator."""
    def __init__(
        self,
        message: str = "Cannot revoke or demote the last remaining active apex administrator",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "LAST_ADMINISTRATOR_PROTECTION"


class ScopeAccessDeniedError(AuthorizationException):
    """Raised when a user attempts an operation on a target resource/unit outside their authorized scope."""
    def __init__(
        self,
        message: str = "Access denied: target unit or resource is outside the user's authorized organizational scope",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = "SCOPE_ACCESS_DENIED"


# ==============================================================================
# Stage 4.3 Exceptions: ABAC, PAP, PDP, Environmental Trust
# ==============================================================================

class PolicyNotFoundError(NotFoundException):
    """Raised when a requested authorization policy does not exist."""
    def __init__(self, message: str = "The specified authorization policy was not found", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "POLICY_NOT_FOUND"


class PolicyValidationError(AccessControlException):
    """Raised when a policy DSL or attribute reference fails validation."""
    def __init__(self, message: str = "Policy DSL validation failed", details: Optional[List[Any]] = None):
        super().__init__(message=message, code="POLICY_VALIDATION_ERROR", status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, details=details)


class PolicySoDViolationError(AuthorizationException):
    """Raised when policy approval or activation violates Separation of Duties."""
    def __init__(
        self,
        message: str = "Separation of Duties violation: author or editor cannot approve or activate this policy",
        code: str = "SOD_VIOLATION",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = code


class UnapprovedContentHashError(AuthorizationException):
    """Raised when activating a policy whose current content hash or version has not been approved."""
    def __init__(
        self,
        message: str = "Policy activation blocked: current version and content hash lack valid approval",
        code: str = "UNAPPROVED_CONTENT_HASH",
        details: Optional[List[Any]] = None,
    ):
        super().__init__(message=message, details=details)
        self.code = code


class NetworkZoneNotFoundError(NotFoundException):
    """Raised when a requested network zone does not exist."""
    def __init__(self, message: str = "The specified network zone was not found", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "NETWORK_ZONE_NOT_FOUND"


class EmptyForwardedHeaderException(AccessControlException):
    """Raised when a trusted proxy omits X-Forwarded-For."""
    def __init__(self, message: str = "Missing or empty X-Forwarded-For from trusted proxy", details: Optional[List[Any]] = None):
        super().__init__(message=message, code="EMPTY_FORWARDED_HEADER", status_code=status.HTTP_400_BAD_REQUEST, details=details)


class MalformedForwardedHeaderException(AccessControlException):
    """Raised when X-Forwarded-For contains invalid or empty IP hops."""
    def __init__(self, message: str = "Malformed X-Forwarded-For header", details: Optional[List[Any]] = None):
        super().__init__(message=message, code="MALFORMED_FORWARDED_HEADER", status_code=status.HTTP_400_BAD_REQUEST, details=details)


class ExcessiveProxyHopsException(AccessControlException):
    """Raised when X-Forwarded-For exceeds MAX_PROXY_HOPS."""
    def __init__(self, message: str = "Forwarding chain length exceeds maximum allowed hops", details: Optional[List[Any]] = None):
        super().__init__(message=message, code="EXCESSIVE_PROXY_HOPS", status_code=status.HTTP_400_BAD_REQUEST, details=details)


class AmbiguousProxyChainException(AccessControlException):
    """Raised when all hops in X-Forwarded-For belong to trusted proxies."""
    def __init__(self, message: str = "All hops in forwarding chain are trusted proxies; client IP ambiguous", details: Optional[List[Any]] = None):
        super().__init__(message=message, code="AMBIGUOUS_PROXY_CHAIN", status_code=status.HTTP_400_BAD_REQUEST, details=details)


# ==============================================================================
# Stage 4.4 Exceptions: Separation of Duties, Two-Person Approvals, Delegations
# ==============================================================================

class SoDConflictError(ConflictException):
    """Raised when a role assignment, role mutation, or delegation creates a toxic Separation of Duties conflict."""
    def __init__(self, message: str = "Separation of Duties conflict detected", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "SOD_CONFLICT_DETECTED"


class SubDelegationProhibitedError(AuthorizationException):
    """Raised when a delegatee attempts to further sub-delegate authority acquired via delegation."""
    def __init__(self, message: str = "Sub-delegation is strictly prohibited: only substantive role assignments may be delegated", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "SUB_DELEGATION_PROHIBITED"


class DelegationContainmentError(AuthorizationException):
    """Raised when a delegation attempts to grant permissions or organizational scope beyond the delegator's authority."""
    def __init__(self, message: str = "Delegation exceeds delegator's permitted permissions or organizational scope", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "DELEGATION_CONTAINMENT_VIOLATION"


class DelegationNotFoundError(NotFoundException):
    """Raised when a requested delegation record does not exist."""
    def __init__(self, message: str = "The specified delegation was not found", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "DELEGATION_NOT_FOUND"


class ApprovalRequestNotFoundError(NotFoundException):
    """Raised when a requested two-person approval record does not exist."""
    def __init__(self, message: str = "The specified approval request was not found", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "APPROVAL_REQUEST_NOT_FOUND"


class TwoPersonQuorumViolationError(AuthorizationException):
    """Raised when an approval step violates requester/recommender/approver independence."""
    def __init__(self, message: str = "Two-person quorum violation: requester cannot endorse or approve their own request", details: Optional[List[Any]] = None):
        super().__init__(message=message, details=details)
        self.code = "TWO_PERSON_QUORUM_VIOLATION"

