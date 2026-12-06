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
  scopes?: Array<{
    role_code: string;
    scope_type: string;
    scope_unit_id?: string | null;
    scope_unit_name?: string | null;
  }>;
}

export interface UserEffectiveScopesResponse {
  user_id: string;
  effective_permissions: EffectivePermissionItem[];
}

export type ProfileFieldType = 'text' | 'textarea' | 'number' | 'date' | 'email' | 'phone' | 'select' | 'boolean';

export interface ProfileFormField {
  key: string;
  label: string;
  field_type: ProfileFieldType;
  enabled: boolean;
  required: boolean;
  custom: boolean;
  options: string[];
  order: number;
}

export type ProfileFieldConfigurationInput = Omit<ProfileFormField, 'custom'>;

export interface ProfileRole {
  code: string;
  name: string;
}

export interface ProfileFormResponse {
  role_code: string;
  role_name: string;
  fields: ProfileFormField[];
  values: Record<string, unknown>;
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
  od_reason_label?: string | null;
  od_reason_other: boolean;
  proof_file_name?: string | null;
  proof_content_type?: string | null;
  proof_size_bytes?: number | null;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  requester_role: string;
  current_approver_role?: string | null;
  decision_reason?: string | null;
  reviewed_by_id?: string | null;
  reviewed_at?: string | null;
  approvals: Array<{
    stage_role: string;
    decision: string;
    decision_reason?: string | null;
    created_at: string;
  }>;
  created_at: string;
  updated_at: string;
}

export interface StaffLeaveRequestInput {
  leave_type: string;
  start_date: string;
  end_date: string;
  reason: string;
  od_reason_id?: string;
  od_reason_other?: boolean;
}

export interface StudentOnDutyRequestResponse {
  id: string;
  student_id: string;
  admission_number: string;
  student_name: string;
  section_id: string;
  section_name: string;
  department_id: string;
  school_id?: string | null;
  start_date: string;
  end_date: string;
  reason: string;
  od_reason_label?: string | null;
  od_reason_other: boolean;
  proof_file_name?: string | null;
  proof_content_type?: string | null;
  proof_size_bytes?: number | null;
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
  current_stage?: 'CLASS_COORDINATOR' | 'HOD' | 'DEAN' | null;
  actions: Array<{
    stage: string;
    decision: string;
    remarks?: string | null;
    created_at: string;
  }>;
  created_at: string;
  updated_at: string;
}

export interface StudentOnDutyRequestInput {
  start_date: string;
  end_date: string;
  reason: string;
  od_reason_id?: string;
  od_reason_other?: boolean;
}

export interface OnDutyReason {
  id: string;
  school_id: string;
  label: string;
  is_active: boolean;
}

export interface OnDutyReasonSchool {
  school_id: string;
  school_name: string;
}

export interface OnDutyReasonAdminDirectory {
  schools: OnDutyReasonSchool[];
  reasons: OnDutyReason[];
}

export interface ClassCoordinatorFaculty {
  staff_id: string;
  staff_code: string;
  name: string;
  designation: string;
  department_id: string;
  assigned_section_id?: string | null;
}

export interface ClassCoordinatorSection {
  section_id: string;
  batch_id: string;
  department_id: string;
  section_name: string;
  capacity: number;
  batch_name: string;
  program_name: string;
  department_name: string;
  coordinator_staff_id?: string | null;
  coordinator_staff_code?: string | null;
  coordinator_name?: string | null;
}

export interface ClassCoordinatorBatch {
  batch_id: string;
  batch_name: string;
  program_id: string;
  program_name: string;
  department_name: string;
  academic_year_id?: string | null;
  current_semester_number: number;
  total_semesters: number;
}

export interface ClassCoordinatorDirectory {
  sections: ClassCoordinatorSection[];
  batches: ClassCoordinatorBatch[];
  faculty: ClassCoordinatorFaculty[];
}

export interface ClassSectionInput {
  batch_id: string;
  section_name: string;
  capacity?: number;
}

export interface ClassSectionUpdate {
  section_name: string;
  capacity: number;
}

export interface AcademicSemester {
  id: string;
  academic_year_id: string;
  semester_number: number;
  semester_name: string;
  semester_type: string;
  status: string;
}

export interface CourseCatalogItem {
  id: string;
  department_id: string;
  course_code: string;
  course_name: string;
  credits: number;
  status: string;
}

export interface CourseOfferingInput {
  offering_code: string;
  academic_year_id: string;
  semester_id: string;
  course_id: string;
  department_id: string;
  section_id: string;
  faculty_id: string;
  max_capacity: number;
}

export interface ClassCoordinatorRosterStudent {
  student_id: string;
  admission_number: string;
  register_number?: string | null;
  roll_number?: string | null;
  first_name: string;
  middle_name?: string | null;
  last_name: string;
  current_semester: number;
  student_status: string;
}

export interface ClassCoordinatorRoster {
  section?: ClassCoordinatorSection | null;
  students: ClassCoordinatorRosterStudent[];
  total: number;
  page: number;
  page_size: number;
}

