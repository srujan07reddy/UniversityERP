import React, { useMemo, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { AlertTriangle, CheckCircle2, ClipboardCheck } from 'lucide-react';
import { useAuth } from '@/app/providers/AuthContext';
import {
  Badge,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  Skeleton,
} from '@/design-system/components';
import { authService } from '@/services/authentication';
import { coreErpService } from '@/services/erp';

export const AttendancePage: React.FC = () => {
  const { user, hasPermission, portalContext } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const isSystemAdmin = portalContext.workspaceRole === 'SYSTEM_ADMIN';
  const canReadAttendance = hasPermission('academic:attendance:read');
  const canReadStudents = hasPermission('student:profile:read');
  const canReadStaff = hasPermission('staff:profile:read');
  const [studentSearch, setStudentSearch] = useState('');
  const [selectedStudentId, setSelectedStudentId] = useState('');

  const { data: summary, isLoading: loadingMySummary } = useQuery({
    queryKey: ['attendance', 'me', 'summary'],
    queryFn: () => coreErpService.getMyAttendanceSummary(),
    enabled: Boolean(isStudent),
    retry: false,
  });

  const { data: students = [], isLoading: loadingStudents, error: studentsError } = useQuery({
    queryKey: ['students', 'attendance-picker', studentSearch],
    queryFn: () => authService.listStudents({ search: studentSearch, pageSize: 100 }),
    enabled: isSystemAdmin && canReadStudents && studentSearch.trim().length >= 2,
    retry: false,
  });

  const {
    data: selectedStudentSummary,
    isLoading: loadingSelectedStudentSummary,
    error: selectedStudentSummaryError,
  } = useQuery({
    queryKey: ['attendance', 'student-summary', selectedStudentId],
    queryFn: () => coreErpService.getStudentAttendanceSummary(selectedStudentId),
    enabled: isSystemAdmin && canReadAttendance && Boolean(selectedStudentId),
    retry: false,
  });

  const { data: biometricLogs = [], isLoading: loadingBiometricLogs, error: biometricLogsError } = useQuery({
    queryKey: ['attendance', 'biometric-logs', 100],
    queryFn: () => coreErpService.listBiometricLogs(100),
    enabled: isSystemAdmin && canReadAttendance,
    retry: false,
  });

  const { data: staff = [] } = useQuery({
    queryKey: ['staff', 'attendance-lookup'],
    queryFn: () => authService.listStaff(),
    enabled: isSystemAdmin && canReadStaff,
    retry: false,
  });

  const staffNames = useMemo(
    () => new Map(staff.map((person) => [person.id, `${person.first_name} ${person.last_name}`.trim()])),
    [staff]
  );
  const selectedStudent = students.find((student) => student.id === selectedStudentId);

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Attendance & Eligibility Compliance</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          Review student attendance standing and, for administrators, recent staff and student biometric punches.
        </p>
      </div>

      {isSystemAdmin && (
        <div className="space-y-5">
          {!canReadAttendance ? (
            <Card>
              <CardContent className="py-8 text-center text-xs text-[var(--text-secondary)]">
                Attendance records require `academic:attendance:read`.
              </CardContent>
            </Card>
          ) : (
            <>
              <Card>
                <CardHeader>
                  <CardTitle className="text-sm">Student Attendance Lookup</CardTitle>
                  <CardDescription>Search by student name, admission number, or register number.</CardDescription>
                </CardHeader>
                <CardContent className="space-y-3">
                  {!canReadStudents ? (
                    <p className="text-xs text-[var(--text-secondary)]">
                      Student profiles require `student:profile:read`.
                    </p>
                  ) : (
                    <div className="grid gap-3 sm:grid-cols-2">
                      <Input
                        value={studentSearch}
                        onChange={(event) => setStudentSearch(event.target.value)}
                        placeholder="Search students (at least 2 characters)"
                        aria-label="Search students for attendance"
                      />
                      <select
                        value={selectedStudentId}
                        onChange={(event) => setSelectedStudentId(event.target.value)}
                        disabled={loadingStudents || students.length === 0}
                        aria-label="Select student for attendance"
                        className="h-10 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                      >
                        <option value="">
                          {loadingStudents ? 'Searching students...' : 'Select a student'}
                        </option>
                        {students.map((student) => (
                          <option key={student.id} value={student.id}>
                            {student.first_name} {student.last_name} · {student.admission_number}
                          </option>
                        ))}
                      </select>
                    </div>
                  )}
                  {studentsError && (
                    <p role="alert" className="text-xs text-red-600">
                      Unable to load students: {studentsError.message}
                    </p>
                  )}
                  {selectedStudentId && (
                    <div className="rounded-xl border border-[var(--border-subtle)] p-4">
                      {loadingSelectedStudentSummary ? (
                        <Skeleton lines={2} />
                      ) : selectedStudentSummary ? (
                        <>
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div>
                              <p className="text-sm font-semibold text-[var(--text-primary)]">
                                {selectedStudent
                                  ? `${selectedStudent.first_name} ${selectedStudent.last_name}`
                                  : 'Student attendance'}
                              </p>
                              <p className="text-xs text-[var(--text-secondary)]">
                                {selectedStudent?.admission_number || selectedStudentId}
                              </p>
                            </div>
                            <Badge
                              variant={
                                selectedStudentSummary.total_sessions === 0
                                  ? 'gold'
                                  : selectedStudentSummary.is_eligible_75
                                    ? 'emerald'
                                    : 'danger'
                              }
                            >
                              {selectedStudentSummary.total_sessions === 0
                                ? 'No sessions recorded'
                                : selectedStudentSummary.is_eligible_75
                                  ? 'Eligible (≥75%)'
                                  : 'Attendance shortage'}
                            </Badge>
                          </div>
                          <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-3">
                            <div>
                              <p className="text-xs text-[var(--text-secondary)]">Attendance</p>
                              <p className="tabular-nums text-lg font-bold text-[var(--text-primary)]">
                                {selectedStudentSummary.total_sessions > 0
                                  ? `${selectedStudentSummary.attendance_percentage.toFixed(1)}%`
                                  : '—'}
                              </p>
                            </div>
                            <div>
                              <p className="text-xs text-[var(--text-secondary)]">Attended</p>
                              <p className="tabular-nums text-lg font-bold text-[var(--text-primary)]">
                                {selectedStudentSummary.attended_sessions} / {selectedStudentSummary.total_sessions}
                              </p>
                            </div>
                          </div>
                        </>
                      ) : (
                        <p role="alert" className="text-xs text-red-600">
                          {selectedStudentSummaryError?.message || 'Unable to load attendance summary.'}
                        </p>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
                  <div>
                    <CardTitle className="text-sm">Recent Staff & Student Biometric Attendance</CardTitle>
                    <CardDescription>Latest 100 device punches; unmatched records are marked for review.</CardDescription>
                  </div>
                  <Badge variant="gold">{biometricLogs.length} Punches</Badge>
                </CardHeader>
                <CardContent>
                  {loadingBiometricLogs ? (
                    <Skeleton lines={4} />
                  ) : biometricLogsError ? (
                    <p role="alert" className="text-xs text-red-600">
                      Unable to load biometric attendance: {biometricLogsError.message}
                    </p>
                  ) : biometricLogs.length === 0 ? (
                    <p className="py-6 text-center text-xs text-[var(--text-secondary)]">
                      No biometric attendance punches recorded.
                    </p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full min-w-[680px] text-left text-xs">
                        <thead>
                          <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                            <th className="py-2 pr-4 font-semibold">Person</th>
                            <th className="py-2 pr-4 font-semibold">Punch</th>
                            <th className="py-2 pr-4 font-semibold">Time</th>
                            <th className="py-2 pr-4 font-semibold">Device</th>
                            <th className="py-2 font-semibold">Match</th>
                          </tr>
                        </thead>
                        <tbody>
                          {biometricLogs.map((log) => {
                            const personName = log.matched_staff_id
                              ? staffNames.get(log.matched_staff_id) || `Staff ${log.matched_staff_id.slice(0, 8)}`
                              : log.matched_student_id
                                ? `Student · ${log.biometric_identifier}`
                                : log.biometric_identifier;
                            const personType = log.matched_staff_id
                              ? 'Staff'
                              : log.matched_student_id
                                ? 'Student'
                                : 'Unmatched';
                            return (
                              <tr key={log.id} className="border-b border-[var(--border-subtle)]/60">
                                <td className="py-2.5 pr-4">
                                  <span className="font-medium text-[var(--text-primary)]">{personName}</span>
                                  <span className="ml-2 text-[var(--text-secondary)]">{personType}</span>
                                </td>
                                <td className="py-2.5 pr-4">{log.punch_type}</td>
                                <td className="tabular-nums py-2.5 pr-4">{new Date(log.punched_at).toLocaleString()}</td>
                                <td className="py-2.5 pr-4">{log.device_code}</td>
                                <td className="py-2.5">
                                  <Badge variant={log.sync_status === 'MATCHED' ? 'emerald' : 'danger'}>
                                    {log.sync_status}
                                  </Badge>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>
            </>
          )}
        </div>
      )}

      {!isSystemAdmin && !isStudent && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <ClipboardCheck className="h-5 w-5 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Faculty & Departmental Attendance Register</CardTitle>
              <CardDescription>Course sessions & HOD verification endpoints active on /api/v1/attendance</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="text-xs text-[var(--text-secondary)]">
            Faculty members mark attendance per scheduled class session and HODs lock verified registers to prevent
            retroactive edits. Students below 75% automatically receive shortage notifications.
          </CardContent>
        </Card>
      )}

      {isStudent &&
        (loadingMySummary ? (
          <Card>
            <CardContent className="py-6">
              <Skeleton lines={3} />
            </CardContent>
          </Card>
        ) : summary && summary.total_sessions > 0 ? (
          <Card className={summary.is_eligible_75 ? 'border-l-4 border-l-brand-emerald' : 'border-l-4 border-l-red-600'}>
            <CardHeader className="flex-row items-center justify-between">
              <div>
                <CardTitle className="text-base">Cumulative Attendance Standing</CardTitle>
                <CardDescription>
                  Attended {summary.attended_sessions} of {summary.total_sessions} recorded sessions
                </CardDescription>
              </div>
              <Badge variant={summary.is_eligible_75 ? 'emerald' : 'danger'}>
                {summary.is_eligible_75 ? (
                  <span className="inline-flex items-center gap-1">
                    <CheckCircle2 className="h-3 w-3" /> Exam Eligible (&ge;75%)
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1">
                    <AlertTriangle className="h-3 w-3" /> Shortage (&lt;75%)
                  </span>
                )}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-3 pt-4">
              <div className="flex items-baseline justify-between">
                <span className="text-xs font-medium text-[var(--text-secondary)]">Attendance Percentage</span>
                <span className="tabular-nums text-3xl font-bold text-[var(--text-primary)]">
                  {summary.attendance_percentage.toFixed(1)}%
                </span>
              </div>
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-[var(--bg-muted)]">
                <div
                  className={summary.is_eligible_75 ? 'h-full bg-brand-emerald' : 'h-full bg-red-600'}
                  style={{ width: `${Math.min(100, summary.attendance_percentage)}%` }}
                />
              </div>
            </CardContent>
          </Card>
        ) : (
          <Card>
            <CardContent className="py-10 text-center text-xs text-[var(--text-secondary)]">
              No student attendance sessions have been recorded yet.
            </CardContent>
          </Card>
        ))}
    </div>
  );
};
