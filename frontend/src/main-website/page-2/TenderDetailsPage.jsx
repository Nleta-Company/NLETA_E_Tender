import { useEffect, useState } from 'react';
import { Link, Navigate, useLocation, useParams } from 'react-router-dom';
import { FaBuilding, FaCalendarAlt } from 'react-icons/fa';
import { FiMapPin } from 'react-icons/fi';
import { getTenderById } from '../../shared/utils/tenderService';
import BOQSheet from '../../shared/components/BOQSheet';
import { useAuth } from '../../shared/auth/AuthContext';

export default function TenderDetailsPage() {
  const { tenderId } = useParams();
  const [tender, setTender] = useState(null);
  const [state, setState] = useState('loading');
  const [showBOQSheet, setShowBOQSheet] = useState(false);
  const location = useLocation();
  const { user, isLoading } = useAuth();

  useEffect(() => {
    let active = true;
    setState('loading');
    getTenderById(tenderId)
      .then((data) => {
        if (!active) return;
        setTender(data);
        setState('ready');
      })
      .catch(() => {
        if (active) setState('error');
      });
    return () => { active = false; };
  }, [tenderId]);

  useEffect(() => {
    if (state !== 'ready' || !window.location.hash) return;
    if (decodeURIComponent(window.location.hash.slice(1)) === 'boq' && tender?.boq) {
      setShowBOQSheet(true);
      return;
    }
    const target = document.getElementById(decodeURIComponent(window.location.hash.slice(1)));
    target?.scrollIntoView();
  }, [state, tender]);

  if (!isLoading && !user) {
    return <Navigate to="/login" replace state={{ from: `${location.pathname}${location.search}${location.hash}` }} />;
  }

  if (state === 'loading') {
    return <div className="shell details-page"><div className="state-box">Loading tender details...</div></div>;
  }
  if (state === 'error' || !tender) {
    return <div className="shell details-page"><div className="state-box error">Tender not found or not currently published.</div></div>;
  }

  const tenderDetails = [
    ['Category', tender.work_category],
    ['Tender type', tender.tender_type],
    ['Project', tender.project_name],
    ['Location', tender.location],
    ['Submission deadline', tender.lastDate],
    ['Estimated value', tender.value],
    ['Tender reference', tender.tenderNo],
    ['Contract duration', tender.contract_duration],
  ].filter(([, value]) => value);
  const tenderRequirementDetails = [
    ['Technical specifications', tender.technical_specifications],
    ['Safety and inspection requirements', tender.safety_requirements],
    ['Applicable standards', tender.inspection_requirements],
    ['Minimum relevant experience', tender.minimum_experience],
    ['Experience categories', tender.similar_work_experience],
    ['Technical manpower', tender.technical_manpower],
    ['Eligibility criteria', tender.other_eligibility],
    ['Required licences', tender.required_licences],
    ['Required certifications', tender.required_certifications],
    ['Financial eligibility', tender.financial_eligibility],
    ['Payment terms', tender.payment_terms],
  ].filter(([, value]) => value);

  return (
    <div className="shell details-page">
      <div className="details-page-toolbar">
        <Link className="back-link" to="/categories">Back to tenders</Link>
        {(user?.role === 'investor' || user?.role === 'organisation') && (
          <div className="details-role-actions">
            {user.role === 'investor' && (
              <Link to={`/investor/tenders/${tender.id}/apply`}>Apply to Tender</Link>
            )}
            {user.role === 'organisation' && (
              <Link to="/organisation/tenders/create">Create Tender</Link>
            )}
          </div>
        )}
      </div>
      <div className="details-card">
        {tender.image
          ? <img className="details-logo" src={tender.image} alt={`${tender.organization} logo`} />
          : <div className="details-logo-placeholder" aria-hidden="true" />}
        <div className="details-content">
          <span className={`status status-${tender.status.toLowerCase()}`}>{tender.status}</span>
          <h1>{tender.title}</h1>
          <p><FaBuilding /> {tender.organization}</p>
          <p><FiMapPin /> {tender.location}</p>
          <p><FaCalendarAlt /> Last Date: {tender.lastDate}</p>
          <div className="details-grid">
            {tenderDetails.map(([label, value]) => (
              <div key={label}><span>{label}</span><strong>{value}</strong></div>
            ))}
          </div>
          {tender.description && <section><h2>Description</h2><p>{tender.description}</p></section>}
          {tender.detailed_work_description && <section><h2>Scope of work</h2><p>{tender.detailed_work_description}</p></section>}
          {tenderRequirementDetails.map(([label, value]) => (
            <section key={label}><h2>{label}</h2><p style={{ whiteSpace: 'pre-line' }}>{value}</p></section>
          ))}
          {tender.boq && (
            <section className="public-tender-boq" id="boq">
              <h2>Bill of Quantities (BOQ)</h2>
              <p>{tender.boq.contract_number || 'No contract number'} · {tender.boq.items.length} items</p>
              <button type="button" className="tender-boq-download" onClick={() => setShowBOQSheet(true)}>
                BOQ
              </button>
            </section>
          )}
        </div>
        {showBOQSheet && tender.boq && (
          <BOQSheet
            tender={tender}
            boq={tender.boq}
            downloadUrl={tender.boq.download_url}
            downloadFilename={`${tender.tenderNo || tenderId}-BOQ.xlsx`}
            onClose={() => setShowBOQSheet(false)}
          />
        )}
      </div>
    </div>
  );
}
