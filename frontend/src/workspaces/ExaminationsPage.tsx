import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Award, CalendarDays } from 'lucide-react';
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

export const ExaminationsPage: React.FC = () => {
  const { user, hasPermission, portalContext } = useAuth();
  const isStudent = user?.user_type?.toUpperCase() === 'STUDENT';
  const isSystemAdmin = portalContext.workspaceRole === 'SYSTEM_ADMIN';
  const canReadSchedules = hasPermission('exam:schedule:read');
  const [studentSearch, setStudentSearch] = useState('');
  const [selectedStudentId, setSelectedStudentId] = useState('');

  const { data: schedules = [], isLoading: loadingSchedules } = useQuery({
    queryKey: ['examinations', 'schedules'],
    queryFn: () => coreErpService.listExamSchedules(),
    enabled: canReadSchedules,
  });

  const { data: results = [], isLoading: loadingResults } = useQuery({
    queryKey: ['examinations', 'me', 'results'],
    queryFn: () => coreErpService.listMyExamResults(),
    enabled: isStudent,
    retry: false,
  });

  const { data: students = [], isLoading: loadingStudents, error: studentsError } = useQuery({
    queryKey: ['students', 'results-picker', studentSearch],
    queryFn: () => authService.listStudents({ search: studentSearch, pageSize: 100 }),
    enabled: isSystemAdmin && canReadSchedules && studentSearch.trim().length >= 2,
    retry: false,
  });

  const {
    data: selectedStudentResults = [],
    isLoading: loadingSelectedStudentResults,
    error: selectedStudentResultsError,
  } = useQuery({
    queryKey: ['examinations', 'student-results', selectedStudentId],
    queryFn: () => coreErpService.listStudentExamResults(selectedStudentId),
    enabled: isSystemAdmin && canReadSchedules && Boolean(selectedStudentId),
    retry: false,
  });
  const selectedStudent = students.find((student) => student.id === selectedStudentId);

  return (
    <div className="space-y-5">
      <div>
        <h2 className="text-lg font-semibold text-[var(--text-primary)]">Examinations & Published Grades</h2>
        <p className="text-xs text-[var(--text-secondary)]">
          COE-governed examination schedules, eligibility-gated hall tickets, and verified academic transcripts.
        </p>
      </div>

      {isStudent && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <Award className="h-4 w-4 text-brand-gold-dark dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Published Grade Transcript</CardTitle>
              <CardDescription>Verified results sealed and released by Controller of Examinations</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingResults ? (
              <Skeleton lines={3} />
            ) : results.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No published examination results available yet.</p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
                {results.map((res) => (
                  <div key={res.id} className="rounded-xl border border-[var(--border-subtle)] p-4 text-xs">
                    <div className="flex items-center justify-between">
                      <Badge variant="gold">Grade {res.grade_letter || '—'}</Badge>
                      <span className="tabular-nums font-semibold text-[var(--text-primary)]">
                        {res.marks_obtained} Marks
                      </span>
                    </div>
                    <p className="tabular-nums mt-2 text-[var(--text-secondary)]">
                      Grade Points: {res.grade_points ?? '—'} • Status: {res.status}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {isSystemAdmin && (
        <Card>
          <CardHeader>
            <CardTitle className="text-sm">Published Student Results</CardTitle>
            <CardDescription>Search for a student to review their published exam results.</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            {!canReadSchedules ? (
              <p className="text-xs text-[var(--text-secondary)]">
                Student results require `exam:schedule:read`.
              </p>
            ) : (
              <>
                <div className="grid gap-3 sm:grid-cols-2">
                  <Input
                    value={studentSearch}
                    onChange={(event) => setStudentSearch(event.target.value)}
                    placeholder="Search students (at least 2 characters)"
                    aria-label="Search students for exam results"
                  />
                  <select
                    value={selectedStudentId}
                    onChange={(event) => setSelectedStudentId(event.target.value)}
                    disabled={loadingStudents || students.length === 0}
                    aria-label="Select student for exam results"
                    className="h-10 rounded-lg border border-[var(--border-subtle)] bg-[var(--bg-surface)] px-3 text-sm text-[var(--text-primary)]"
                  >
                    <option value="">{loadingStudents ? 'Searching students...' : 'Select a student'}</option>
                    {students.map((student) => (
                      <option key={student.id} value={student.id}>
                        {student.first_name} {student.last_name} · {student.admission_number}
                      </option>
                    ))}
                  </select>
                </div>
                {studentsError && (
                  <p role="alert" className="text-xs text-red-600">
                    Unable to load students: {studentsError.message}
                  </p>
                )}
                {selectedStudentId && (
                  <div className="rounded-xl border border-[var(--border-subtle)] p-4">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold text-[var(--text-primary)]">
                          {selectedStudent
                            ? `${selectedStudent.first_name} ${selectedStudent.last_name}`
                            : 'Student result transcript'}
                        </p>
                        <p className="text-xs text-[var(--text-secondary)]">
                          {selectedStudent?.admission_number || selectedStudentId}
                        </p>
                      </div>
                      <Badge variant="gold">{selectedStudentResults.length} Published Results</Badge>
                    </div>
                    {loadingSelectedStudentResults ? (
                      <Skeleton lines={3} />
                    ) : selectedStudentResultsError ? (
                      <p role="alert" className="text-xs text-red-600">
                        Unable to load results: {selectedStudentResultsError.message}
                      </p>
                    ) : selectedStudentResults.length === 0 ? (
                      <p className="py-4 text-center text-xs text-[var(--text-secondary)]">
                        No published results are available for this student.
                      </p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full min-w-[560px] text-left text-xs">
                          <thead>
                            <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                              <th className="py-2 pr-4 font-semibold">Exam</th>
                              <th className="py-2 pr-4 font-semibold">Marks</th>
                              <th className="py-2 pr-4 font-semibold">Grade</th>
                              <th className="py-2 pr-4 font-semibold">Grade Points</th>
                              <th className="py-2 font-semibold">Status</th>
                            </tr>
                          </thead>
                          <tbody>
                            {selectedStudentResults.map((result) => {
                              const schedule = schedules.find((item) => item.id === result.exam_schedule_id);
                              return (
                                <tr key={result.id} className="border-b border-[var(--border-subtle)]/60">
                                  <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">
                                    {schedule?.exam_code || result.exam_schedule_id}
                                  </td>
                                  <td className="tabular-nums py-2.5 pr-4">
                                    {result.is_absent ? 'Absent' : result.marks_obtained}
                                  </td>
                                  <td className="py-2.5 pr-4">{result.grade_letter || '—'}</td>
                                  <td className="tabular-nums py-2.5 pr-4">{result.grade_points ?? '—'}</td>
                                  <td className="py-2.5">
                                    <Badge variant="emerald">{result.status}</Badge>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      )}

      {canReadSchedules && (
        <Card>
          <CardHeader className="flex-row items-center gap-2">
            <CalendarDays className="h-4 w-4 text-brand-emerald dark:text-brand-gold" />
            <div>
              <CardTitle className="text-sm">Examination Schedules</CardTitle>
              <CardDescription>Scoped schedule table for your authorized academic unit</CardDescription>
            </div>
          </CardHeader>
          <CardContent>
            {loadingSchedules ? (
              <Skeleton lines={3} />
            ) : schedules.length === 0 ? (
              <p className="text-xs text-[var(--text-secondary)]">No examination schedules published in scope.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[var(--border-subtle)] text-[var(--text-secondary)]">
                      <th className="py-2 pr-4 font-semibold">Exam Code</th>
                      <th className="py-2 pr-4 font-semibold">Type</th>
                      <th className="py-2 pr-4 font-semibold">Date & Hall</th>
                      <th className="py-2 font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {schedules.map((s) => (
                      <tr key={s.id} className="border-b border-[var(--border-subtle)]/60">
                        <td className="py-2.5 pr-4 font-medium text-[var(--text-primary)]">{s.exam_code}</td>
                        <td className="py-2.5 pr-4">{s.exam_type}</td>
                        <td className="tabular-nums py-2.5 pr-4">
                          {s.exam_date} • {s.hall_code}
                        </td>
                        <td className="py-2.5"><Badge variant="emerald">{s.status}</Badge></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
};
