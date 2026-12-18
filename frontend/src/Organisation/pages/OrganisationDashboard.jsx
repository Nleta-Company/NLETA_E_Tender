import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  FiAlertCircle,
  FiCheckCircle,
  FiClock,
  FiFileText,
  FiPlus,
  FiUserCheck,
} from 'react-icons/fi';
import { organisationGet } from '../../shared/auth/organisationApi';

const emptyStats = [
  { label: 'Total Tenders', value: '0', icon: FiFileText },
  { label: 'Draft Tenders', value: '0', icon: FiClock, tone: 'blue' },
  { label: 'Payment Verification', value: '0', icon: FiAlertCircle, tone: 'amber' },
  { label: 'Published / Active', value: '0', icon: FiCheckCircle, tone: 'green' },
  { label: 'Closed Tenders', value: '0', icon: FiFileText },
  { label: 'Awarded Tenders', value: '0', icon: FiUserCheck, tone: 'green' },
];

export default function OrganisationDashboard() {
  const [dashboard, setDashboard] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    organisationGet('/organisation/dashboard/')
      .then((data) => {
        if (active) setDashboard(data);
      })
      .catch((requestError) => {
        if (active) setError(requestError.response?.data?.detail || 'Could not load organisation dashboard.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  const summary = dashboard?.summary;
  const liveStats = summary ? [
    { label: 'Total Tenders', value: String(summary.total_tenders), icon: FiFileText },
    { label: 'Draft Tenders', value: String(summary.draft_tenders), icon: FiClock, tone: 'blue' },
    { label: 'Payment Verification', value: String(summary.payment_verification_pending), icon: FiAlertCircle, tone: 'amber' },
    { label: 'Published / Active', value: String(summary.published_tenders), icon: FiCheckCircle, tone: 'green' },
    { label: 'Closed Tenders', value: String(summary.closed_tenders), icon: FiFileText },
    { label: 'Awarded Tenders', value: String(summary.awarded_tenders), icon: FiUserCheck, tone: 'green' },
  ] : emptyStats;

  return (
    <div className="organisation-page">
      <div className="organisation-info-note">
        <strong>Organisation data</strong>
        <span>{dashboard ? 'Summary and activity are loaded from the Organisation backend.' : 'Waiting for backend summary.'}</span>
      </div>
      {loading && <div className="organisation-save-note">Loading organisation dashboard...</div>}
      {error && <div className="organisation-save-note" role="alert">{error}</div>}

      <div className="organisation-page-heading">
        <div>
          <nav className="organisation-breadcrumb" aria-label="Breadcrumb">
            <span>Organisation Workspace</span><b>/</b><strong>Overview</strong>
          </nav>
          <h1>Welcome, {dashboard?.organisation?.organisation_name || 'Organisation'}</h1>
          <p>Manage tender creation, bids, evaluation and contract records.</p>
        </div>
        <Link className="organisation-primary-action" to="/organisation/tenders/create">
          <FiPlus /> Create New Tender
        </Link>
      </div>

      <section className="organisation-profile-progress" aria-label="Organisation profile completion">
        <div className="organisation-progress-heading">
          <div>
            <span>Organisation profile</span>
            <strong>{dashboard?.organisation?.completion_percentage ?? 0}% complete</strong>
          </div>
          <Link to="/organisation/profile">Complete Profile</Link>
        </div>
        <div className="organisation-progress-track"><span style={{ width: `${dashboard?.organisation?.completion_percentage ?? 0}%` }} /></div>
        <p>Profile completion is calculated from your saved organisation information.</p>
      </section>

      <section className="organisation-stat-grid" aria-label="Tender summary">
        {liveStats.map(({ label, value, icon: Icon, tone }) => (
          <article className="organisation-stat-card" key={label}>
            <div className={`organisation-stat-icon ${tone || ''}`}><Icon /></div>
            <div>
              <strong>{value}</strong>
              <span>{label}</span>
            </div>
          </article>
        ))}
      </section>

      <div className="organisation-dashboard-grid">
        <section className="organisation-panel organisation-panel--wide">
          <div className="organisation-panel-heading">
            <h2>Recent Tender Activity</h2>
            <Link to="/organisation/tenders">View My Tenders</Link>
          </div>
          <div className="organisation-table-wrap">
            <table className="organisation-table">
              <thead><tr><th>Activity</th><th>Tender</th><th>Date &amp; Time</th><th>Status</th></tr></thead>
              <tbody>
                {(dashboard?.recent_activity || []).map((activity) => (
                  <tr key={activity.id}>
                    <td><strong>{activity.title}</strong></td>
                    <td>{activity.tender_reference}</td>
                    <td>{activity.updated_at?.replace('T', ' ').slice(0, 16)}</td>
                    <td><span className="organisation-status status-review">{activity.status}</span></td>
                  </tr>
                ))}
                {!dashboard?.recent_activity?.length && <tr><td colSpan="4">No tender activity yet.</td></tr>}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="organisation-panel">
          <div className="organisation-panel-heading"><h2>Quick Actions</h2></div>
          <div className="organisation-quick-actions">
            <Link to="/organisation/tenders/create"><FiPlus /> Create New Tender</Link>
            <Link to="/organisation/tenders"><FiFileText /> View My Tenders</Link>
            <Link to="/organisation/profile"><FiUserCheck /> Complete Profile</Link>
            <Link to="/organisation/payment"><FiAlertCircle /> View Payment Status</Link>
          </div>
        </aside>
      </div>

      <section className="organisation-panel organisation-notices">
        <div className="organisation-panel-heading"><h2>Recent Notifications</h2><Link to="/organisation/notifications">View All</Link></div>
        <ul>
          {(dashboard?.notifications || []).map((notification) => (
            <li key={notification.id}>
              <span>{notification.title}</span>
              <p>{notification.message}</p>
              <time>{notification.created_at?.slice(0, 10)}</time>
            </li>
          ))}
          {!dashboard?.notifications?.length && <li><p>No notifications yet.</p></li>}
        </ul>
      </section>
    </div>
  );
}
