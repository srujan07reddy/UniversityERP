import { apiDownload, apiRequest } from '@/services/api';
import type {
  CommunicationCampaignResponse,
  CourseEnrollmentResponse,
  CourseOfferingResponse,
  ExamMarkResponse,
  ExamScheduleResponse,
  BiometricPunchLogResponse,
  ExecutiveKPIDashboardResponse,
  HostelRoomResponse,
  LibraryBookResponse,
  PlacementDriveResponse,
  ResearchProjectResponse,
  StudentAttendanceSummaryResponse,
  StudentFeeInvoiceResponse,
  StaffLeaveRequestInput,
  StaffLeaveRequestResponse,
  StudentOnDutyRequestInput,
  StudentOnDutyRequestResponse,
  ClassCoordinatorDirectory,
  ClassCoordinatorRoster,
  ClassCoordinatorStudentDetail,
  ClassSectionInput,
  ClassSectionUpdate,
  AcademicSemester,
  CourseCatalogItem,
  CourseOfferingInput,
  OnDutyReason,
  OnDutyReasonAdminDirectory,
  TimetableSlotInput,
  TimetableSlotResponse,
  TransportRouteResponse,
} from '@/types';

export const coreErpService = {
  async listOfferings(): Promise<CourseOfferingResponse[]> {
    const res = await apiRequest<CourseOfferingResponse[]>('/academics/offerings');
    return res.data;
  },

  async listCoursesForDepartment(departmentId: string): Promise<CourseCatalogItem[]> {
    const res = await apiRequest<CourseCatalogItem[]>(
      `/organization/departments/${encodeURIComponent(departmentId)}/courses`
    );
    return res.data;
  },

  async listSemestersForAcademicYear(academicYearId: string): Promise<AcademicSemester[]> {
    const res = await apiRequest<AcademicSemester[]>(
      `/organization/academic-years/${encodeURIComponent(academicYearId)}/semesters`
    );
    return res.data;
  },

  async createCourseOffering(input: CourseOfferingInput): Promise<CourseOfferingResponse> {
    const res = await apiRequest<CourseOfferingResponse>('/academics/offerings', {
      method: 'POST',
      body: JSON.stringify(input),
    });
    return res.data;
  },

  async listMyEnrollments(): Promise<CourseEnrollmentResponse[]> {
    const res = await apiRequest<CourseEnrollmentResponse[]>('/academics/enrollments/my');
    return res.data;
  },

  async listTimetableSlots(): Promise<TimetableSlotResponse[]> {
    const res = await apiRequest<TimetableSlotResponse[]>('/academics/timetable-slots');
    return res.data;
  },

  async createTimetableSlot(input: TimetableSlotInput): Promise<TimetableSlotResponse> {
    const res = await apiRequest<TimetableSlotResponse>('/academics/timetable-slots', {
      method: 'POST',
      body: JSON.stringify(input),
    });
    return res.data;
  },

  async updateTimetableSlot(slotId: string, input: TimetableSlotInput): Promise<TimetableSlotResponse> {
    const res = await apiRequest<TimetableSlotResponse>(
      `/academics/timetable-slots/${encodeURIComponent(slotId)}`,
      { method: 'PUT', body: JSON.stringify(input) }
    );
    return res.data;
  },

  async deleteTimetableSlot(slotId: string): Promise<TimetableSlotResponse> {
    const res = await apiRequest<TimetableSlotResponse>(
      `/academics/timetable-slots/${encodeURIComponent(slotId)}`,
      { method: 'DELETE' }
    );
    return res.data;
  },

  async listMyLeaveRequests(): Promise<StaffLeaveRequestResponse[]> {
    const res = await apiRequest<StaffLeaveRequestResponse[]>('/staff/leave-requests/mine');
    return res.data;
  },

  async submitLeaveRequest(input: StaffLeaveRequestInput, proof?: File): Promise<StaffLeaveRequestResponse> {
    const body = new FormData();
    body.append('data', JSON.stringify(input));
    if (proof) body.append('proof', proof);
    const res = await apiRequest<StaffLeaveRequestResponse>('/staff/leave-requests', {
      method: 'POST',
      body,
    });
    return res.data;
  },

  async listStaffOnDutyReasons(): Promise<OnDutyReason[]> {
    const res = await apiRequest<OnDutyReason[]>('/staff/leave-requests/on-duty-reasons');
    return res.data;
  },

  async listSchoolLeaveRequests(status?: string): Promise<StaffLeaveRequestResponse[]> {
    const query = status ? `?status=${encodeURIComponent(status)}` : '';
    const res = await apiRequest<StaffLeaveRequestResponse[]>(`/staff/leave-requests${query}`);
    return res.data;
  },

  async decideLeaveRequest(
    requestId: string,
    decision: 'APPROVED' | 'REJECTED',
    decisionReason?: string
  ): Promise<StaffLeaveRequestResponse> {
    const res = await apiRequest<StaffLeaveRequestResponse>(
      `/staff/leave-requests/${encodeURIComponent(requestId)}/decision`,
      {
        method: 'POST',
        body: JSON.stringify({ decision, decision_reason: decisionReason }),
      }
    );
    return res.data;
  },

  async downloadMyLeaveProof(requestId: string): Promise<Blob> {
    return apiDownload(`/staff/leave-requests/mine/${encodeURIComponent(requestId)}/proof`);
  },

  async downloadStaffLeaveProof(requestId: string): Promise<Blob> {
    return apiDownload(`/staff/leave-requests/${encodeURIComponent(requestId)}/proof`);
  },

  async listMyStudentOnDutyRequests(): Promise<StudentOnDutyRequestResponse[]> {
    const res = await apiRequest<StudentOnDutyRequestResponse[]>('/students/on-duty-requests/mine');
    return res.data;
  },

  async submitStudentOnDutyRequest(
    input: StudentOnDutyRequestInput,
    proof: File
  ): Promise<StudentOnDutyRequestResponse> {
    const body = new FormData();
    body.append('data', JSON.stringify(input));
    body.append('proof', proof);
    const res = await apiRequest<StudentOnDutyRequestResponse>('/students/on-duty-requests', {
      method: 'POST',
      body,
    });
    return res.data;
  },

  async listStudentOnDutyReasons(): Promise<OnDutyReason[]> {
    const res = await apiRequest<OnDutyReason[]>('/students/on-duty-requests/reasons');
    return res.data;
  },

  async getManagedOnDutyReasons(): Promise<OnDutyReasonAdminDirectory> {
    const res = await apiRequest<OnDutyReasonAdminDirectory>('/academic/on-duty-reasons');
    return res.data;
  },

  async createOnDutyReason(schoolId: string, label: string): Promise<OnDutyReasonAdminDirectory> {
    const res = await apiRequest<OnDutyReasonAdminDirectory>('/academic/on-duty-reasons', {
      method: 'POST',
      body: JSON.stringify({ school_id: schoolId, label }),
    });
    return res.data;
  },

  async deactivateOnDutyReason(reasonId: string): Promise<OnDutyReasonAdminDirectory> {
    const res = await apiRequest<OnDutyReasonAdminDirectory>(
      `/academic/on-duty-reasons/${encodeURIComponent(reasonId)}`,
      { method: 'DELETE' }
    );
    return res.data;
  },

  async listStudentOnDutyReviewQueue(): Promise<StudentOnDutyRequestResponse[]> {
    const res = await apiRequest<StudentOnDutyRequestResponse[]>('/students/on-duty-requests/review');
    return res.data;
  },

  async decideStudentOnDutyRequest(
    requestId: string,
    decision: 'APPROVED' | 'REJECTED' | 'FORWARD_TO_DEAN',
    remarks?: string
  ): Promise<StudentOnDutyRequestResponse> {
    const res = await apiRequest<StudentOnDutyRequestResponse>(
      `/students/on-duty-requests/${encodeURIComponent(requestId)}/decision`,
      {
        method: 'POST',
        body: JSON.stringify({ decision, remarks }),
      }
    );
    return res.data;
  },

  async downloadStudentOnDutyProof(requestId: string): Promise<Blob> {
    return apiDownload(`/students/on-duty-requests/${encodeURIComponent(requestId)}/proof`);
  },

  async getClassCoordinatorDirectory(): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>('/academic/class-coordinators');
    return res.data;
  },

  async getMyClassRoster(page = 1, pageSize = 50): Promise<ClassCoordinatorRoster> {
    const query = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    const res = await apiRequest<ClassCoordinatorRoster>(
      `/academic/class-coordinators/mine/students?${query.toString()}`
    );
    return res.data;
  },

  async getMyClassStudentDetail(studentId: string): Promise<ClassCoordinatorStudentDetail> {
    const res = await apiRequest<ClassCoordinatorStudentDetail>(
      `/academic/class-coordinators/mine/students/${encodeURIComponent(studentId)}`
    );
    return res.data;
  },

  async createClassSection(input: ClassSectionInput): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>('/academic/class-coordinators/sections', {
      method: 'POST',
      body: JSON.stringify(input),
    });
    return res.data;
  },

  async deleteClassSection(sectionId: string): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>(
      `/academic/class-coordinators/sections/${encodeURIComponent(sectionId)}`,
      { method: 'DELETE' }
    );
    return res.data;
  },

  async updateClassSection(sectionId: string, input: ClassSectionUpdate): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>(
      `/academic/class-coordinators/sections/${encodeURIComponent(sectionId)}`,
      { method: 'PATCH', body: JSON.stringify(input) }
    );
    return res.data;
  },

  async promoteBatchSemester(batchId: string): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>(
      `/academic/class-coordinators/batches/${encodeURIComponent(batchId)}/promote`,
      { method: 'POST' }
    );
    return res.data;
  },

  async assignClassCoordinator(sectionId: string, staffId: string): Promise<ClassCoordinatorDirectory> {
    const res = await apiRequest<ClassCoordinatorDirectory>(
      `/academic/class-coordinators/${encodeURIComponent(sectionId)}`,
      {
        method: 'PUT',
        body: JSON.stringify({ staff_id: staffId }),
      }
    );
    return res.data;
  },

  async getMyAttendanceSummary(): Promise<StudentAttendanceSummaryResponse> {
    const res = await apiRequest<StudentAttendanceSummaryResponse>('/attendance/me/summary');
    return res.data;
  },

  async getStudentAttendanceSummary(studentId: string): Promise<StudentAttendanceSummaryResponse> {
    const res = await apiRequest<StudentAttendanceSummaryResponse>(
      `/attendance/students/${encodeURIComponent(studentId)}/summary`
    );
    return res.data;
  },

  async listBiometricLogs(limit = 100): Promise<BiometricPunchLogResponse[]> {
    const res = await apiRequest<BiometricPunchLogResponse[]>(
      `/attendance/biometric-logs?limit=${encodeURIComponent(String(limit))}`
    );
    return res.data;
  },

  async listExamSchedules(): Promise<ExamScheduleResponse[]> {
    const res = await apiRequest<ExamScheduleResponse[]>('/examinations/schedules');
    return res.data;
  },

  async listMyExamResults(): Promise<ExamMarkResponse[]> {
    const res = await apiRequest<ExamMarkResponse[]>('/examinations/me/results');
    return res.data;
  },

  async listStudentExamResults(studentId: string): Promise<ExamMarkResponse[]> {
    const res = await apiRequest<ExamMarkResponse[]>(
      `/examinations/students/${encodeURIComponent(studentId)}/results`
    );
    return res.data;
  },

  async listInvoices(): Promise<StudentFeeInvoiceResponse[]> {
    const res = await apiRequest<StudentFeeInvoiceResponse[]>('/finance/invoices');
    return res.data;
  },

  async listMyInvoices(): Promise<StudentFeeInvoiceResponse[]> {
    const res = await apiRequest<StudentFeeInvoiceResponse[]>('/finance/invoices/me');
    return res.data;
  },

  async listPlacementDrives(): Promise<PlacementDriveResponse[]> {
    const res = await apiRequest<PlacementDriveResponse[]>('/placements/drives');
    return res.data;
  },

  async listResearchProjects(): Promise<ResearchProjectResponse[]> {
    const res = await apiRequest<ResearchProjectResponse[]>('/research/projects');
    return res.data;
  },

  async listHostelRooms(): Promise<HostelRoomResponse[]> {
    const res = await apiRequest<HostelRoomResponse[]>('/hostel/rooms');
    return res.data;
  },

  async listTransportRoutes(): Promise<TransportRouteResponse[]> {
    const res = await apiRequest<TransportRouteResponse[]>('/transport/routes');
    return res.data;
  },

  async listLibraryBooks(): Promise<LibraryBookResponse[]> {
    const res = await apiRequest<LibraryBookResponse[]>('/library/books');
    return res.data;
  },

  async getExecutiveKPIs(): Promise<ExecutiveKPIDashboardResponse> {
    const res = await apiRequest<ExecutiveKPIDashboardResponse>('/communications/executive-kpis');
    return res.data;
  },

  async listCampaigns(): Promise<CommunicationCampaignResponse[]> {
    const res = await apiRequest<CommunicationCampaignResponse[]>('/communications/campaigns');
    return res.data;
  },
};
