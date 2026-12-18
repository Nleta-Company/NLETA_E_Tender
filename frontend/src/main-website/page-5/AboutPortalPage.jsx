import {
  FaBuilding,
  FaCheckCircle,
  FaClipboardList,
  FaHome,
  FaLandmark,
  FaTools,
  FaUsers,
} from 'react-icons/fa';
import aboutPortalImage from '../assets/1_4pageimg.png';

const portalStats = [
  { value: '12,500+', label: 'Registered Vendors', icon: FaUsers },
  { value: '8,200+', label: 'Published Tenders', icon: FaClipboardList },
  { value: '5,300+', label: 'Organizations', icon: FaUsers },
];

const stakeholders = [
  { label: 'RWA & Housing Societies', icon: FaHome },
  { label: 'Government Departments', icon: FaLandmark },
  { label: 'Lift & Escalator Companies', icon: FaBuilding },
  { label: 'Service Providers', icon: FaTools },
  { label: 'Industry Experts', icon: FaUsers },
];

const objectives = [
  'Enhance Transparency',
  'Promote Fair Competition',
  'Improve Lift Safety Standards',
];

export default function AboutPortalPage() {
  return (
    <section className="about-portal-page" aria-labelledby="about-portal-title">
      <div className="about-portal-hero" style={{ backgroundImage: `url(${aboutPortalImage})` }}>
        <div className="about-portal-container about-portal-hero-layout">
          <div className="about-portal-intro">
            <h2 id="about-portal-title">About the Portal</h2>
            <p>
              The Lift &amp; Escalator E-Tender Portal is a dedicated platform to promote
              transparency, efficiency and fairness in procurement of lift and escalator
              services across India.
            </p>
            <a href="#about-stakeholders" className="about-portal-button">
              Know More <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" aria-hidden="true" />
            </a>
          </div>
        </div>
        <aside className="about-portal-sidebar" aria-label="Portal statistics and objectives">
          <div className="about-portal-stats">
            {portalStats.map(({ value, label, icon: Icon }) => (
              <div className="about-portal-stat" key={label}>
                <Icon aria-hidden="true" />
                <div><strong>{value}</strong><span>{label}</span></div>
              </div>
            ))}
          </div>
          <section className="about-objectives" aria-labelledby="objectives-title">
            <h3 id="objectives-title">Our Objectives</h3>
            <ul>
              {objectives.map((objective) => (
                <li key={objective}><FaCheckCircle aria-hidden="true" /> {objective}</li>
              ))}
            </ul>
          </section>
        </aside>
      </div>

      <div className="about-portal-container about-portal-details" id="about-stakeholders">
        <section className="about-stakeholders" aria-labelledby="stakeholders-title">
          <h3 id="stakeholders-title">Our Key Stakeholders</h3>
          <div className="about-stakeholder-grid">
            {stakeholders.map(({ label, icon: Icon }) => (
              <article className="about-stakeholder-card" key={label}>
                <Icon aria-hidden="true" />
                <h4>{label}</h4>
              </article>
            ))}
          </div>
        </section>
      </div>
    </section>
  );
}
