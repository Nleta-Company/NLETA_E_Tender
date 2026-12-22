import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { FaLink, FaGavel, FaChartLine, FaQuestionCircle, FaUserTie, FaBolt } from 'react-icons/fa';
import { FiAlertCircle, FiFileText, FiRefreshCw, FiHelpCircle, FiPhone } from 'react-icons/fi';
import Hero from '../components/Hero';
import FilterBar from '../components/FilterBar';
import TenderCard from '../components/TenderCard';
import { getTenders } from '../../shared/utils/tenderService';
import { nletaContactDetails } from '../../shared/config/contactDetails';
import promoBanner from '../assets/promo-banner.jpg';

const EMPTY_FILTERS = { tenderType: '', status: '', category: '', search: '' };

export default function HomePage() {
  const [tenders, setTenders] = useState([]);
  const [loadStatus, setLoadStatus] = useState('loading');
  const [nextPage, setNextPage] = useState(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [refreshError, setRefreshError] = useState('');
  const [filters, setFilters] = useState(EMPTY_FILTERS);
  const [retryVersion, setRetryVersion] = useState(0);
  const requestId = useRef(0);

  useEffect(() => {
    let active = true;
    requestId.current += 1;
    setLoadStatus('loading');
    setLoadingMore(false);
    const refreshTenders = async () => {
      try {
        const data = await getTenders({
          page: 1,
          search: filters.search,
          tenderType: filters.tenderType,
          status: filters.status,
          category: filters.category,
        });
        if (!active) return;
        setTenders(data.results);
        setNextPage(data.next ? 2 : null);
        setRefreshError('');
        setLoadStatus('ready');
      } catch {
        if (active) {
          setRefreshError('Unable to refresh published tenders. Showing the last loaded results.');
          setLoadStatus((current) => current === 'loading' ? 'error' : current);
        }
      }
    };
    refreshTenders();
    const refreshTimer = window.setInterval(refreshTenders, 30000);
    return () => {
      active = false;
      window.clearInterval(refreshTimer);
    };
  }, [filters, retryVersion]);

  async function loadMoreTenders() {
    if (!nextPage || loadingMore) return;
    const activeRequestId = requestId.current;
    setLoadingMore(true);
    setRefreshError('');
    try {
      const data = await getTenders({
        page: nextPage,
        search: filters.search,
        tenderType: filters.tenderType,
        status: filters.status,
        category: filters.category,
      });
      if (activeRequestId !== requestId.current) return;
      setTenders((current) => [...current, ...data.results]);
      setNextPage(data.next ? nextPage + 1 : null);
    } catch {
      if (activeRequestId === requestId.current) {
        setRefreshError('Unable to load more matching tenders. Please try again.');
      }
    } finally {
      if (activeRequestId === requestId.current) setLoadingMore(false);
    }
  }

  const hasActiveFilters = Object.values(filters).some(Boolean);

  return (
    <div className="home-page-content">
      <Hero />
      <FilterBar filters={filters} onFiltersChange={setFilters} />
      <div className="shell content-grid">
        <aside className="left-column">
          <section className="panel quick-links">
            <h2><FaLink /> Quick Links</h2>
            <div className="panel-body">
              <Link to="/categories"><FiFileText /> New Tenders</Link>
              <Link to="/results#latest-notices"><FiRefreshCw /> Updates</Link>
              <Link to="/results"><FaChartLine /> Results</Link>
              <Link to="/help#help-faqs"><FiHelpCircle /> FAQs</Link>
              <a href="#helpdesk"><FaUserTie /> Helpdesk</a>
              <Link to="/help#contact-us"><FiPhone /> Contact Us</Link>
            </div>
          </section>
          <section className="panel latest-updates">
            <h2>
              <FaGavel /> Latest Updates
              <Link to="/results#latest-notices">View All <img className="arrow-icon" src="/right-arrow.png" alt="" aria-hidden="true" /></Link>
            </h2>
            <div className="panel-body update-feed-space" aria-live="polite">
              <p className="update-feed-empty"><FiFileText aria-hidden="true" /> No notices have been published yet.</p>
            </div>
          </section>
        </aside>

        <section className="active-tenders" id="active-tenders">
          <div className="section-heading">
            <div>
              <h2><FaGavel /> {hasActiveFilters ? 'Tender Search Results' : 'Latest Published Tenders'}</h2>
            </div>
          </div>
          {refreshError && loadStatus === 'ready' && <div className="state-box error" role="status">{refreshError}</div>}
          {loadStatus === 'loading' && <div className="state-box">Loading tenders...</div>}
          {loadStatus === 'error' && (
            <div className="tender-load-error" role="status" aria-live="polite">
              <div className="tender-load-error__illustration" aria-hidden="true">
                <FiFileText />
                <FiAlertCircle />
              </div>
              <div className="tender-load-error__content">
                <h3>Oops! We couldn't load tenders.</h3>
                <p>Please check your connection and try again, or refresh the page.</p>
                <button type="button" onClick={() => setRetryVersion((version) => version + 1)}>
                  <FiRefreshCw aria-hidden="true" /> Try again
                </button>
              </div>
            </div>
          )}
          {loadStatus === 'ready' && !tenders.length && (
            <div className="state-box">
              {hasActiveFilters ? 'No tenders match these filters. Try changing your search.' : 'No active tenders found.'}
            </div>
          )}
          {loadStatus === 'ready' && tenders.map((tender) => <TenderCard key={tender.id} tender={tender} />)}
          {loadStatus === 'ready' && nextPage && (
            <button className="more-tenders-link" type="button" onClick={loadMoreTenders} disabled={loadingMore}>
              {loadingMore ? 'Loading tenders...' : 'Load more tenders'}
            </button>
          )}
        </section>

        <aside className="right-column" id="whats-new">
          <section className="panel whats-new">
            <h2>
              <FaBolt /> What's New
              <Link to="/results">View All <img className="arrow-icon" src="/right-arrow.png" alt="" aria-hidden="true" /></Link>
            </h2>
            <div className="panel-body update-feed-space" aria-live="polite" />
          </section>
          <Link className="promo-card" to="/about" style={{ backgroundImage: `url(${promoBanner})` }}>
            <div><strong>Building a<br />Smarter &amp; Safer<br />Infrastructure</strong><small>Together for a Better Tomorrow</small></div>
          </Link>
          <section className="helpdesk" id="helpdesk">
            <FaQuestionCircle />
            <div>
              <strong>Contact NLETA</strong>
              <div className="helpdesk-contact-list">
                {nletaContactDetails.phoneNumbers.map((phone) => <a href={phone.href} key={phone.href}>{phone.display}</a>)}
              </div>
              <div className="helpdesk-contact-list">
                {nletaContactDetails.emails.map((email) => <a href={email.href} key={email.href}>{email.display}</a>)}
              </div>
              <span>{nletaContactDetails.address}</span>
            </div>
          </section>
        </aside>
      </div>
    </div>
  );
}
