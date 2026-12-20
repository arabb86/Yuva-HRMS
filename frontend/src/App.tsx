import type { ReactNode } from 'react'
import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Outlet, Route, Routes } from 'react-router-dom'

import { ApiError } from '@/api/client'
import { ToastProvider } from '@/components/toast'
import { AuditPage } from '@/features/admin/AuditPage'
import { RolesPage } from '@/features/admin/RolesPage'
import { UsersPage } from '@/features/admin/UsersPage'
import { AuthProvider, useAuth } from '@/features/auth/AuthProvider'
import { LoginPage } from '@/features/auth/LoginPage'
import { ChangePasswordPage, ForgotPasswordPage, ResetPasswordPage } from '@/features/auth/PasswordPages'
import { EmployeesPage } from '@/features/employees/EmployeesPage'
import { EmployeeProfilePage, MyProfilePage, OrganisationPage } from '@/features/employees/pages'
import { MySpacePage } from '@/features/myspace/MySpacePage'
import { NotificationsPage } from '@/features/notifications/NotificationsPage'
import { NOTIFICATION_KEYS } from '@/features/notifications/queries'
import { HomePage } from '@/features/home/HomePage'
import { OnboardingListPage, OnboardingReviewPage } from '@/features/onboarding/HrOnboarding'
import { ExitDetailPage, OffboardingListPage } from '@/features/offboarding/Offboarding'
import { MyPayslipsPage, PayrollPage } from '@/features/payroll/pages'
import { FinanceClaimsPage, HrClaimsPage, MyClaimsPage, TeamClaimsPage } from '@/features/reimbursements/ReimbursementsPages'
import { HrTrainingPage, ProgramPage } from '@/features/training/Hr'
import { RecommendTrainingPage } from '@/features/training/RecommendPage'
import { MyTrainingDetailPage, MyTrainingPage } from '@/features/training/pages'
import { HrRequestsPage } from '@/features/approvals/HrRequestsPage'
import { RunPage } from '@/features/payroll/Runs'
import { EmployeeTimesheetsPage, HrTimesheetsPage, MyTimesheetsPage } from '@/features/timesheets/pages'
import { EmployeeLeavePage, HrLeavePage, MyLeavePage } from '@/features/leave/pages'
import { EmployeeAttendancePage, HrAttendancePage, MyAttendancePage } from '@/features/attendance/pages'
import { TeamPage } from '@/features/team/TeamPage'
import { TeamApprovalsPage } from '@/features/team/TeamApprovalsPage'
import { TeamAttendancePage } from '@/features/team/TeamAttendancePage'
import { TeamLeavePage } from '@/features/team/TeamLeavePage'
import { TeamTimesheetsPage } from '@/features/team/TeamTimesheetsPage'
import { NewHirePage, OnboardingFrame } from '@/features/onboarding/NewHirePage'
import { AppShell } from '@/features/shell/AppShell'
import { PublicOnly, RequireAuth, RequirePermission, RequireSignedIn } from '@/features/shell/Guards'
import { PLACEHOLDERS } from '@/features/shell/nav'
import { NotFound, Placeholder } from '@/features/shell/StatusPages'

const queryClient = new QueryClient({
  mutationCache: new MutationCache({
    onSuccess: (_data, _vars, _ctx, mutation) => {
      if (mutation.options.meta?.skipNotificationRefresh) return
      void queryClient.invalidateQueries({ queryKey: NOTIFICATION_KEYS.unreadCount })
    },
  }),
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      // Don't retry what the server refused on purpose.
      retry: (count, err) => !(err instanceof ApiError && err.status >= 400 && err.status < 500) && count < 2,
    },
  },
})

function OnboardingRoute() {
  const { me } = useAuth()
  if (me?.must_change_password) return <Navigate to="/change-password" replace />
  if (me?.onboarding_status === 'active') return <Navigate to="/" replace />
  return <NewHirePage />
}

function TrainingShell({ children }: { children: ReactNode }) {
  const { me } = useAuth()
  if (me && me.onboarding_status !== 'active') {
    return <OnboardingFrame backToOnboarding>{children}</OnboardingFrame>
  }
  return <>{children}</>
}

