import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart, Bar, PieChart, Pie, Cell,
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts';
import { FiAlertCircle, FiAward, FiBell, FiBriefcase, FiCheckCircle, FiFileText, FiStar } from 'react-icons/fi';
import { investorGet, investorPost } from '../../services/investorApi';
import InvestorTenderCard from '../../components/InvestorTenderCard';

const COLORS = ['#123a73', '#4d7ca8', '#d7a44a', '#79a88a', '#9aa8b8', '#b94a4a'];

export default function InvestorDashboard() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [notificationError, setNotificationError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    investorGet('/investor/dashboard/')
      .then((result) => { if (active) setData(result); })
      .catch((requestError) => { if (active) setError(requestError.response?.data?.detail || 'Could not load dashboard.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const statistics = data?.statistics || {};
  async function markNotificationRead(notificationId) {
    setNotificationError('');
    try {
      await investorPost(`/investor/notifications/${notificationId}/read/`, {});
      setData((current) => ({
        ...current,
        notifications: current.notifications.map((item) => (
          item.id === notificationId ? { ...item, is_read: true } : item
        )),
      }));
      window.dispatchEvent(new Event('investor-notifications-updated'));
    } catch (requestError) {
      setNotificationError(requestError.response?.data?.detail || 'Could not mark notification as read.');
    }
  }

  const cards = [
    ['saved_tenders', 'Saved Tenders', FiStar],
    ['total_applications', 'Applied Tenders', FiFileText],
    ['active_bids', 'Active Bids', FiBriefcase],
    ['pending_actions', 'Pending Actions', FiAlertCircle],
    ['financial_bids_submitted', 'BOQs Submitted', FiCheckCircle],
    ['awarded_tenders', 'Awarded Tenders', FiAward],
  ];

  return (
    <div className="investor-page">
      <div className="investor-page-heading">
        <div>
          <nav className="investor-breadcrumb" aria-label="Breadcrumb"><span>Investor Workspace</span><b>/</b><strong>Dashboard</strong></nav>
          <h1>Investor Overview</h1>
          <p>Track tenders, applications and required actions.</p>
        </div>
        <Link className="investor-primary-action" to="/investor/tenders">Browse Tenders</Link>
      </div>
      {loading && <div className="investor-state">Loading Investor dashboard...</div>}
      {error && <div className="investor-state investor-state--error" role="alert">{error}</div>}

      <section className="investor-stat-grid">
        {cards.map(([key, label, Icon]) => (
          <article className="investor-stat-card" key={key}>
            <div className="investor-stat-icon"><Icon /></div>
            <div><strong>{statistics[key] ?? 0}</strong><span>{label}</span></div>
          </article>
        ))}
      </section>

      <section className="investor-panel investor-dashboard-tenders">
        <header><h2>Tender Opportunities</h2><Link to="/investor/tenders">Browse all tenders</Link></header>
        <div className="investor-tender-grid">
          {(data?.tenders || []).map((tender) => <InvestorTenderCard key={tender.id} tender={tender} />)}
        </div>
        {!loading && !data?.tenders?.length && <div className="investor-empty">No published tenders are available right now.</div>}
      </section>

      <section className="investor-chart-grid">
        <article className="investor-chart-card">
          <header><span>Applications</span><h2>Monthly Bid Participation</h2></header>
          <div className="investor-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={data?.charts?.participation_trends || []}>
                <CartesianGrid stroke="#edf1f5" strokeDasharray="3 3" />
                <XAxis dataKey="month" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip /><Legend />
                <Line type="monotone" dataKey="count" name="Applications" stroke="#123a73" strokeWidth={3} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </article>
        <article className="investor-chart-card">
          <header><span>Distribution</span><h2>Bid Status</h2></header>
          <div className="investor-chart">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={data?.charts?.status_distribution || []} dataKey="count" nameKey="status" innerRadius="58%" outerRadius="82%" paddingAngle={2}>
                  {(data?.charts?.status_distribution || []).map((entry, index) => <Cell key={entry.status} fill={COLORS[index % COLORS.length]} />)}
                </Pie>
                <Tooltip /><Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </article>
        <article className="investor-chart-card investor-chart-card--wide">
          <header><span>Categories</span><h2>Tender Category Participation</h2></header>
          <div className="investor-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data?.charts?.category_participation || []}>
                <CartesianGrid stroke="#edf1f5" strokeDasharray="3 3" />
                <XAxis dataKey="category" tick={{ fontSize: 10 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10 }} />
                <Tooltip /><Legend />
                <Bar dataKey="count" name="Applications" fill="#123a73" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </article>
      </section>

      <section className="investor-dashboard-grid">
        <article className="investor-panel">
          <header><h2>Action Required</h2></header>
          <div className="investor-action-list">
            {(data?.action_required || []).map((action, index) => (
              <Link key={`${action.action}-${index}`} to={action.link}><FiAlertCircle /><div><strong>{action.action}</strong>{action.count != null && <span>{action.count} record(s)</span>}</div></Link>
            ))}
            {!data?.action_required?.length && <p>No pending actions.</p>}
          </div>
        </article>
        <article className="investor-panel">
          <header><h2>Upcoming Deadlines</h2><Link to="/investor/tenders">Browse</Link></header>
          <div className="investor-table-wrap">
            <table className="investor-table">
              <thead><tr><th>Tender</th><th>Organisation</th><th>Registration deadline</th><th>Bid deadline</th></tr></thead>
              <tbody>
                {(data?.upcoming_deadlines || []).map((row) => (
                  <tr key={row.id}>
                    <td>{row.tender_reference}</td>
                    <td>{row.organisation_name}</td>
                    <td>{row.bid_submission_start ? new Date(row.bid_submission_start).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' }) : 'Not set'}</td>
                    <td>{row.bid_submission_deadline?.slice(0, 10) || 'Not set'}</td>
                  </tr>
                ))}
                {!data?.upcoming_deadlines?.length && <tr><td colSpan="4">No upcoming deadlines.</td></tr>}
              </tbody>
            </table>
          </div>
        </article>
      </section>

      <section className="investor-panel investor-dashboard-notifications">
        <header><h2>Recent Notifications</h2><Link to="/investor/notifications">View all</Link></header>
        {notificationError && <div className="investor-state investor-state--error" role="alert">{notificationError}</div>}
        <div className="investor-dashboard-notification-list">
          {(data?.notifications || []).map((notification) => (
            <article className={`investor-dashboard-notification ${notification.is_read ? '' : 'is-unread'}`} key={notification.id}>
              <FiBell aria-hidden="true" />
              <div>
                <strong>{notification.title}</strong>
                <p>{notification.message}</p>
                <small>{notification.created_at?.replace('T', ' ').slice(0, 16)}</small>
                {notification.url && <Link to={notification.url}>{notification.corrigendum_id ? 'Open amendment' : 'Open tender'}</Link>}
              </div>
              {!notification.is_read && (
                <button type="button" onClick={() => markNotificationRead(notification.id)}>Mark read</button>
              )}
            </article>
          ))}
          {!loading && !data?.notifications?.length && <div className="investor-empty">No notifications yet.</div>}
        </div>
      </section>

      <section className="investor-panel">
        <header><h2>Recent Bid Submissions</h2><Link to="/investor/history">View History</Link></header>
        <div className="investor-table-wrap">
          <table className="investor-table">
            <thead><tr><th>Bid Reference</th><th>Tender</th><th>Status</th><th>Submitted</th></tr></thead>
            <tbody>
              {(data?.recent_submissions || []).map((row) => (
                <tr key={row.id}><td>{row.bid_reference}</td><td>{row.tender__tender_reference}</td><td><span className="investor-status">{row.status}</span></td><td>{row.submission_time?.slice(0, 16)}</td></tr>
              ))}
              {!data?.recent_submissions?.length && <tr><td colSpan="4">No bid submissions.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

