import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { RequireAuth } from '@/app/guards/RouteGuard';
import { AppShell } from '@/app/layouts';
import { LoginPage } from '@/features/authentication/LoginPage';
import { LeavePage } from '@/workspaces/LeavePage';
import { AcademicsPage } from '@/workspaces/AcademicsPage';
import { AnalyticsPage } from '@/workspaces/AnalyticsPage';
import { AttendancePage } from '@/workspaces/AttendancePage';
import { CampusOpsPage } from '@/workspaces/CampusOpsPage';
import { ExaminationsPage } from '@/workspaces/ExaminationsPage';
import { FinancePage } from '@/workspaces/FinancePage';
import { DirectoryPage } from '@/workspaces/DirectoryPage';
import { IdentityProfilePage } from '@/workspaces/IdentityProfilePage';
import { SchoolsPage } from '@/workspaces/SchoolsPage';
import { NotificationsPage } from '@/workspaces/NotificationsPage';
import { PlacementsPage } from '@/workspaces/PlacementsPage';
import { ResearchPage } from '@/workspaces/ResearchPage';
import { WorkflowInboxPage } from '@/workspaces/WorkflowInboxPage';
import { WorkspaceOverviewPage } from '@/workspaces/WorkspaceOverviewPage';
import { StudentOnDutyPage } from '@/workspaces/StudentOnDutyPage';
import { AdministrationPage } from '@/workspaces/AdministrationPage';

export const AppRouter: React.FC = () => {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/"
          element={
            <RequireAuth>
              <AppShell />
            </RequireAuth>
          }
        >
          <Route index element={<WorkspaceOverviewPage />} />
          <Route path="academics" element={<AcademicsPage />} />
          <Route path="attendance" element={<AttendancePage />} />
          <Route path="examinations" element={<ExaminationsPage />} />
          <Route path="finance" element={<FinancePage />} />
          <Route path="placements" element={<PlacementsPage />} />
          <Route path="research" element={<ResearchPage />} />
          <Route path="campus-ops" element={<CampusOpsPage />} />
          <Route path="analytics" element={<AnalyticsPage />} />
          <Route path="workflows" element={<WorkflowInboxPage />} />
          <Route path="notifications" element={<NotificationsPage />} />
          <Route path="identity" element={<IdentityProfilePage />} />
          <Route path="directory" element={<DirectoryPage />} />
          <Route path="schools" element={<SchoolsPage />} />
          <Route path="administration" element={<AdministrationPage />} />
          <Route path="leave" element={<LeavePage />} />
          <Route path="student-on-duty" element={<StudentOnDutyPage />} />
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
};