function ActiveOrOnboardingTrainingLayout() {
  const { me } = useAuth()
  if (me && me.onboarding_status !== 'active') return <Outlet />
  return <AppShell />
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <ToastProvider>
        <AuthProvider>
          <Routes>
            <Route element={<PublicOnly />}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/forgot-password" element={<ForgotPasswordPage />} />
              <Route path="/reset-password" element={<ResetPasswordPage />} />
            </Route>
            <Route path="/change-password" element={<RequireSignedIn><ChangePasswordPage /></RequireSignedIn>} />
            <Route path="/onboarding" element={<RequireSignedIn><OnboardingRoute /></RequireSignedIn>} />

            <Route element={<RequireAuth />}>
              <Route element={<ActiveOrOnboardingTrainingLayout />}>
                <Route path="/me/training" element={<RequirePermission permission="me.training"><TrainingShell><MyTrainingPage /></TrainingShell></RequirePermission>} />
                <Route path="/me/training/:id" element={<RequirePermission permission="me.training"><TrainingShell><MyTrainingDetailPage /></TrainingShell></RequirePermission>} />
              </Route>
              <Route element={<AppShell />}>
                <Route index element={<HomePage />} />
                <Route path="/admin/users" element={<RequirePermission permission="users.read"><UsersPage /></RequirePermission>} />
                <Route path="/admin/roles" element={<RequirePermission permission="roles.read"><RolesPage /></RequirePermission>} />
                <Route path="/admin/audit" element={<RequirePermission permission="audit.read"><AuditPage /></RequirePermission>} />
                <Route path="/hr/employees" element={<RequirePermission permission="employees.read"><EmployeesPage /></RequirePermission>} />
                <Route path="/hr/employees/:id" element={<RequirePermission permission="employees.read"><EmployeeProfilePage /></RequirePermission>} />
                <Route path="/hr/onboarding" element={<RequirePermission permission="onboarding.manage"><OnboardingListPage /></RequirePermission>} />
                <Route path="/hr/onboarding/:id" element={<RequirePermission permission="onboarding.manage"><OnboardingReviewPage /></RequirePermission>} />
                <Route path="/me/attendance" element={<RequirePermission permission="me.attendance"><MyAttendancePage /></RequirePermission>} />
                <Route path="/hr/attendance" element={<RequirePermission permission="attendance.manage"><HrAttendancePage /></RequirePermission>} />
                <Route path="/hr/attendance/:id" element={<RequirePermission permission="attendance.manage"><EmployeeAttendancePage back={{ to: '/hr/attendance', label: 'Attendance' }} /></RequirePermission>} />
                <Route path="/me/leave" element={<RequirePermission permission="me.leave"><MyLeavePage /></RequirePermission>} />
                <Route path="/hr/leave" element={<RequirePermission permission="leave.manage"><HrLeavePage /></RequirePermission>} />
                <Route path="/hr/leave/:id" element={<RequirePermission permission="leave.manage"><EmployeeLeavePage back={{ to: '/hr/leave?view=balances', label: 'Leave' }} /></RequirePermission>} />
                <Route path="/me/timesheets" element={<RequirePermission permission="me.timesheets"><MyTimesheetsPage /></RequirePermission>} />
                <Route path="/hr/timesheets" element={<RequirePermission permission="timesheets.manage"><HrTimesheetsPage /></RequirePermission>} />
                <Route path="/hr/timesheets/:id" element={<RequirePermission permission="timesheets.manage"><EmployeeTimesheetsPage back={{ to: '/hr/timesheets?view=report', label: 'Timesheets' }} /></RequirePermission>} />
                <Route path="/me/payslips" element={<RequirePermission permission="me.payslips"><MyPayslipsPage /></RequirePermission>} />
                <Route path="/hr/payroll" element={<RequirePermission permission="payroll.read"><PayrollPage /></RequirePermission>} />
                <Route path="/hr/payroll/:month" element={<RequirePermission permission="payroll.read"><RunPage /></RequirePermission>} />
                <Route path="/me/reimbursements" element={<RequirePermission permission="me.reimbursements"><MyClaimsPage /></RequirePermission>} />
                <Route path="/team/reimbursements" element={<RequirePermission permission="team.approve"><TeamClaimsPage /></RequirePermission>} />
                <Route path="/finance/reimbursements" element={<RequirePermission permission="payroll.verify"><FinanceClaimsPage /></RequirePermission>} />
                <Route path="/hr/reimbursements" element={<RequirePermission permission="reimbursements.manage"><HrClaimsPage /></RequirePermission>} />
                <Route path="/hr/training" element={<RequirePermission permission="training.manage"><HrTrainingPage /></RequirePermission>} />
                <Route path="/hr/training/:id" element={<RequirePermission permission="training.manage"><ProgramPage /></RequirePermission>} />
                <Route path="/team/training/recommend" element={<RequirePermission permission="team.approve"><RecommendTrainingPage /></RequirePermission>} />
                <Route path="/hr/offboarding" element={<RequirePermission permission="offboarding.manage"><OffboardingListPage /></RequirePermission>} />
                <Route path="/hr/offboarding/:id" element={<RequirePermission permission="offboarding.manage"><ExitDetailPage /></RequirePermission>} />
                <Route path="/approvals" element={<RequirePermission permission="approvals.hr_requests"><HrRequestsPage /></RequirePermission>} />
                <Route path="/hr/organisation" element={<RequirePermission permission="settings.manage"><OrganisationPage /></RequirePermission>} />
                <Route path="/team" element={<RequirePermission permission="team.read"><TeamPage /></RequirePermission>} />
                <Route path="/team/approvals" element={<RequirePermission permission="team.approve"><TeamApprovalsPage /></RequirePermission>} />
                <Route path="/team/exits/:id" element={<RequirePermission permission="team.read"><ExitDetailPage /></RequirePermission>} />
                <Route path="/team/attendance" element={<RequirePermission permission="team.read"><TeamAttendancePage /></RequirePermission>} />
                <Route path="/team/leave" element={<RequirePermission permission="team.read"><TeamLeavePage /></RequirePermission>} />
                <Route path="/team/timesheets" element={<RequirePermission permission="team.read"><TeamTimesheetsPage /></RequirePermission>} />
                <Route path="/me" element={<MySpacePage />} />
                <Route path="/me/profile" element={<RequirePermission permission="me.profile"><MyProfilePage /></RequirePermission>} />
                <Route path="/notifications" element={<NotificationsPage />} />
                {PLACEHOLDERS.map((item) => (
                  <Route
                    key={item.to}
                    path={item.to}
                    element={item.permission ? <RequirePermission permission={item.permission}><Placeholder item={item} /></RequirePermission> : <Placeholder item={item} />}
                  />
                ))}
                <Route path="*" element={<NotFound />} />
              </Route>
            </Route>
          </Routes>
        </AuthProvider>
        </ToastProvider>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
