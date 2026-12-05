export interface APIResponse<T> {
  success: boolean;
  data: T;
  message?: string | null;
  request_id?: string | null;
  timestamp?: string;
}

export interface APIErrorDetail {
  field?: string | null;
  message: string;
}

export interface APIErrorResponse {
  success: false;
  error: {
    code: string;
    message: string;
    details?: APIErrorDetail[];
  };
  request_id?: string | null;
}

export interface UserProfile {
  first_name?: string | null;
  middle_name?: string | null;
  last_name?: string | null;
  display_name?: string | null;
  date_of_birth?: string | null;
  avatar_url?: string | null;
  gender?: string | null;
  blood_group?: string | null;
  address_line1?: string | null;
  address_line2?: string | null;
  city?: string | null;
  state?: string | null;
  country?: string | null;
  postal_code?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  emergency_contact_relationship?: string | null;
}

export interface UserResponse {
  id: string;
  username: string;
  email: string;
  phone?: string | null;
  user_type: string;
  account_status: string;
  email_verified: boolean;
  phone_verified: boolean;
  mfa_enabled: boolean;
  last_login_at?: string | null;
  created_at: string;
  updated_at: string;
  profile?: UserProfile | null;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: UserResponse;
}

export interface OrganizationMembership {
  id: string;
  user_id: string;
  unit_id: string;
  membership_type: string;
  is_primary: boolean;
  effective_from: string;
  effective_until?: string | null;
  status: string;
}

export interface IdentityFootprintResponse {
  user_id: string;
  username: string;
  email: string;
  user_type: string;
  account_status: string;
  linked_student?: Record<string, unknown> | null;
  linked_staff?: Record<string, unknown> | null;
  organization_memberships: OrganizationMembership[];
}

export interface EffectivePermissionItem {
  permission_code: string;
  scope_type: string;
  scope_unit_id?: string | null;
  scope_unit_name?: string | null;
  role_code?: string;
  via_delegation?: boolean;
}

export interface UserEffectiveScopesResponse {
  user_id: string;
  effective_permissions: EffectivePermissionItem[];
}

export interface NotificationDeliveryLog {
  id: string;
  channel: string;
  attempt_number: number;
  status: string;
  provider_response?: string | null;
  attempted_at: string;
}

export interface NotificationResponse {
  id: string;
  recipient_id: string;
  channel: string;
  category: string;
  title: string;
  message: string;
  entity_type?: string | null;
  entity_id?: string | null;
  status: string;
  is_read: boolean;
  read_at?: string | null;
  retry_count: number;
  created_at: string;
  delivery_logs: NotificationDeliveryLog[];
}

export interface WorkflowTaskResponse {
  id: string;
  instance_id: string;
  stage_code: string;
  stage_name: string;
  branch_code?: string | null;
  is_mandatory: boolean;
  status: string;
  assigned_user_id?: string | null;
  assigned_role_code?: string | null;
  required_permission?: string | null;
  scope_unit_id?: string | null;
  due_at?: string | null;
  warning_at?: string | null;
  sla_paused: boolean;
  escalation_level: number;
  version: number;
  created_at: string;
}

export interface WorkflowAnalyticsResponse {
  total_instances: number;
  pending_instances: number;
  approved_instances: number;
  completed_instances: number;
  rejected_instances: number;
  escalated_tasks: number;
}

export type WorkspaceRoleKey =
  | 'SYSTEM_ADMIN'
  | 'EXECUTIVE'
  | 'DEAN'
  | 'HOD'
  | 'FACULTY'
  | 'COE'
  | 'FINANCE'
  | 'PLACEMENT'
  | 'STUDENT';

export interface PortalWidgetDefinition {
  id: string;
  title: string;
  description: string;
  category: 'ACADEMIC' | 'TECHNICAL' | 'MANAGEMENT' | 'SCIENTIFIC' | 'GOVERNANCE';
  requiredPermission?: string;
  badge?: string;
  metricLabel?: string;
  metricValue?: string;
}

export interface PortalContext {
  workspaceRole: WorkspaceRoleKey;
  availableWorkspaces: WorkspaceRoleKey[];
  schoolCode: string;
  departmentCode: string;
  programmeCode: string;
  specializationCode: string;
  templateId: string;
  templateTitle: string;
  layoutVariant: 'institutional' | 'technical' | 'management' | 'scientific';
  widgets: PortalWidgetDefinition[];
}

