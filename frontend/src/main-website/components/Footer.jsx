import { FaFacebookF, FaInstagram, FaLinkedinIn, FaGlobe } from 'react-icons/fa6';
import { Link } from 'react-router-dom';
import nletaLogo from '../assets/logo.png';
import footerBackdrop from '../assets/6_footer img.png';
import satyamevJayte from '../assets/satyamev jayte.png';
import { nletaContactDetails } from '../../shared/config/contactDetails';

const imageCredits = [
  { name: 'Elevator installation', artist: 'MTA Capital Construction Mega Projects', license: 'CC BY 2.0', href: 'https://commons.wikimedia.org/wiki/File:Elevator_installation_in_the_future_LIRR_Terminal._11-11-2019_(49070981232).jpg' },
  { name: 'Elevator motor', artist: 'Darklanlan', license: 'CC BY 4.0', href: 'https://commons.wikimedia.org/wiki/File:Elevator_motor_in_machine_room.jpg' },
  { name: 'Bank Station escalator', artist: 'N Chadwick', license: 'CC BY-SA 2.0', href: 'https://commons.wikimedia.org/wiki/File:Escalator,_Bank_Station_-_geograph.org.uk_-_5660756.jpg' },
  { name: 'Destination-control elevator', artist: 'Edward Orde', license: 'CC BY-SA 4.0', href: 'https://commons.wikimedia.org/wiki/File:Destination_control_elevator_interior_2.jpg' },
  { name: 'Chrysler Building elevator lobby', artist: 'Axel Tschentscher', license: 'CC BY-SA 4.0', href: 'https://commons.wikimedia.org/wiki/File:Chrysler_Central_Elevator_2019-10-03_20-18.jpg' },
  { name: 'Bata elevator control panel', artist: 'Mark Ahsmann', license: 'CC BY-SA 3.0', href: 'https://commons.wikimedia.org/wiki/File:Control_panel_Bata_elevator_office_nr_21_Zl%C3%ADn.JPG' },
  { name: 'Lower Manhattan skyline', artist: 'King of Hearts', license: 'CC BY-SA 3.0', href: 'https://commons.wikimedia.org/wiki/File:Lower_Manhattan_from_Jersey_City_November_2014_panorama_3.jpg' },
  { name: 'Stacked parking in New York', artist: 'Jérôme', license: 'CC BY-SA 3.0 (cropped for card)', href: 'https://commons.wikimedia.org/wiki/File:Stacked_parking_New_York_2010.jpg' },
  { name: 'Scissor lift platform', artist: 'ParadoxxX8', license: 'CC BY-SA 4.0 (cropped for card)', href: 'https://commons.wikimedia.org/wiki/File:Scherenarbeitsb%C3%BChne.jpg' },
  { name: 'Sportivnaya travelator tunnel', artist: "Alex 'Florstein' Fedorov", license: 'CC BY-SA 4.0 (cropped for card)', href: 'https://commons.wikimedia.org/wiki/File:Metro_SPB_Line5_Sportivnaya_Travelator_Tunnel.jpg' },
  { name: 'CNIM travolator at Bank Underground station', artist: 'LadyJetA1', license: 'CC BY-SA 4.0 (cropped for card)', href: 'https://commons.wikimedia.org/wiki/File:CNIM_Travolator_of_the_Bank_Underground_station,_Waterloo_and_City_Line.jpg' },
];

export default function Footer() {
  return (
    <footer id="footer" className="portal-footer" style={{ backgroundImage: `url(${footerBackdrop})` }}>
      <div className="shell footer-inner">
        <div className="footer-brand">
          <img className="footer-emblem" src={satyamevJayte} alt="Satyamev Jayate emblem" />
          <img src={nletaLogo} alt="NLETA logo" />
          <span><strong>NLETA e-Tender</strong><small>Lift &amp; Escalator<br />Transparent Tenders. Reliable Services.</small></span>
        </div>
        <nav className="footer-link-column" aria-label="Quick links">
          <strong>Quick Links</strong>
          <Link to="/">Home</Link><Link to="/categories">Tenders</Link><Link to="/results">Results</Link><Link to="/results#latest-notices">Notices</Link>
        </nav>
        <nav className="footer-link-column" aria-label="Useful links">
          <strong>Useful Links</strong>
          <Link to="/how-it-works">How It Works</Link><Link to="/about">About Us</Link><Link to="/help#help-faqs">Help</Link><Link to="/categories">Browse Categories</Link><a href="#accessibility-controls">Accessibility</a>
          <details className="footer-image-credits">
            <summary>Image attributions</summary>
            <ul>
              {imageCredits.map((credit) => (
                <li key={credit.name}>
                  <a href={credit.href} target="_blank" rel="noreferrer">{credit.name}</a>
                  {' '}by {credit.artist} · {credit.license}
                </li>
              ))}
            </ul>
          </details>
        </nav>
        <nav className="footer-link-column" aria-label="Support">
          <strong>Support</strong>
          <Link to="/help#contact-us">Contact Us</Link>
        </nav>
        <div className="footer-social">
          <strong>Follow NLETA:</strong>
          <div>
            <a href={nletaContactDetails.socialLinks[0].href} aria-label="NLETA on Instagram" target="_blank" rel="noreferrer"><FaInstagram /></a>
            <a href={nletaContactDetails.socialLinks[1].href} aria-label="NLETA on Facebook" target="_blank" rel="noreferrer"><FaFacebookF /></a>
            <a href={nletaContactDetails.socialLinks[2].href} aria-label="NLETA on LinkedIn" target="_blank" rel="noreferrer"><FaLinkedinIn /></a>
            <a href={nletaContactDetails.socialLinks[3].href} aria-label="NLETA main portal" target="_blank" rel="noreferrer"><FaGlobe /></a>
          </div>
        </div>
        <small className="footer-copyright">© {new Date().getFullYear()} NLETA e-Tender. All Rights Reserved.</small>
      </div>
    </footer>
  );
}
