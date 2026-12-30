import { useEffect, useState } from 'react';
import { FiCheck, FiDownload, FiEye, FiFileText, FiRefreshCw, FiSearch, FiX } from 'react-icons/fi';
import { useSearchParams } from 'react-router-dom';
import { adminDownload, adminFileUrl, adminGet, adminPost, adminPatch } from '../services/adminApi';
import InvestorProfileAvatar from '../../Investor/components/InvestorProfileAvatar';

function PageHeader({ title, description }) {
  return (
    <div className="admin-page-heading">
      <div>
        <nav className="admin-breadcrumb" aria-label="Breadcrumb"><span>NLETA Administration</span><b>/</b><strong>{title}</strong></nav>
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
    </div>
  );
}

function DataPanel({ title, children, action }) {
  return (
    <section className="admin-panel">
      <header><h2>{title}</h2>{action}</header>
      {children}
    </section>
  );
}

function ListPage({ title, description, endpoint, columns, renderRow, actionEndpoint }) {
  const [searchParams] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  useEffect(() => {
    let active = true;
    const suffix = search ? `?search=${encodeURIComponent(search)}` : '';
    adminGet(`${endpoint}${suffix}`)
      .then((data) => { if (active) { setRows(Array.isArray(data) ? data : data.results || []); setError(''); } })
      .catch((requestError) => { if (active) setError(requestError.response?.data?.detail || 'Could not load records.'); });
    return () => { active = false; };
  }, [endpoint, search, refreshKey]);

  async function runAction(row, action, reason = '') {
    if (!actionEndpoint) return;
    await adminPost(actionEndpoint(row), { action, reason })
      .then(() => {
        setMessage('Action completed.');
        setError('');
        setRefreshKey((value) => value + 1);
      })
      .catch((requestError) => setMessage(requestError.response?.data?.detail || 'Action could not be completed.'));
  }

  return (
    <div className="admin-page">
      <PageHeader title={title} description={description} />
      {error && <div className="admin-state admin-state--error">{error}</div>}
      {message && <div className="admin-state">{message}</div>}
      <div className="admin-toolbar">
        <div className="admin-search"><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder={`Search ${title.toLowerCase()}`} /></div>
      </div>
      <DataPanel title={`${title} Records`}>
        <div className="admin-table-wrap">
          <table className="admin-table admin-table--wide">
            <thead><tr>{columns.map((column) => <th key={column}>{column}</th>)}</tr></thead>
            <tbody>
              {rows.map((row) => renderRow(row, runAction))}
              {!rows.length && <tr><td colSpan={columns.length}>No records found.</td></tr>}
            </tbody>
          </table>
        </div>
      </DataPanel>
    </div>
  );
}

function OrganisationAdminRow({ row, runAction }) {
  const [documents, setDocuments] = useState(row.documents || []);
  const [showDocuments, setShowDocuments] = useState(false);
  const [reasons, setReasons] = useState({});
  const [message, setMessage] = useState('');
  const [busyDocument, setBusyDocument] = useState(null);

  async function reviewDocument(document, action) {
    if (busyDocument) return;
    setBusyDocument(document.id);
    setMessage('');
    try {
      const updated = await adminPost(
        `/admin/organisations/${row.id}/documents/${document.id}/action/`,
        { action, reason: reasons[document.id] || '' },
      );
      setDocuments((current) => current.map((item) => item.id === updated.id ? updated : item));
      setMessage(`${document.title}: ${updated.verification_status.replaceAll('_', ' ')}.`);
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Document review action failed.');
    } finally {
      setBusyDocument(null);
    }
  }

  return (
    <>
      <tr key={row.id}>
        <td>{row.organisation_name}</td>
        <td>{row.owner?.email}</td>
        <td><span className="admin-status">{row.owner?.is_active ? 'Active' : 'Suspended'}</span></td>
        <td><span className="admin-status">{row.verification_status}</span></td>
        <td className="admin-table-actions">
          <button type="button" onClick={() => runAction(row, 'verify')}>Verify</button>
          <button type="button" onClick={() => runAction(row, 'resubmission', 'Documents require resubmission')}>Resubmit</button>
          <button type="button" onClick={() => runAction(row, row.owner?.is_active ? 'suspend' : 'reactivate', 'Admin account status change')}>{row.owner?.is_active ? 'Suspend' : 'Reactivate'}</button>
          <button type="button" onClick={() => setShowDocuments((open) => !open)}>Documents ({documents.length})</button>
        </td>
      </tr>
      {showDocuments && (
        <tr key={`documents-${row.id}`}>
          <td colSpan="5">
            <div className="admin-organisation-documents">
              {message && <div className="admin-state">{message}</div>}
              {documents.map((document) => (
                <article className="admin-organisation-document" key={document.id}>
                  <div className="admin-organisation-document-heading">
                    <FiFileText />
                    <div><strong>{document.title}</strong><span>{document.file_name || 'GSTIN exemption declaration'}</span></div>
                    <span className={`admin-status admin-status--${document.verification_status}`}>{document.verification_status.replaceAll('_', ' ')}</span>
                  </div>
                  {document.is_exempt && <p>Exemption reason: {document.exemption_reason}</p>}
                  {document.rejection_reason && <p className="admin-document-rejection">Rejection reason: {document.rejection_reason}</p>}
                  <div className="admin-table-actions">
                    {document.preview_url && <a href={adminFileUrl(document.preview_url)} target="_blank" rel="noreferrer"><FiEye /> Preview</a>}
                    {document.download_url && <a href={adminFileUrl(document.download_url)}><FiDownload /> Download</a>}
                    <button type="button" disabled={busyDocument === document.id || !document.is_complete} onClick={() => reviewDocument(document, 'verify')}><FiCheck /> Verify</button>
                    <input
                      aria-label={`Rejection reason for ${document.title}`}
                      placeholder="Required rejection reason"
                      value={reasons[document.id] || ''}
                      onChange={(event) => setReasons((current) => ({ ...current, [document.id]: event.target.value }))}
                    />
                    <button type="button" disabled={busyDocument === document.id || !reasons[document.id]?.trim()} onClick={() => reviewDocument(document, 'reject')}><FiX /> Reject</button>
                    {busyDocument === document.id && <span>Saving…</span>}
                  </div>
                </article>
              ))}
              {!documents.length && <p>No supporting documents submitted.</p>}
            </div>
          </td>
        </tr>
      )}
    </>
  );
}