export interface TimetableSlotResponse {
  id: string;
  course_offering_id: string;
  day_of_week: string;
  start_time: string;
  end_time: string;
  room_code: string;
  slot_type: string;
}

export interface TimetableSlotInput {
  course_offering_id: string;
  day_of_week: string;
  start_time: string;
  end_time: string;
  room_code: string;
  slot_type: string;
}

export interface StaffLeaveRequestResponse {
  id: string;
  staff_id: string;
  staff_code: string;
  staff_name: string;
  department_id: string;
  school_id?: string | null;
  leave_type: string;
  start_date: string;
  end_date: string;
  reason: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  decision_reason?: string | null;
  reviewed_by_id?: string | null;
  reviewed_at?: string | null;
  created_at: string;
  updated_at: string;
}

export interface StaffLeaveRequestInput {
  leave_type: string;
  start_date: string;
  end_date: string;
  reason: string;
}

export interface CourseOfferingResponse {
  id: string;
  offering_code: string;
  academic_year_id: string;
  semester_id: string;
  course_id: string;
  department_id: string;
  max_capacity: number;
  status: string;
  timetable_slots: TimetableSlotResponse[];
}

export interface CourseEnrollmentResponse {
  id: string;
  student_id: string;
  course_offering_id: string;
  enrollment_status: string;
  credits: number;
  enrolled_at: string;
}

export interface StudentAttendanceSummaryResponse {
  student_id: string;
  course_offering_id?: string | null;
  total_sessions: number;
  attended_sessions: number;
  attendance_percentage: number;
  is_eligible_75: boolean;
}

export interface BiometricPunchLogResponse {
  id: string;
  device_code: string;
  biometric_identifier: string;
  punch_type: string;
  punched_at: string;
  matched_user_id?: string | null;
  matched_staff_id?: string | null;
  matched_student_id?: string | null;
  sync_status: string;
  idempotency_key: string;
}

export interface ExamScheduleResponse {
  id: string;
  exam_code: string;
  semester_id: string;
  course_offering_id: string;
  exam_type: string;
  exam_date: string;
  start_time: string;
  end_time: string;
  hall_code: string;
  max_marks: number;
  passing_marks: number;
  status: string;
}

export interface ExamMarkResponse {
  id: string;
  registration_id: string;
  exam_schedule_id: string;
  student_id: string;
  marks_obtained: number;
  is_absent: boolean;
  grade_letter?: string | null;
  grade_points?: number | null;
  status: string;
}

export interface FeePaymentResponse {
  id: string;
  receipt_number: string;
  invoice_id: string;
  amount: string;
  payment_method: string;
  status: string;
  paid_at: string;
}

export interface StudentFeeInvoiceResponse {
  id: string;
  invoice_number: string;
  student_id: string;
  fee_structure_id: string;
  total_amount: string;
  paid_amount: string;
  balance_amount: string;
  status: string;
  due_date: string;
  payments: FeePaymentResponse[];
}

export interface PlacementDriveResponse {
  id: string;
  drive_code: string;
  company_id: string;
  role_title: string;
  ctc_lpa: string;
  min_cgpa: string;
  drive_date: string;
  status: string;
}

export interface ResearchProjectResponse {
  id: string;
  project_code: string;
  title: string;
  funding_agency: string;
  sanctioned_amount: string;
  start_date: string;
  status: string;
}

export interface HostelRoomResponse {
  id: string;
  block_id: string;
  room_number: string;
  capacity: number;
  occupied_count: number;
  status: string;
}

export interface TransportRouteResponse {
  id: string;
  route_code: string;
  route_name: string;
  vehicle_number: string;
  seat_capacity: number;
  occupied_seats: number;
}

export interface LibraryBookResponse {
  id: string;
  isbn: string;
  title: string;
  author: string;
  total_copies: number;
  available_copies: number;
}

export interface ExecutiveKPIDashboardResponse {
  active_students: number;
  active_staff: number;
  active_course_offerings: number;
  attendance_sessions_total: number;
  total_fee_billed: number;
  total_fee_collected: number;
  total_fee_outstanding: number;
  placement_drives_open: number;
  verified_placement_offers: number;
  active_research_projects: number;
  iqac_verified_records: number;
  hostel_beds_occupied: number;
  transport_seats_occupied: number;
  pending_workflows: number;
  biometric_punches_logged: number;
  generated_at: string;
}

export interface CommunicationCampaignResponse {
  id: string;
  campaign_code: string;
  title: string;
  channel: string;
  target_audience: string;
  status: string;
  dispatched_count: number;
  dispatched_at?: string | null;
}
