import { useEffect, useState } from 'react';
import { FaBullhorn, FaGavel, FaTrophy } from 'react-icons/fa';
import { Link, useLocation } from 'react-router-dom';
import { getTenders } from '../../shared/utils/tenderService';
import resultsBanner from '../assets/4_result_update.png';

export default function TenderResultsPage() {
  const { hash } = useLocation();
  const [results, setResults] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (hash === '#latest-notices') {
      document.getElementById('latest-notices')?.scrollIntoView({ block: 'start' });
    }
  }, [hash]);

  useEffect(() => {
    let active = true;
    getTenders({ status: 'awarded' })
      .then((data) => {
        if (active) setResults(data.results || []);
      })
      .catch(() => {
        if (active) setResults([]);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, []);

  return (
    <section className="results-notices-section" aria-label="Tender results and latest notices">
      <div className="results-notices-layout">
        <header className="results-page-banner" style={{ backgroundImage: `url(${resultsBanner})` }}>
          <FaGavel className="results-page-banner-icon" aria-hidden="true" />
          <span className="results-page-banner-divider" aria-hidden="true" />
          <div className="results-page-banner-content">
            <h1>Tender Results &amp; Updates</h1>
            <p>Explore awarded lift and escalator projects and the latest procurement decisions.</p>
          </div>
        </header>

        <section className="results-panel" aria-labelledby="tender-results-title">
          <div className="results-panel-heading">
            <h2 id="tender-results-title"><FaTrophy aria-hidden="true" /> Tender Results</h2>
          </div>
          <div className="results-table-scroll">
            <table className="results-table" id="tender-results-table">
              <thead>
                <tr>
                  <th scope="col">Tender ID <img className="arrow-icon" src="/upand%20down-arrow.png" alt="" aria-hidden="true" /></th>
                  <th scope="col">Title</th>
                  <th scope="col">Organization</th>
                  <th scope="col">Awarded On</th>
                </tr>
              </thead>
              <tbody>
                {loading && (
                  <tr><td className="results-empty-cell" colSpan="4">Loading tender results...</td></tr>
                )}
                {!loading && !results.length && (
                  <tr><td className="results-empty-cell" colSpan="4">No tender results are currently published.</td></tr>
                )}
                {!loading && results.map((tender) => (
                  <tr key={tender.id}>
                    <td><Link to={`/tenders/${tender.id}`}>{tender.tenderNo}</Link></td>
                    <td>{tender.title}</td>
                    <td>{tender.organization}</td>
                    <td>{tender.updated_at ? tender.updated_at.slice(0, 10) : 'Awarded'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        <aside className="notices-panel" aria-labelledby="latest-notices-title" id="latest-notices">
          <div className="results-panel-heading">
            <h2 id="latest-notices-title"><FaBullhorn aria-hidden="true" /> Latest Notices</h2>
          </div>
          <ul className="latest-notices-list" id="latest-notices-list">
            <li className="latest-notice-empty" role="status">
              <FaBullhorn aria-hidden="true" />
              <div>
                <strong>No notices yet</strong>
                <p>New procurement notices will appear here when published.</p>
              </div>
            </li>
          </ul>
        </aside>
      </div>
    </section>
  );
}
