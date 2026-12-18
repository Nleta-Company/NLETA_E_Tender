import { Link } from 'react-router-dom';
import { FaBuilding, FaCalendarAlt } from 'react-icons/fa';
import { FiMapPin } from 'react-icons/fi';
import { useAuth } from '../../shared/auth/AuthContext';

export default function TenderCard({ tender }) {
  const { user } = useAuth();

  const detailsTarget = `/tenders/${tender.id}`;

  return (
    <article className="tender-card">
      {tender.image
        ? <img className="tender-card-logo" src={tender.image} alt={`${tender.organization} logo`} />
        : <div className="tender-card-logo-placeholder" aria-hidden="true" />}
      <div className="tender-info">
        <span className={`status status-${tender.status.toLowerCase()}`}>{tender.status}</span>
        <h3>{tender.title}</h3>
        <div className="meta">
          <span><FaBuilding /> {tender.organization}</span>
          <i>|</i>
          <span><FiMapPin /> {tender.location}</span>
          <span><FaCalendarAlt /> Last Date: {tender.lastDate}</span>
          <i>|</i>
          <span>Tender No: {tender.tenderNo}</span>
        </div>
      </div>
      <div className="tender-value">
        <div className="tender-value-summary">
          <small>Estimated Value</small>
          <strong>{tender.value}</strong>
        </div>
        <div className="tender-card-actions">
          {user ? (
            <Link to={detailsTarget}>
              View Details <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" aria-hidden="true" />
            </Link>
          ) : (
            <Link to="/login" state={{ from: detailsTarget }}>
              View Details <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" aria-hidden="true" />
            </Link>
          )}
        </div>
      </div>
    </article>
  );
}
