import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from '../../shared/auth/AuthContext';
import OrganisationLayout from '../components/OrganisationLayout';
import OrganisationDashboard from '../pages/OrganisationDashboard';
import {
  AccountSettingsPage,
  AmendmentsPage,
  ClarificationsPage,
  ContractTrackingPage,
  HelpSupportPage,
  MyTendersPage,
  NotificationsPage,
  OrganisationProfilePage,
  PaymentVerificationPage,
  PublicationStatusPage,
  ReceivedBidsPage,
  ReportsDocumentsPage,
  TenderAwardPage,
  TenderCancellationPage,
} from '../pages/OrganisationWorkspacePages';
import {
  FinancialEvaluationPage,
  TechnicalEvaluationPage,
} from '../pages/OrganisationEvaluationPages';
import CreateNewTenderPage from '../pages/CreateNewTenderPage';
import TenderPrintPage from '../pages/TenderPrintPage';
import OrganisationTenderDocumentPage from '../pages/TenderDocumentPage';

export default function OrganisationRoutes() {
  const { user, isLoading } = useAuth();

  if (isLoading) {
    return <main className="organisation-access-loading">Checking organisation workspace access...</main>;
  }

  if (!user) {
    return <Navigate to="/login" replace />;
  }

  if (user.role !== 'organisation') {
    return <Navigate to="/" replace />;
  }

  return (
    <Routes>
      <Route element={<OrganisationLayout />}>
        <Route index element={<OrganisationDashboard />} />
        <Route path="profile" element={<OrganisationProfilePage />} />
        <Route path="settings" element={<AccountSettingsPage />} />
        <Route path="tenders/create" element={<CreateNewTenderPage />} />
        <Route path="tenders/:tenderId/print" element={<TenderPrintPage />} />
        <Route path="tenders/:tenderId/document" element={<OrganisationTenderDocumentPage />} />
        <Route path="tenders" element={<MyTendersPage />} />
        <Route path="payment" element={<PaymentVerificationPage />} />
        <Route path="publication" element={<PublicationStatusPage />} />
        <Route path="amendments" element={<AmendmentsPage />} />
        <Route path="cancellation" element={<TenderCancellationPage />} />
        <Route path="bids" element={<ReceivedBidsPage />} />
        <Route path="technical-evaluation" element={<TechnicalEvaluationPage />} />
        <Route path="clarifications" element={<ClarificationsPage />} />
        <Route path="financial-evaluation" element={<FinancialEvaluationPage />} />
        <Route path="award" element={<TenderAwardPage />} />
        <Route path="contracts" element={<ContractTrackingPage />} />
        <Route path="reports" element={<ReportsDocumentsPage />} />
        <Route path="notifications" element={<NotificationsPage />} />
        <Route path="help" element={<HelpSupportPage />} />
        <Route path="*" element={<Navigate to="/organisation" replace />} />
      </Route>
    </Routes>
  );
}