export function ManageOrganisationsPage() {
  return (
    <ListPage
      title="Manage Organisations"
      description="Organisation accounts, verification and tender ownership."
      endpoint="/admin/organisations/"
      columns={['Organisation', 'Email', 'Status', 'Verification', 'Actions']}
      actionEndpoint={(row) => `/admin/organisations/${row.id}/action/`}
      renderRow={(row, runAction) => <OrganisationAdminRow key={row.id} row={row} runAction={runAction} />}
    />
  );
}

function InvestorAdminRow({ row, runAction }) {
  const [details, setDetails] = useState(null);
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [busyAction, setBusyAction] = useState('');
  const [companyStatus, setCompanyStatus] = useState(row.company_profile_status);
  const [completion, setCompletion] = useState(row.company_profile_completion);
  const [profileReason, setProfileReason] = useState('');
  const [documentReasons, setDocumentReasons] = useState({});
  const [message, setMessage] = useState('');

  async function loadDetails() {
    setLoading(true);
    setMessage('');
    try {
      const loaded = await adminGet(`/admin/investors/${row.id}/`);
      setDetails(loaded);
      setCompanyStatus(loaded.company_profile?.verification_status || 'not_submitted');
      setCompletion(loaded.company_profile?.completion_percentage ?? 0);
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Could not load Investor company details.');
    } finally {
      setLoading(false);
    }
  }

  async function toggleDetails() {
    const nextExpanded = !expanded;
    setExpanded(nextExpanded);
    if (nextExpanded && !details) await loadDetails();
  }

  async function reviewProfile(action) {
    setBusyAction(`profile-${action}`);
    setMessage('');
    try {
      await adminPost(`/admin/investors/${row.id}/profile-action/`, {
        action,
        reason: profileReason,
      });
      setProfileReason('');
      await loadDetails();
      setMessage(`Company profile ${action} action completed.`);
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Company profile review failed.');
    } finally {
      setBusyAction('');
    }
  }

  async function reviewDocument(document, action) {
    setBusyAction(`document-${document.id}`);
    setMessage('');
    try {
      await adminPost(
        `/admin/investors/${row.id}/documents/${document.id}/action/`,
        { action, reason: documentReasons[document.id] || '' },
      );
      await loadDetails();
      setMessage(`${document.title}: ${action} action completed.`);
    } catch (error) {
      setMessage(error.response?.data?.detail || 'Investor document review failed.');
    } finally {
      setBusyAction('');
    }
  }

  const profile = details?.company_profile;
  const profileCanBeVerified = Boolean(
    profile
    && !profile.missing_company_information?.length
    && profile.required_documents?.length
    && profile.required_documents.every((document) => document.status === 'verified'),
  );
  const profileFields = [
    ['Legal company name', 'legal_company_name'],
    ['Business type', 'business_type'],
    ['Registration number', 'registration_number'],
    ['PAN', 'pan_number'],
    ['GSTIN', 'gst_number'],
    ['Registered address', 'registered_address'],
    ['State', 'state'],
    ['District', 'district'],
    ['City', 'city'],
    ['PIN code', 'pin_code'],
    ['Authorised representative', 'authorised_representative'],
    ['Designation', 'designation'],
  ];

  return (
    <>
      <tr>
        <td>{row.full_name}</td>
        <td>{row.email}</td>
        <td><span className="admin-status">{row.is_active ? 'Active' : 'Suspended'}</span></td>
        <td><span className="admin-status">{row.is_email_verified ? 'Verified' : 'Pending'}</span></td>
        <td><span className={`admin-status admin-status--${companyStatus}`}>{(companyStatus || 'not_submitted').replaceAll('_', ' ')}</span></td>
        <td>{completion ?? 0}%</td>
        <td className="admin-table-actions">
          <button type="button" onClick={() => runAction(row, 'verify')}>Verify account</button>
          <button type="button" onClick={() => runAction(row, 'resubmission', 'Account requires resubmission')}>Resubmit account</button>
          <button type="button" onClick={() => runAction(row, row.is_active ? 'suspend' : 'reactivate', 'Admin account status change')}>{row.is_active ? 'Suspend' : 'Reactivate'}</button>
          <button type="button" onClick={toggleDetails}>{expanded ? 'Hide company profile' : 'View company profile'}</button>
        </td>
      </tr>
      {expanded && (
        <tr>
          <td colSpan="7">
            {message && <div className="admin-state" role="status">{message}</div>}
            {loading && <div className="admin-state">Loading company profile…</div>}
            {!loading && details && (
              <div className="admin-organisation-documents">
                {!profile && <p>This Investor has not created a company profile yet.</p>}
                {profile && (
                  <>
                    <section>
                      <h3>Company information</h3>
                      {profile.has_profile_image && (
                        <InvestorProfileAvatar
                          profile={profile}
                          name={profile.legal_company_name || row.full_name}
                          className="admin-investor-avatar"
                          imageEndpoint={`/investor/profile/image/?investor_id=${row.id}&signed=1`}
                          getImage={adminGet}
                          downloadImage={adminDownload}
                        />
                      )}
                      <div className="admin-investor-profile-fields">
                        {profileFields.map(([label, field]) => (
                          <div key={field}><strong>{label}</strong><span>{profile[field] || '—'}</span></div>
                        ))}
                      </div>
                      <p>
                        Profile verification: <span className={`admin-status admin-status--${profile.verification_status}`}>
                          {profile.verification_status.replaceAll('_', ' ')}
                        </span>
                      </p>
                      {profile.verification_remarks && <p className="admin-document-rejection">Admin remarks: {profile.verification_remarks}</p>}
                      <p>Completion: {profile.completion_percentage}%</p>
                      {!!profile.missing_company_information?.length && (
                        <p>Missing company information: {profile.missing_company_information.map((item) => item.label).join(', ')}</p>
                      )}
                      {!!profile.missing_documents?.length && (
                        <p>Missing/rejected documents: {profile.missing_documents.map((item) => item.title).join(', ')}</p>
                      )}
                      {!!profile.pending_documents?.length && (
                        <p>Documents awaiting review: {profile.pending_documents.map((item) => item.title).join(', ')}</p>
                      )}
                      <div className="admin-table-actions">
                        <button
                          type="button"
                          disabled={busyAction.startsWith('profile-') || !profileCanBeVerified}
                          onClick={() => reviewProfile('verify')}
                        >Verify company profile</button>
                        <input
                          aria-label="Company profile rejection reason"
                          placeholder="Required rejection reason"
                          value={profileReason}
                          onChange={(event) => setProfileReason(event.target.value)}
                        />
                        <button
                          type="button"
                          disabled={busyAction.startsWith('profile-') || !profileReason.trim()}
                          onClick={() => reviewProfile('reject')}
                        >Reject company profile</button>
                        <button
                          type="button"
                          disabled={busyAction.startsWith('profile-') || !profileReason.trim()}
                          onClick={() => reviewProfile('resubmission')}
                        >Request profile resubmission</button>
                      </div>
                    </section>
                    <section>
                      <h3>Company documents and replacement history</h3>
                      {(details.documents || []).map((document) => (
                        <article className="admin-organisation-document" key={document.id}>
                          <div className="admin-organisation-document-heading">
                            <FiFileText />
                            <div>
                              <strong>{document.title}</strong>
                              <span>{document.file_name || 'File unavailable'} · {document.is_current ? 'Current version' : 'Previous version'}</span>
                            </div>
                            <span className={`admin-status admin-status--${document.status}`}>{document.status.replaceAll('_', ' ')}</span>
                          </div>
                          {document.remarks && <p className="admin-document-rejection">Review remarks: {document.remarks}</p>}
                          {document.reviewed_by_name && <p>Reviewed by {document.reviewed_by_name}{document.reviewed_at ? ` · ${document.reviewed_at.slice(0, 10)}` : ''}</p>}
                          <div className="admin-table-actions">
                            {document.preview_url && <a href={adminFileUrl(document.preview_url)} target="_blank" rel="noreferrer"><FiEye /> Preview</a>}
                            {document.download_url && <a href={adminFileUrl(document.download_url)}><FiDownload /> Download</a>}
                            {document.is_current && (
                              <>
                                <button
                                  type="button"
                                  disabled={busyAction === `document-${document.id}`}
                                  onClick={() => reviewDocument(document, 'verify')}
                                ><FiCheck /> Verify document</button>
                                <input
                                  aria-label={`Rejection reason for ${document.title}`}
                                  placeholder="Required rejection reason"
                                  value={documentReasons[document.id] || ''}
                                  onChange={(event) => setDocumentReasons((current) => ({ ...current, [document.id]: event.target.value }))}
                                />
                                <button
                                  type="button"
                                  disabled={busyAction === `document-${document.id}` || !documentReasons[document.id]?.trim()}
                                  onClick={() => reviewDocument(document, 'reject')}
                                ><FiX /> Reject document</button>
                              </>
                            )}
                          </div>
                        </article>
                      ))}
                      {!details.documents?.length && <p>No supporting documents submitted.</p>}
                    </section>
                  </>
                )}
              </div>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

export function ManageInvestorsPage() {
  return (
    <ListPage
      title="Manage Investors"
      description="Investor account status and separate company-profile/document verification."
      endpoint="/admin/investors/"
      columns={['Investor', 'Email', 'Account status', 'Email verified', 'Company profile', 'Completion', 'Actions']}
      actionEndpoint={(row) => `/admin/investors/${row.id}/action/`}
      renderRow={(row, runAction) => <InvestorAdminRow key={row.id} row={row} runAction={runAction} />}
    />
  );
}

export function ManageTendersPage() {
  const [searchParams] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [remarks, setRemarks] = useState({});
  const [busyCancellationId, setBusyCancellationId] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const highlightedCancellationId = searchParams.get('cancellation_request');

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      const query = new URLSearchParams();
      if (search.trim()) query.set('search', search.trim());
      if (highlightedCancellationId) query.set('cancellation_request', highlightedCancellationId);
      const suffix = query.toString() ? `?${query.toString()}` : '';
      adminGet(`/admin/tenders/${suffix}`)
        .then((data) => {
          if (!active) return;
          setRows(Array.isArray(data) ? data : data.results || []);
          setError('');
        })
        .catch((requestError) => {
          if (active) setError(requestError.response?.data?.detail || 'Could not load tenders.');
        });
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [search, highlightedCancellationId]);

  useEffect(() => {
    if (!highlightedCancellationId) return;
    document.getElementById(`cancellation-request-${highlightedCancellationId}`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [rows, highlightedCancellationId]);

  async function reviewCancellation(cancellation, action) {
    if (busyCancellationId === cancellation.id) return;
    const decisionRemarks = remarks[cancellation.id]?.trim() || '';
    if (action === 'reject' && !decisionRemarks) {
      setError('Enter the reason for rejecting this cancellation request.');
      return;
    }
    setBusyCancellationId(cancellation.id);
    setError('');
    setMessage('');
    try {
      const decision = await adminPost(`/admin/tenders/cancellations/${cancellation.id}/action/`, {
        action,
        remarks: decisionRemarks,
      });
      setMessage(
        action === 'approve'
          ? 'Cancellation approved and tender cancelled.'
          : action === 'restart'
            ? `Tender restarted and restored to ${decision.tender_status.replaceAll('_', ' ')}.`
            : 'Cancellation rejected; tender status was not changed.',
      );
      const query = new URLSearchParams();
      if (search.trim()) query.set('search', search.trim());
      if (highlightedCancellationId) query.set('cancellation_request', highlightedCancellationId);
      const suffix = query.toString() ? `?${query.toString()}` : '';
      const data = await adminGet(`/admin/tenders/${suffix}`);
      setRows(Array.isArray(data) ? data : data.results || []);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not review cancellation request.');
    } finally {
      setBusyCancellationId(null);
    }
  }

  return (
    <div className="admin-page">
      <PageHeader title="Manage All Tenders" description="Review tender records and organisation cancellation requests. Restart an approved cancellation to restore its previous status." />
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      <div className="admin-toolbar"><div className="admin-search"><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search tender reference or organisation" /></div></div>
      <DataPanel title="Tender Records">
        <div className="admin-table-wrap">
          <table className="admin-table admin-table--wide">
            <thead><tr><th>Tender ID</th><th>Title</th><th>Organisation</th><th>Category</th><th>Status</th><th>Updated</th><th>Cancellation requests</th></tr></thead>
            <tbody>{rows.map((row) => (
              <tr key={row.id}>
                <td>{row.tender_reference}</td>
                <td>{row.tender_title}</td>
                <td>{row.organisation_name}</td>
                <td>{row.work_category}</td>
                <td><span className="admin-status">{row.status}</span></td>
                <td>{row.updated_at?.slice(0, 10)}</td>
                <td className="admin-cancellation-cell">
                  {row.cancellation_requests?.length ? (
                    <div className="admin-cancellation-list">
                      {row.cancellation_requests.map((cancellation) => (
                        <article
                          className={`admin-cancellation-card${String(cancellation.id) === highlightedCancellationId ? ' admin-cancellation-card--highlighted' : ''}`}
                          id={`cancellation-request-${cancellation.id}`}
                          key={cancellation.id}
                          tabIndex="-1"
                        >
                          <div className="admin-cancellation-heading">
                            <span className={`admin-status admin-status--${cancellation.status}`}>{cancellation.status}</span>
                            <time>{cancellation.created_at?.replace('T', ' ').slice(0, 16)}</time>
                          </div>
                          <p><strong>Requested by:</strong> {cancellation.requested_by_name}</p>
                          <p className="admin-cancellation-reason"><strong>Reason:</strong> {cancellation.reason}</p>
                          {cancellation.remarks && <p><strong>Admin decision:</strong> {cancellation.remarks}</p>}
                          {cancellation.supporting_document_url && <p><a href={`${adminFileUrl(cancellation.supporting_document_url)}?download=1`} target="_blank" rel="noreferrer"><FiDownload /> Supporting document</a></p>}
                          {cancellation.status === 'requested' && (
                            <>
                              <label className="admin-cancellation-remarks">
                                <span>Rejection reason (required to reject)</span>
                                <textarea value={remarks[cancellation.id] || ''} onChange={(event) => setRemarks((current) => ({ ...current, [cancellation.id]: event.target.value }))} rows="3" />
                              </label>
                              <div className="admin-table-actions">
                                <button type="button" disabled={busyCancellationId === cancellation.id} onClick={() => reviewCancellation(cancellation, 'approve')}>
                                  <FiCheck /> {busyCancellationId === cancellation.id ? 'Saving…' : 'Approve & cancel'}
                                </button>
                                <button type="button" disabled={busyCancellationId === cancellation.id || !remarks[cancellation.id]?.trim()} onClick={() => reviewCancellation(cancellation, 'reject')}>
                                  <FiX /> Reject
                                </button>
                              </div>
                            </>
                          )}
                          {cancellation.status === 'approved'
                            && row.status === 'cancelled'
                            && row.cancellation_requests[0]?.id === cancellation.id && (
                              <div className="admin-table-actions">
                                <button type="button" disabled={busyCancellationId === cancellation.id} onClick={() => reviewCancellation(cancellation, 'restart')}>
                                  <FiRefreshCw /> {busyCancellationId === cancellation.id ? 'Restarting…' : 'Restart tender'}
                                </button>
                              </div>
                            )}
                        </article>
                      ))}
                    </div>
                  ) : 'None'}
                </td>
              </tr>
            ))}</tbody>
            {!rows.length && <tbody><tr><td colSpan="7">No tenders found.</td></tr></tbody>}
          </table>
        </div>
      </DataPanel>
    </div>
  );
}

export function AdminAmendmentsPage() {
  const [searchParams] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [remarks, setRemarks] = useState({});
  const [busyId, setBusyId] = useState(null);
  const highlightedCorrigendumId = searchParams.get('corrigendum_id');

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  useEffect(() => {
    let active = true;
    const timer = window.setTimeout(() => {
      const query = new URLSearchParams();
      if (search.trim()) query.set('search', search.trim());
      if (highlightedCorrigendumId) query.set('corrigendum_id', highlightedCorrigendumId);
      const suffix = query.toString() ? `?${query.toString()}` : '';
      adminGet(`/admin/corrigenda/${suffix}`)
        .then((data) => { if (active) { setRows(Array.isArray(data) ? data : data.results || []); setError(''); } })
        .catch((requestError) => { if (active) setError(requestError.response?.data?.detail || 'Could not load tender amendments.'); });
    }, 250);
    return () => { active = false; window.clearTimeout(timer); };
  }, [search, highlightedCorrigendumId]);

  useEffect(() => {
    if (!highlightedCorrigendumId) return;
    document.getElementById(`admin-corrigendum-${highlightedCorrigendumId}`)
      ?.scrollIntoView({ behavior: 'smooth', block: 'center' });
  }, [rows, highlightedCorrigendumId]);

  async function reviewAmendment(row, action) {
    const decisionRemarks = remarks[row.id]?.trim() || '';
    if (action === 'reject' && !decisionRemarks) {
      setError('Enter the reason for rejecting this amendment request.');
      return;
    }
    setBusyId(row.id);
    setError('');
    setMessage('');
    try {
      await adminPost(`/admin/corrigenda/${row.id}/action/`, {
        action,
        remarks: decisionRemarks,
      });
      setMessage(action === 'approve'
        ? `Amendment No. ${row.amendment_number} approved and published.`
        : `Amendment No. ${row.amendment_number} rejected; tender details were not changed.`);
      const query = new URLSearchParams();
      if (search.trim()) query.set('search', search.trim());
      if (highlightedCorrigendumId) query.set('corrigendum_id', highlightedCorrigendumId);
      const suffix = query.toString() ? `?${query.toString()}` : '';
      const data = await adminGet(`/admin/corrigenda/${suffix}`);
      setRows(Array.isArray(data) ? data : data.results || []);
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Amendment review could not be completed.');
    } finally {
      setBusyId(null);
    }
  }

  return (
    <div className="admin-page">
      <PageHeader title="Tender Amendments" description="Review amendment requests before tender changes are published to Investors." />
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      <div className="admin-toolbar"><div className="admin-search"><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search tender reference or organisation" /></div></div>
      <DataPanel title="Amendment Records">
        <div className="admin-table-wrap">
          <table className="admin-table admin-table--wide">
            <thead><tr><th>Tender</th><th>Organisation</th><th>Amendment</th><th>Type</th><th>Status</th><th>Issue date</th><th>Notifications / Review</th></tr></thead>
            <tbody>{rows.map((row) => (
              <tr
                className={String(row.id) === highlightedCorrigendumId ? 'admin-amendment-row--highlighted' : ''}
                id={`admin-corrigendum-${row.id}`}
                key={row.id}
              >
                <td>{row.tender_reference}<small className="admin-amendment-subtitle">{row.tender_title}</small></td>
                <td>{row.organisation_name}</td>
                <td>No. {row.amendment_number}</td>
                <td>{row.amendment_type?.replaceAll('_', ' ')}</td>
                <td><span className={`admin-status admin-status--${row.status}`}>
                  {row.status === 'requested' ? 'Pending Admin approval' : row.status}
                </span></td>
                <td>{row.issue_date}</td>
                <td>
                  {row.status === 'requested' && (
                    <div className="admin-amendment-review">
                      <label>
                        <span>Admin remarks (required for rejection)</span>
                        <textarea
                          value={remarks[row.id] || ''}
                          onChange={(event) => setRemarks((current) => ({ ...current, [row.id]: event.target.value }))}
                          rows="2"
                        />
                      </label>
                      <div className="admin-table-actions">
                        <button type="button" disabled={busyId === row.id} onClick={() => reviewAmendment(row, 'approve')}>
                          <FiCheck /> Approve &amp; publish
                        </button>
                        <button type="button" disabled={busyId === row.id || !remarks[row.id]?.trim()} onClick={() => reviewAmendment(row, 'reject')}>
                          <FiX /> Reject
                        </button>
                        {busyId === row.id && <span>Saving…</span>}
                      </div>
                    </div>
                  )}
                  {row.notifications?.generated_count ?? 0}
                  {row.notifications?.recipients?.length > 0 && (
                    <details
                      className="admin-amendment-details"
                      open={String(row.id) === highlightedCorrigendumId}
                    >
                      <summary>Recipients</summary>
                      {row.notifications.recipients.map((recipient, index) => <p key={`${row.id}-recipient-${index}`}>{recipient.name} · {recipient.is_read ? 'Read' : 'Unread'}</p>)}
                    </details>
                  )}
                  <details
                    className="admin-amendment-details"
                    open={String(row.id) === highlightedCorrigendumId}
                  >
                    <summary>View details & audit</summary>
                    <p><strong>Reason:</strong> {row.reason}</p>
                    <p><strong>Details:</strong> {row.details}</p>
                    {row.review_remarks && <p><strong>Admin decision:</strong> {row.review_remarks}</p>}
                    {row.reviewed_by_name && <p><strong>Reviewed by:</strong> {row.reviewed_by_name} · {row.reviewed_at?.replace('T', ' ').slice(0, 16)}</p>}
                    {Object.entries(row.amendment?.new_values || {}).map(([field, value]) => (
                      <p key={field}><strong>{field.replaceAll('_', ' ')}:</strong> {String(row.amendment.previous_values?.[field] ?? 'Not set')} → {String(value)}</p>
                    ))}
                    {row.amendment?.revised_document_url && <p><a href={adminFileUrl(`${row.amendment.revised_document_url}?download=1`)} target="_blank" rel="noreferrer">Download revised document</a></p>}
                    {row.audit_trail?.map((log) => <p key={log.id}>{log.action} · {log.actor} · {log.created_at?.replace('T', ' ').slice(0, 16)} · {log.summary}</p>)}
                  </details>
                </td>
              </tr>
            ))}</tbody>
          </table>
          {!rows.length && <div className="admin-empty">No amendment records found.</div>}
        </div>
      </DataPanel>
    </div>
  );
}

export function BidMonitoringPage() {
  const [data, setData] = useState(null);
  useEffect(() => { adminGet('/admin/bids/').then(setData).catch(() => setData(null)); }, []);
  return (
    <div className="admin-page">
      <PageHeader title="Bid Monitoring" description="Tender participation and bid lifecycle monitoring." />
      <div className="admin-mini-stat-grid">
        {[['Total Bids', data?.summary?.total_bids], ['Technical Submitted', data?.summary?.technical_submitted], ['Qualified', data?.summary?.qualified_bids], ['Awarded', data?.summary?.awarded_bids]].map(([label, value]) => (
          <div className="admin-mini-stat" key={label}><strong>{value ?? 0}</strong><span>{label}</span></div>
        ))}
      </div>
      <DataPanel title="Bid Activity">
        <div className="admin-table-wrap">
          <table className="admin-table admin-table--wide">
            <thead><tr><th>Bid Reference</th><th>Tender</th><th>Investor</th><th>Status</th><th>Submitted</th></tr></thead>
            <tbody>{(data?.bids || []).map((row) => <tr key={row.id}><td>{row.bid_reference}</td><td>{row.tender__tender_reference}</td><td>{row.bidder__full_name}</td><td><span className="admin-status">{row.status}</span></td><td>{row.submission_time?.slice(0, 16)}</td></tr>)}</tbody>
          </table>
          {!data?.bids?.length && <div className="admin-empty">No bid records.</div>}
        </div>
      </DataPanel>
    </div>
  );
}

export function ApprovalsPage() {
  const [rows, setRows] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function loadApprovals() {
    try {
      const data = await adminGet('/admin/approvals/');
      setRows(Array.isArray(data) ? data : data.results || []);
      setError('');
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not load approval requests.');
    }
  }

  useEffect(() => { loadApprovals(); }, []);

  async function action(row, status) {
    setMessage('');
    setError('');
    try {
      await adminPost(`/admin/approvals/${row.id}/action/`, { status, remarks: status === 'approved' ? 'Approved by Admin.' : 'Held for review.' });
      setMessage(`Request ${row.reference_id} marked ${status}.`);
      await loadApprovals();
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not update approval request.');
    }
  }

  return (
    <div className="admin-page">
      <PageHeader title="Approvals" description="Central approval queue for platform workflows." />
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      <DataPanel title="Pending Approval Items">
        <div className="admin-table-wrap"><table className="admin-table admin-table--wide"><thead><tr><th>Reference</th><th>Type</th><th>Submitted by</th><th>Status</th><th>Actions</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id}><td>{row.reference_id}</td><td>{row.request_type}</td><td>{row.submitted_name}</td><td><span className="admin-status">{row.status}</span></td><td className="admin-table-actions"><button type="button" onClick={() => action(row, 'approved')}>Approve</button><button type="button" onClick={() => action(row, 'held')}>Hold</button></td></tr>)}</tbody></table>
          {!rows.length && <div className="admin-empty">No approval requests.</div>}
        </div>
      </DataPanel>
    </div>
  );
}

export function ComplaintsPage() {
  const [searchParams] = useSearchParams();
  const [organisationRows, setOrganisationRows] = useState([]);
  const [investorRows, setInvestorRows] = useState([]);
  const [search, setSearch] = useState(() => searchParams.get('search') || '');
  const [remarks, setRemarks] = useState({});
  const [busyKey, setBusyKey] = useState('');
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  async function loadComplaints() {
    try {
      const [orgData, invData] = await Promise.all([
        adminGet('/admin/complaints/').catch(() => []),
        adminGet('/admin/investor-support/').catch(() => []),
      ]);
      setOrganisationRows(Array.isArray(orgData) ? orgData : orgData.results || []);
      setInvestorRows(Array.isArray(invData) ? invData : []);
    } catch {
      setError('Could not load complaints.');
    }
  }

  useEffect(() => {
    loadComplaints();
  }, []);

  async function updateComplaintStatus(row, status) {
    const key = `${row.source}-${row.id}`;
    const note = (remarks[key] || '').trim();
    if (['resolved', 'closed'].includes(status) && !note) {
      setError('Enter resolution remarks before marking a complaint resolved or closed.');
      return;
    }
    setBusyKey(key);
    setError('');
    setMessage('');
    const endpoint = row.source === 'Organisation'
      ? `/admin/complaints/${row.id}/action/`
      : `/admin/investor-support/${row.id}/action/`;
    try {
      await adminPost(endpoint, { status, remarks: note });
      setMessage(`${row.source} ticket #${row.id} updated.`);
      await loadComplaints();
    } catch (requestError) {
      setError(requestError.response?.data?.detail || 'Could not update complaint status.');
    } finally {
      setBusyKey('');
    }
  }

  const term = search.trim().toLowerCase();
  const rows = [
    ...organisationRows.map((row) => ({ ...row, source: 'Organisation' })),
    ...investorRows.map((row) => ({ ...row, source: 'Investor' })),
  ].filter((row) => !term || [row.subject, row.description, row.category, row.source, row.status].some(
    (value) => String(value || '').toLowerCase().includes(term),
  ));

  return (
    <div className="admin-page">
      <PageHeader title="Complaints & Disputes" description="Organisation and Investor complaint management." />
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {message && <div className="admin-state" role="status">{message}</div>}
      <div className="admin-toolbar"><div className="admin-search"><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search complaints" /></div></div>
      <DataPanel title="Complaint Records">
        <div className="admin-table-wrap"><table className="admin-table admin-table--wide"><thead><tr><th>ID</th><th>Source</th><th>Subject &amp; Details</th><th>Category</th><th>Status</th><th>Created</th><th>Actions</th></tr></thead><tbody>{rows.map((row) => {
          const key = `${row.source}-${row.id}`;
          return (
            <tr key={key}>
              <td>{row.id}</td>
              <td>{row.source}</td>
              <td><strong>{row.subject}</strong>{row.description && <div><small>{row.description}</small></div>}</td>
              <td>{row.category}</td>
              <td><span className="admin-status">{String(row.status || '').replaceAll('_', ' ')}</span></td>
              <td>{row.created_at?.slice(0, 10)}</td>
              <td>
                <input
                  value={remarks[key] || ''}
                  onChange={(event) => setRemarks((current) => ({ ...current, [key]: event.target.value }))}
                  placeholder="Remarks (required to resolve/close)"
                />
                <div className="admin-table-actions">
                  <button type="button" disabled={busyKey === key} onClick={() => updateComplaintStatus(row, 'in_progress')}>In Progress</button>
                  <button type="button" disabled={busyKey === key} onClick={() => updateComplaintStatus(row, 'resolved')}>Resolve</button>
                  <button type="button" disabled={busyKey === key} onClick={() => updateComplaintStatus(row, 'closed')}>Close</button>
                </div>
              </td>
            </tr>
          );
        })}</tbody></table>{!rows.length && <div className="admin-empty">No complaints.</div>}</div>
      </DataPanel>
    </div>
  );
}

export function ReportsPage() {
  const [report, setReport] = useState(null);
  useEffect(() => { adminGet('/admin/reports/').then(setReport).catch(() => setReport(null)); }, []);
  const cards = report ? [
    ['Tender records', report.tender_report?.length],
    ['Organisation records', report.organisation_report?.length],
    ['Investor records', report.investor_report?.length],
    ['Payment records', report.payment_report?.length],
    ['Complaint records', report.complaint_report?.length],
  ] : [];
  return (
    <div className="admin-page">
      <PageHeader title="Reports & Analytics" description="Real database reports and platform summaries." />
      <div className="admin-mini-stat-grid">{cards.map(([label, value]) => <div className="admin-mini-stat" key={label}><strong>{value ?? 0}</strong><span>{label}</span></div>)}</div>
      {!cards.length && <div className="admin-empty">No report data available.</div>}
    </div>
  );
}

export function PlatformSettingsPage() {
  const [rows, setRows] = useState([]);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  useEffect(() => {
    adminGet('/admin/settings/')
      .then((data) => setRows(Array.isArray(data) ? data : data.results || []))
      .catch((requestError) => {
        setError(requestError.response?.data?.detail || 'Could not load platform settings.');
      });
  }, []);

  return (
    <div className="admin-page">
      <PageHeader title="Platform Settings" description="Database-backed general platform configuration." />
      {message && <div className="admin-state">{message}</div>}
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      <DataPanel title="Settings">
        <div className="admin-settings-list">{rows.map((row) => <label key={row.id}><span>{row.key}</span><input defaultValue={row.value} onBlur={(event) => adminPatch(`/admin/settings/${row.id}/`, { value: event.target.value }).then(() => { setError(''); setMessage('Setting saved.'); }).catch((requestError) => setError(requestError.response?.data?.detail || 'Could not save setting.'))} /></label>)}</div>
        {!rows.length && <div className="admin-empty">No platform settings configured.</div>}
      </DataPanel>
    </div>
  );
}

export function AuditLogsPage() {
  const [searchParams] = useSearchParams();
  const [rows, setRows] = useState([]);
  const [search, setSearch] = useState(() => searchParams.get('search') || '');

  useEffect(() => {
    setSearch(searchParams.get('search') || '');
  }, [searchParams]);

  useEffect(() => {
    const suffix = search.trim() ? `?search=${encodeURIComponent(search.trim())}` : '';
    adminGet(`/admin/audit-logs/${suffix}`)
      .then((data) => setRows(Array.isArray(data) ? data : data.results || []))
      .catch(() => setRows([]));
  }, [search]);

  return (
    <div className="admin-page">
      <PageHeader title="Audit Logs" description="Permanent Admin and system activity records." />
      <div className="admin-toolbar"><div className="admin-search"><FiSearch /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search audit logs" /></div></div>
      <DataPanel title="Recent Activity">
        <div className="admin-table-wrap"><table className="admin-table admin-table--wide"><thead><tr><th>ID</th><th>Admin</th><th>Action</th><th>Entity</th><th>Previous</th><th>New</th><th>Time</th></tr></thead><tbody>{rows.map((row) => <tr key={row.id}><td>{row.id}</td><td>{row.admin_name}</td><td>{row.action}</td><td>{row.entity_type}: {row.entity_reference}</td><td>{row.previous_status || '-'}</td><td>{row.new_status || '-'}</td><td>{row.created_at?.replace('T', ' ').slice(0, 16)}</td></tr>)}</tbody></table>{!rows.length && <div className="admin-empty">No audit records.</div>}</div>
      </DataPanel>
    </div>
  );
}
