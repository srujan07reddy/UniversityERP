import { apiRequest } from '@/services/api';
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
  TimetableSlotInput,
  TimetableSlotResponse,
  TransportRouteResponse,
} from '@/types';

export const coreErpService = {
  async listOfferings(): Promise<CourseOfferingResponse[]> {
    const res = await apiRequest<CourseOfferingResponse[]>('/academics/offerings');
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

  async submitLeaveRequest(input: StaffLeaveRequestInput): Promise<StaffLeaveRequestResponse> {
    const res = await apiRequest<StaffLeaveRequestResponse>('/staff/leave-requests', {
      method: 'POST',
      body: JSON.stringify(input),
    });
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
