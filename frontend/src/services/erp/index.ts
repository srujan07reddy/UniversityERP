import { apiRequest } from '@/services/api';
import type {
  CommunicationCampaignResponse,
  CourseEnrollmentResponse,
  CourseOfferingResponse,
  ExamMarkResponse,
  ExamScheduleResponse,
  ExecutiveKPIDashboardResponse,
  HostelRoomResponse,
  LibraryBookResponse,
  PlacementDriveResponse,
  ResearchProjectResponse,
  StudentAttendanceSummaryResponse,
  StudentFeeInvoiceResponse,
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

  async getMyAttendanceSummary(): Promise<StudentAttendanceSummaryResponse> {
    const res = await apiRequest<StudentAttendanceSummaryResponse>('/attendance/me/summary');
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