export interface ClassCoordinatorStudentDetail {
  id: string;
  user_id?: string | null;
  admission_number: string;
  register_number?: string | null;
  roll_number?: string | null;
  first_name: string;
  middle_name?: string | null;
  last_name: string;
  date_of_birth: string;
  gender: string;
  blood_group?: string | null;
  nationality: string;
  religion?: string | null;
  community?: string | null;
  caste?: string | null;
  aadhar_number?: string | null;
  personal_email?: string | null;
  institutional_email?: string | null;
  phone_number?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  emergency_contact_relationship?: string | null;
  permanent_address?: string | null;
  current_address?: string | null;
  father_name?: string | null;
  father_phone?: string | null;
  father_occupation?: string | null;
  mother_name?: string | null;
  mother_phone?: string | null;
  mother_occupation?: string | null;
  guardian_name?: string | null;
  guardian_phone?: string | null;
  department_id: string;
  program_id: string;
  batch_id?: string | null;
  section_id?: string | null;
  admission_date: string;
  admission_category: string;
  current_semester: number;
  student_status: string;
  status_change_date?: string | null;
  status_reason?: string | null;
  extra_data?: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
  academic_records: Array<{
    id: string;
    student_id: string;
    qualification: string;
    institution_name: string;
    board_or_university: string;
    year_of_passing: number;
    percentage_or_cgpa: string;
    register_number?: string | null;
    stream_or_specialization?: string | null;
    remarks?: string | null;
    created_at: string;
    updated_at: string;
  }>;
  enrollments: Array<{
    id: string;
    student_id: string;
    academic_year_id: string;
    semester_id?: string | null;
    program_id: string;
    batch_id?: string | null;
    section_id?: string | null;
    semester_number: number;
    enrollment_date: string;
    enrollment_status: string;
    remarks?: string | null;
    created_at: string;
    updated_at: string;
  }>;
  lifecycle_events: Array<{
    id: string;
    student_id: string;
    event_type: string;
    previous_status?: string | null;
    new_status?: string | null;
    reason?: string | null;
    performed_by_id?: string | null;
    metadata_json?: Record<string, unknown> | null;
    created_at: string;
  }>;
}

export interface StaffDirectoryEntry {
  id: string;
  user_id?: string | null;
  staff_id: string;
  employee_code?: string;
  school_id?: string | null;
  department_id: string;
  first_name: string;
  middle_name?: string | null;
  last_name: string;
  designation?: string | null;
  staff_type: string;
  employment_status?: string;
  institutional_email?: string | null;
  phone_number?: string | null;
}

export interface StaffDetailResponse extends StaffDirectoryEntry {
  biometric_id?: string | null;
  date_of_birth: string;
  gender: string;
  blood_group?: string | null;
  nationality: string;
  pan_number?: string | null;
  aadhar_number?: string | null;
  personal_email?: string | null;
  emergency_contact_name?: string | null;
  emergency_contact_phone?: string | null;
  emergency_contact_relationship?: string | null;
  permanent_address?: string | null;
  current_address?: string | null;
  employment_type: string;
  highest_qualification?: string | null;
  specialization_area?: string | null;
  date_of_joining: string;
  probation_end_date?: string | null;
  date_of_relieving?: string | null;
  relieving_reason?: string | null;
  notice_period_days: number;
  status_change_date?: string | null;
  status_reason?: string | null;
  extra_data?: Record<string, unknown> | null;
  qualifications: Array<{
    id: string;
    degree: string;
    discipline_or_field: string;
    institution_name: string;
    board_or_university: string;
    year_of_passing: number;
    percentage_or_cgpa?: string | null;
    certificate_url?: string | null;
    remarks?: string | null;
  }>;
  experience_records: Array<{
    id: string;
    organization_name: string;
    designation: string;
    experience_type: string;
    start_date: string;
    end_date?: string | null;
    roles_and_responsibilities?: string | null;
    relieving_reason?: string | null;
  }>;
  department_affiliations: Array<{
    id: string;
    department_id: string;
    affiliation_type: string;
    role_title?: string | null;
    start_date: string;
    end_date?: string | null;
    is_active: boolean;
    remarks?: string | null;
  }>;
  lifecycle_events: Array<{
    id: string;
    event_type: string;
    previous_status?: string | null;
    new_status?: string | null;
    reason?: string | null;
    performed_by_id?: string | null;
    metadata_json?: Record<string, unknown> | null;
    created_at: string;
  }>;
}

export interface CrossSchoolFacultyCandidate {
  id: string;
  staff_id: string;
  first_name: string;
  last_name: string;
  designation: string;
  staff_type: string;
  department_id: string;
  school_id: string;
}

export interface CourseOfferingResponse {
  id: string;
  offering_code: string;
  academic_year_id: string;
  semester_id: string;
  course_id: string;
  department_id: string;
  section_id?: string | null;
  faculty_id?: string | null;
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
