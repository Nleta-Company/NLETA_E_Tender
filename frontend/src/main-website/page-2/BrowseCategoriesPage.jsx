import { useEffect, useRef, useState } from 'react';
import { FaBuilding, FaCogs, FaShieldAlt, FaTools, FaSyncAlt, FaUsers } from 'react-icons/fa';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import pageTwoBanner from '../assets/1_2ndpage.png';
import escalatorImage from '../assets/categories/escalator.jpg';
import liftAmcImage from '../assets/categories/lift-amc.jpg';
import liftInstallationImage from '../assets/categories/lift-installation.jpg';
import modernizationImage from '../assets/categories/modernization.jpg';
import safetyAuditImage from '../assets/categories/safety-audit.jpg';
import sparePartsImage from '../assets/categories/spare-parts.jpg';
import TenderCard from '../components/TenderCard';
import { getTenders } from '../../shared/utils/tenderService';

const categories = [
  {
    slug: 'lift-installation',
    title: 'Lift Installation',
    description: 'New & advanced lift solutions',
    image: liftInstallationImage,
    imageAlt: 'Workers installing an elevator framework',
    icon: FaBuilding,
  },
  {
    slug: 'lift-amc',
    title: 'Lift AMC',
    description: 'Annual Maintenance Contracts',
    image: liftAmcImage,
    imageAlt: 'Elevator motor and drive equipment',
    icon: FaTools,
  },
  {
    slug: 'escalator',
    title: 'Escalator',
    description: 'Installation & Maintenance',
    image: escalatorImage,
    imageAlt: 'Escalator at a railway station',
    icon: FaUsers,
  },
  {
    slug: 'modernization',
    title: 'Modernization',
    description: 'Upgrade for better performance',
    image: modernizationImage,
    imageAlt: 'Modern elevator interior and destination controls',
    icon: FaSyncAlt,
  },
  {
    slug: 'safety-audit',
    title: 'Safety Audit',
    description: 'Ensure compliance and safety',
    image: safetyAuditImage,
    imageAlt: 'Decorative elevator lobby',
    icon: FaShieldAlt,
  },
  {
    slug: 'spare-parts',
    title: 'Spare Parts',
    description: 'Genuine parts & components',
    image: sparePartsImage,
    imageAlt: 'Elevator control panel and components',
    icon: FaCogs,
  },
];

