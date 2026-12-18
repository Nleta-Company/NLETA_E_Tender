import { Navigate, Route, Routes } from 'react-router-dom';
import PortalLayout from './shared/components/PortalLayout';
import HomePage from './main-website/page-1/HomePage';
import BrowseCategoriesPage from './main-website/page-2/BrowseCategoriesPage';
import TenderDetailsPage from './main-website/page-2/TenderDetailsPage';
import HowItWorksPage from './main-website/page-3/HowItWorksPage';
import TenderResultsPage from './main-website/page-4/TenderResultsPage';
import AboutPortalPage from './main-website/page-5/AboutPortalPage';
import FaqContactPage from './main-website/page-6/FaqContactPage';
import LoginPage from './main-website/page-7/LoginPage';
import RegisterPage from './main-website/page-7/RegisterPage';
import OtpVerificationPage from './main-website/page-7/OtpVerificationPage';
import OrganisationRoutes from './Organisation/routes/OrganisationRoutes';
import AdminRoutes from './admin/routes/AdminRoutes';
import InvestorRoutes from './Investor/routes/InvestorRoutes';
import { useAuth } from './shared/auth/AuthContext';

function PortalPage({ className, children }) {
  return <div className={`portal-page ${className}`}>{children}</div>;
}

export default function App() {
  const { sessionError } = useAuth();

  return (
    <>
      {sessionError && <div className="auth-session-error" role="alert">{sessionError}</div>}
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/verify-otp" element={<OtpVerificationPage />} />
        <Route path="/organisation/*" element={<OrganisationRoutes />} />
        <Route path="/admin/*" element={<AdminRoutes />} />
        <Route path="/investor/*" element={<InvestorRoutes />} />
        <Route element={<PortalLayout />}>
          <Route path="/" element={<PortalPage className="home-page"><HomePage /></PortalPage>} />
          <Route path="/categories" element={<PortalPage className="categories-page"><BrowseCategoriesPage /></PortalPage>} />
          <Route path="/categories/:categorySlug" element={<PortalPage className="categories-page"><BrowseCategoriesPage /></PortalPage>} />
          <Route path="/how-it-works" element={<PortalPage className="how-page"><HowItWorksPage /></PortalPage>} />
          <Route path="/results" element={<PortalPage className="results-page"><TenderResultsPage /></PortalPage>} />
          <Route path="/about" element={<PortalPage className="about-page"><AboutPortalPage /></PortalPage>} />
          <Route path="/help" element={<PortalPage className="help-page"><FaqContactPage /></PortalPage>} />
          <Route path="/tenders/:tenderId" element={<TenderDetailsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </>
  );
}
