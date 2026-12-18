import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from '../../shared/auth/AuthContext';
import AdminLayout from '../components/AdminLayout';
import AdminOverview from '../pages/Overview/AdminOverview';
import {
  ApprovalsPage,
  AdminAmendmentsPage,
  AuditLogsPage,
  BidMonitoringPage,
  ComplaintsPage,
  ManageInvestorsPage,
  ManageOrganisationsPage,
  ManageTendersPage,
  PlatformSettingsPage,
  ReportsPage,
} from '../pages/AdminWorkspacePages';
import PaymentApprovalsPage from '../pages/Payments/PaymentApprovalsPage';
import TenderPublicationReviewPage from '../pages/Tenders/TenderPublicationReviewPage';

export default function AdminRoutes() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <main className="admin-access-loading">Checking Admin access...</main>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== 'admin') return <Navigate to="/" replace />;

  return (
    <Routes>
      <Route element={<AdminLayout />}>
        <Route index element={<AdminOverview />} />
        <Route path="organisations" element={<ManageOrganisationsPage />} />
        <Route path="investors" element={<ManageInvestorsPage />} />
        <Route path="tenders" element={<ManageTendersPage />} />
        <Route path="amendments" element={<AdminAmendmentsPage />} />
        <Route path="bids" element={<BidMonitoringPage />} />
        <Route path="verifications" element={<Navigate to="/admin/payments" replace />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="payments" element={<PaymentApprovalsPage />} />
        <Route path="publications" element={<TenderPublicationReviewPage />} />
        <Route path="complaints" element={<ComplaintsPage />} />
        <Route path="reports" element={<ReportsPage />} />
        <Route path="settings" element={<PlatformSettingsPage />} />
        <Route path="audit-logs" element={<AuditLogsPage />} />
        <Route path="*" element={<Navigate to="/admin" replace />} />
      </Route>
    </Routes>
  );
}
