import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from '../../shared/auth/AuthContext';
import InvestorLayout from '../components/InvestorLayout';
import InvestorTenderDocumentPage from '../pages/InvestorTenderDocumentPage';
import InvestorRegistrationPaymentPage from '../pages/InvestorRegistrationPaymentPage';
import InvestorApplicationPage from '../pages/InvestorApplicationPage';
import InvestorBOQEditorPage from '../pages/InvestorBOQEditorPage';
import InvestorPaymentsPage from '../pages/InvestorPaymentsPage';
import InvestorDashboard from '../pages/Dashboard/InvestorDashboard';
import {
  InvestorApplicationsPage,
  InvestorAwardsPage,
  InvestorClarificationsPage,
  InvestorContractsPage,
  InvestorCorrigendumPage,
  InvestorProfilePage,
  InvestorSavedTendersPage,
  InvestorSupportPage,
  InvestorTenderDetailsPage,
  InvestorTendersPage,
  InvestorBidHistoryPage,
  InvestorApplicationBOQPage,
  InvestorNotificationsPage,
} from '../pages/InvestorWorkspacePages';

export default function InvestorRoutes() {
  const { user, isLoading } = useAuth();
  if (isLoading) return <main className="investor-access-loading">Checking Investor access...</main>;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== 'investor') return <Navigate to="/" replace />;
  return (
    <Routes>
      <Route element={<InvestorLayout />}>
        <Route index element={<InvestorDashboard />} />
        <Route path="tenders" element={<InvestorTendersPage />} />
        <Route path="tenders/:tenderId" element={<InvestorTenderDetailsPage />} />
        <Route path="tenders/:tenderId/boq/edit" element={<InvestorBOQEditorPage />} />
        <Route path="tenders/:tenderId/apply" element={<InvestorApplicationPage />} />
        <Route path="tenders/:tenderId/document" element={<InvestorTenderDocumentPage />} />
        <Route path="tenders/:tenderId/registration-payment" element={<InvestorRegistrationPaymentPage />} />
        <Route path="payments" element={<InvestorPaymentsPage />} />
        <Route path="saved" element={<InvestorSavedTendersPage />} />
        <Route path="applications" element={<InvestorApplicationsPage />} />
        <Route path="applications/:bidId/boq" element={<InvestorApplicationBOQPage />} />
        <Route path="technical/*" element={<Navigate to="/investor/applications" replace />} />
        <Route path="financial/*" element={<Navigate to="/investor/applications" replace />} />
        <Route path="clarifications" element={<InvestorClarificationsPage />} />
        <Route path="corrigendum" element={<InvestorCorrigendumPage />} />
        <Route path="history" element={<InvestorBidHistoryPage />} />
        <Route path="history/:bidId" element={<InvestorBidHistoryPage />} />
        <Route path="awards" element={<InvestorAwardsPage />} />
        <Route path="contracts" element={<InvestorContractsPage />} />
        <Route path="profile" element={<InvestorProfilePage />} />
        <Route path="notifications" element={<InvestorNotificationsPage />} />
        <Route path="support" element={<InvestorSupportPage />} />
        <Route path="*" element={<Navigate to="/investor" replace />} />
      </Route>
    </Routes>
  );
}
