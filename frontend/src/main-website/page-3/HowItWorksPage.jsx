import {
  FaBuilding,
  FaEdit,
  FaGavel,
  FaRupeeSign,
  FaSearch,
  FaTrophy,
} from 'react-icons/fa';
import { Link } from 'react-router-dom';
import pageThreeImage from '../assets/1_3rdpage.png';

const steps = [
  {
    title: 'Organization Registration',
    description: 'Register as a buyer or bidder',
    icon: FaBuilding,
  },
  {
    title: 'Tender Creation',
    description: 'Publish your tender',
    icon: FaEdit,
  },
  {
    title: 'Bid Submission',
    description: 'Submit your bid online',
    icon: FaGavel,
  },
  {
    title: 'Tender Award',
    description: 'Award to the successful bidder',
    icon: FaTrophy,
  },
  {
    title: 'Financial Evaluation',
    description: 'Compare bids',
    icon: FaRupeeSign,
  },
  {
    title: 'Technical Evaluation',
    description: 'Verify credentials',
    icon: FaSearch,
  },
];

export default function HowItWorksPage() {
  return (
    <section className="how-it-works" aria-labelledby="how-it-works-title">
      <h2 className="how-it-works-heading" id="how-it-works-title">3. How It Works</h2>
      <div className="how-it-works-layout">
        <div className="how-it-works-left">
          <div className="how-it-works-visual">
            <img className="how-it-works-image" src={pageThreeImage} alt="" aria-hidden="true" />
            <div className="how-it-works-copy">
              <h3>How It Works?</h3>
              <p>A Simple and Transparent<br />Tender Process</p>
            </div>
          </div>
          <div className="how-it-works-promo">
            <p>Transparent Process.<br />Fair Opportunity for All.</p>
            <Link to="/#active-tenders">Learn More <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" aria-hidden="true" /></Link>
          </div>
        </div>

        <ol className="process-steps" aria-label="Tender process steps">
          {steps.map(({ title, description, icon: Icon }, index) => (
            <li className="process-step" key={title}>
              <span className="process-number">{index + 1}</span>
              <Icon className="process-icon" aria-hidden="true" />
              <h3>{title}</h3>
              <p>{description}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
