import {
  FaEnvelope,
  FaMapMarkerAlt,
  FaPhoneAlt,
  FaQuestionCircle,
} from 'react-icons/fa';
import supportPanelImage from '../assets/1_6pageright.png';
import { nletaContactDetails } from '../../shared/config/contactDetails';

const frequentlyAskedQuestions = [
  'How to register as a Bidder?',
  'How to publish a tender?',
  'What documents are required?',
  'How to submit a bid?',
  'How to check tender results?',
];

export default function FaqContactPage() {
  return (
    <section className="faq-contact-section" aria-labelledby="faq-contact-title">
      <div className="faq-contact-title-bar">
        <h2 className="shell" id="faq-contact-title">6. FAQ &amp; Contact Us</h2>
      </div>

      <div className="faq-contact-layout">
        <section className="faq-panel" aria-labelledby="faq-title" id="help-faqs">
          <div className="faq-panel-heading">
            <h3 id="faq-title"><FaQuestionCircle aria-hidden="true" /> Frequently Asked Questions</h3>
            <a href="#faq-questions">View All <img className="arrow-icon" src="/right-arrow.png" alt="" aria-hidden="true" /></a>
          </div>
          <div className="faq-questions" id="faq-questions">
            {frequentlyAskedQuestions.map((question) => (
              <details className="faq-item" key={question}>
                <summary>
                  <span>{question}</span>
                  <img className="down-arrow" src="/angle-arrow-down.png" alt="" aria-hidden="true" />
                </summary>
                <p>
                  For guidance on this topic, please contact the portal support team using
                  the details in the Contact Us panel.
                </p>
              </details>
            ))}
          </div>
        </section>

        <section className="contact-panel" aria-labelledby="contact-title" id="contact-us">
          <div className="faq-panel-heading">
            <h3 id="contact-title"><FaPhoneAlt aria-hidden="true" /> Contact Us</h3>
          </div>
          <div className="contact-details">
            <div className="contact-item contact-address">
              <FaPhoneAlt aria-hidden="true" />
              <span><strong>Phone</strong>{nletaContactDetails.phoneNumbers.map((phone) => <a key={phone.href} href={phone.href}>{phone.display}</a>)}</span>
            </div>
            <div className="contact-item contact-address">
              <FaEnvelope aria-hidden="true" />
              <span><strong>Email</strong>{nletaContactDetails.emails.map((email) => <a key={email.href} href={email.href}>{email.display}</a>)}</span>
            </div>
            <div className="contact-item contact-address">
              <FaMapMarkerAlt aria-hidden="true" />
              <span><strong>Address</strong>{nletaContactDetails.address}</span>
            </div>
            <div className="contact-item contact-address">
              <span aria-hidden="true">@</span>
              <span><strong>Follow NLETA</strong>{nletaContactDetails.socialLinks.map((social) => <a key={social.href} href={social.href} target="_blank" rel="noreferrer">{social.label}</a>)}</span>
            </div>
          </div>
        </section>

        <aside
          className="faq-support-card"
          aria-label="Get support"
          style={{ backgroundImage: `url(${supportPanelImage})` }}
        >
          <div className="faq-support-content">
            <h3>Need Help?</h3>
            <p>Our support team is here to assist you.</p>
            <a href={nletaContactDetails.emails[0].href}>Get Support <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" aria-hidden="true" /></a>
          </div>
        </aside>
      </div>

      <aside className="faq-assistance-banner" aria-label="Phone support information">
        <div className="faq-assistance-banner-content">
          <h3>Need Assistance?</h3>
          <strong>We're Just a Call Away.</strong>
          <p>Making your e-Tendering experience simpler, smoother and hassle-free.</p>
          <a href={nletaContactDetails.phoneNumbers[0].href}>
            <FaPhoneAlt aria-hidden="true" />
            <span>{nletaContactDetails.phoneNumbers[0].display}</span>
          </a>
        </div>
      </aside>
    </section>
  );
}