export default function BrowseCategoriesPage() {
  const { categorySlug } = useParams();
  const [searchParams] = useSearchParams();
  const categoryIdentifier = categorySlug || searchParams.get('category') || '';
  const currentCategory = categories.find(({ slug, title }) => (
    slug === categoryIdentifier || title.toLowerCase() === categoryIdentifier.toLowerCase()
  ));
  const isCategoryPage = Boolean(categoryIdentifier);
  const selectedCategory = currentCategory?.title || '';
  const searchQuery = searchParams.get('search') || '';
  const tenderTypeQuery = searchParams.get('tender_type') || '';
  const locationQuery = searchParams.get('location') || '';
  const statusQuery = searchParams.get('status') || '';
  const [tenders, setTenders] = useState([]);
  const [nextPage, setNextPage] = useState(null);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState('');
  const [showAllTenders, setShowAllTenders] = useState(false);
  const selectedCategoryRef = useRef(selectedCategory);
  selectedCategoryRef.current = selectedCategory;

  useEffect(() => {
    if (isCategoryPage) setShowAllTenders(false);
  }, [categoryIdentifier, isCategoryPage]);
  useEffect(() => {
    if (!isCategoryPage && (searchQuery || tenderTypeQuery || locationQuery || statusQuery)) {
      setShowAllTenders(true);
    }
  }, [isCategoryPage, searchQuery, tenderTypeQuery, locationQuery, statusQuery]);

  useEffect(() => {
    let active = true;
    if (!isCategoryPage && !showAllTenders) {
      setTenders([]);
      setNextPage(null);
      setError('');
      setLoading(false);
      return () => { active = false; };
    }
    if (isCategoryPage && !currentCategory) {
      setTenders([]);
      setNextPage(null);
      setError('This tender category is not available.');
      setLoading(false);
      return () => { active = false; };
    }
    setLoading(true);
    setError('');
    setTenders([]);
    setLoadingMore(false);
    getTenders({
      category: isCategoryPage ? selectedCategory : '',
      search: searchQuery,
      tenderType: tenderTypeQuery,
      location: locationQuery,
      status: statusQuery,
      page: 1,
    })
      .then((data) => {
        if (!active) return;
        setTenders(data.results);
        setNextPage(data.next ? 2 : null);
      })
      .catch(() => {
        if (active) setError('Unable to load published tenders. Please try again later.');
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [categoryIdentifier, currentCategory, isCategoryPage, selectedCategory, showAllTenders, searchQuery, tenderTypeQuery, locationQuery, statusQuery]);

  useEffect(() => {
    if (!isCategoryPage && showAllTenders) {
      document.getElementById('published-tenders')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, [isCategoryPage, showAllTenders]);

  async function loadMoreTenders() {
    if (!nextPage || loadingMore) return;
    const category = selectedCategory;
    setLoadingMore(true);
    setError('');
    try {
      const data = await getTenders({
        category,
        search: searchQuery,
        tenderType: tenderTypeQuery,
        location: locationQuery,
        status: statusQuery,
        page: nextPage,
      });
      if (category !== selectedCategoryRef.current) return;
      setTenders((current) => [...current, ...data.results]);
      setNextPage(data.next ? nextPage + 1 : null);
    } catch {
      if (category === selectedCategoryRef.current) {
        setError('Unable to load more tenders. Please try again.');
      }
    } finally {
      if (category === selectedCategoryRef.current) {
        setLoadingMore(false);
      }
    }
  }

  return (
    <section className={`browse-categories${isCategoryPage ? ' category-results-page' : ''}`}>
      {isCategoryPage ? (
        <header className="category-results-banner">
          <div className="category-results-banner-inner">
            <Link className="category-back-link" to="/categories">← Browse all categories</Link>
            {currentCategory ? (
              <div className="category-results-hero">
                <div>
                  <h1>{currentCategory.title} Tenders</h1>
                  <p>{currentCategory.description}</p>
                </div>
                <img src={currentCategory.image} alt={currentCategory.imageAlt} />
              </div>
            ) : (
              <h1>Category not found</h1>
            )}
          </div>
        </header>
      ) : (
        <header className="category-banner" style={{ backgroundImage: `url(${pageTwoBanner})` }}>
          <div className="category-banner-inner">
            <h2 id="browse-categories-title">Browse Tenders by Category</h2>
            <p>Find the right opportunities for your expertise</p>
          </div>
        </header>
      )}

      <div className="category-content">
        {!isCategoryPage && (
          <>
            <div className="category-grid" id="browse-categories-grid">
              {categories.map(({ slug, title, description, image, imageAlt, icon: Icon }) => (
                <Link
                  className="category-card"
                  to={`/categories/${slug}`}
                  key={title}
                >
                  <img src={image} alt={imageAlt} loading="lazy" />
                  <div className="category-card-info">
                    <Icon className="category-icon" aria-hidden="true" />
                    <div className="category-copy">
                      <h3>{title}</h3>
                      <p>{description}</p>
                    </div>
                    <span className="category-arrow" aria-hidden="true"><img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" /></span>
                  </div>
                </Link>
              ))}
            </div>
            <button
              className="category-explore"
              type="button"
              onClick={() => setShowAllTenders(true)}
            >
              View All Published Tenders <img className="arrow-icon arrow-icon--light" src="/right-arrow.png" alt="" />
            </button>
          </>
        )}

        {isCategoryPage && currentCategory && (
          <section className="category-tenders" id="published-tenders" aria-live="polite">
            <div className="category-tenders-heading">
              <div>
                <h2>{selectedCategory} Tenders</h2>
              </div>
            </div>
            {loading && <div className="state-box">Loading published tenders...</div>}
            {error && <div className="state-box error" role="alert">{error}</div>}
            {!loading && !error && tenders.length === 0 && (
              <div className="state-box">No published tenders found in {selectedCategory}.</div>
            )}
            {!loading && tenders.map((tender) => <TenderCard key={tender.id} tender={tender} />)}
            {!loading && nextPage && (
              <button className="more-tenders-button" type="button" onClick={loadMoreTenders} disabled={loadingMore}>
                {loadingMore ? 'Loading…' : 'Load more tenders'}
              </button>
            )}
          </section>
        )}

        {isCategoryPage && !currentCategory && (
          <div className="state-box error" role="alert">{error || 'This tender category is not available.'}</div>
        )}

        {!isCategoryPage && showAllTenders && (
          <section className="category-tenders" id="published-tenders" aria-live="polite">
            <div className="category-tenders-heading">
              <div>
                <h2>Published Tenders</h2>
              </div>
            </div>
            {loading && <div className="state-box">Loading published tenders...</div>}
            {error && <div className="state-box error" role="alert">{error}</div>}
            {!loading && !error && tenders.length === 0 && (
              <div className="state-box">No published tenders found.</div>
            )}
            {!loading && tenders.map((tender) => <TenderCard key={tender.id} tender={tender} />)}
            {!loading && nextPage && (
              <button className="more-tenders-button" type="button" onClick={loadMoreTenders} disabled={loadingMore}>
                {loadingMore ? 'Loading…' : 'Load more tenders'}
              </button>
            )}
          </section>
        )}

      </div>
    </section>
  );
}
