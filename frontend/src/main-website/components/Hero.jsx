import { FaUsers } from 'react-icons/fa';
import heroBanner from '../assets/hero-banner.jpg';

export default function Hero() {
  return (
    <section className="hero-banner" style={{ backgroundImage: `linear-gradient(90deg, rgba(52,81,110,.78) 0%, rgba(52,81,110,.5) 52%, rgba(35,52,68,.22) 100%), url(${heroBanner})` }}>
      <div className="shell hero-content">
        <h1>Welcome to NLETA e-Tender</h1>
        <p>Your One-Stop Platform for RWA, Government &amp; Institutional<br />Lift &amp; Escalator Tenders</p>
        <div className="hero-tagline"><FaUsers /> <span>Promoting Transparency</span><i>|</i><span>Ensuring Fair Competition</span><i>|</i><span>Building a Safer Tomorrow</span></div>
      </div>
    </section>
  );
}
