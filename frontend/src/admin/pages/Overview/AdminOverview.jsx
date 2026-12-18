import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart, Bar, LineChart, Line, PieChart, Pie, Cell,
  XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend,
} from 'recharts';
import {
  FiAlertCircle, FiAward, FiCheckCircle, FiClock, FiFileText,
  FiFolder, FiUsers,
} from 'react-icons/fi';
import { adminGet } from '../../services/adminApi';

const COLORS = ['#123a73', '#4d7ca8', '#d7a44a', '#79a88a', '#9aa8b8', '#b94a4a'];

function StatCard({ label, value, icon: Icon, tone }) {
  return (
    <article className="admin-stat-card">
      <div className={`admin-stat-icon ${tone || ''}`}><Icon /></div>
      <div><strong>{value}</strong><span>{label}</span></div>
    </article>
  );
}

export default function AdminOverview() {
  const [data, setData] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    adminGet('/admin/dashboard/')
      .then((result) => { if (active) setData(result); })
      .catch((requestError) => { if (active) setError(requestError.response?.data?.detail || 'Could not load Admin dashboard.'); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const statistics = data?.statistics || {};
  const charts = data?.charts || {};
  const statCards = [
    ['total_tenders', 'Total Tenders', FiFolder, ''],
    ['active_tenders', 'Active Tenders', FiClock, 'blue'],
    ['completed_tenders', 'Completed Tenders', FiCheckCircle, 'green'],
    ['total_organisations', 'Registered Organisations', FiUsers, ''],
    ['total_investors', 'Registered Investors', FiUsers, 'blue'],
    ['pending_payment_approvals', 'Pending Approvals', FiAlertCircle, 'amber'],
  ];

  return (
    <div className="admin-page">
      <div className="admin-page-heading">
        <div>
          <nav className="admin-breadcrumb" aria-label="Breadcrumb"><span>Central Platform Management</span><b>/</b><strong>Overview</strong></nav>
          <h1>Administration Overview</h1>
          <p>Real-time platform statistics from Supabase PostgreSQL.</p>
        </div>
        <div className="admin-range-control"><span>Reporting period</span><select defaultValue="12m"><option value="7d">Last 7 days</option><option value="30d">Last 30 days</option><option value="90d">Last 90 days</option><option value="12m">Last 12 months</option></select></div>
      </div>
      {loading && <div className="admin-state">Loading dashboard analytics...</div>}
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}

      <section className="admin-stat-grid">
        {statCards.map(([key, label, Icon, tone]) => (
          <StatCard key={key} label={label} value={statistics[key] ?? 0} icon={Icon} tone={tone} />
        ))}
      </section>

      <section className="admin-chart-grid">
        <article className="admin-chart-card admin-chart-card--wide">
          <header><div><span>Tender activity</span><h2>Tender creation trend</h2></div></header>
          <div className="admin-chart">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={charts.tender_trends || []}>
                <CartesianGrid stroke="#edf1f5" strokeDasharray="3 3" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Line type="monotone" dataKey="count" name="Tenders" stroke="#123a73" strokeWidth={3} dot={{ r: 3 }} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </article>

        <article className="admin-chart-card">
          <header><div><span>Distribution</span><h2>Tender status</h2></div></header>
          <div className="admin-chart">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={charts.tender_status || []} dataKey="count" nameKey="status" innerRadius="58%" outerRadius="82%" paddingAngle={2}>
                  {(charts.tender_status || []).map((entry, index) => <Cell key={entry.status} fill={COLORS[index % COLORS.length]} />)}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </article>

        <article className="admin-chart-card">
          <header><div><span>Registrations</span><h2>Organisations and Investors</h2></div></header>
          <div className="admin-chart">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={(charts.organisation_trends || []).map((row) => ({
                month: row.month,
                organisations: row.count,
                investors: (charts.investor_trends || []).find((item) => item.month === row.month)?.count || 0,
              }))}>
                <CartesianGrid stroke="#edf1f5" strokeDasharray="3 3" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Legend />
                <Bar dataKey="organisations" fill="#123a73" radius={[3, 3, 0, 0]} />
                <Bar dataKey="investors" fill="#d7a44a" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </article>
      </section>

      <section className="admin-dashboard-grid">
        <article className="admin-panel">
          <header><h2>Recent Tenders</h2><Link to="/admin/tenders">View All</Link></header>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead><tr><th>Tender</th><th>Organisation</th><th>Status</th><th>Created</th></tr></thead>
              <tbody>
                {(data?.recent_tenders || []).map((row) => (
                  <tr key={row.id}><td>{row.tender_reference}</td><td>{row.organisation__organisation_name}</td><td><span className="admin-status">{row.status}</span></td><td>{row.created_at?.slice(0, 10)}</td></tr>
                ))}
                {!data?.recent_tenders?.length && <tr><td colSpan="4">No tender records.</td></tr>}
              </tbody>
            </table>
          </div>
        </article>
        <article className="admin-panel">
          <header><h2>Pending Payments</h2><Link to="/admin/payments">Review</Link></header>
          <div className="admin-table-wrap">
            <table className="admin-table">
              <thead><tr><th>Tender</th><th>Organisation</th><th>Submitted</th></tr></thead>
              <tbody>
                {(data?.pending_payments || []).map((row) => (
                  <tr key={row.id}><td>{row.tender__tender_reference}</td><td>{row.organisation__organisation_name}</td><td>{row.submitted_at?.slice(0, 10)}</td></tr>
                ))}
                {!data?.pending_payments?.length && <tr><td colSpan="3">No pending payments.</td></tr>}
              </tbody>
            </table>
          </div>
        </article>
      </section>
    </div>
  );
}
