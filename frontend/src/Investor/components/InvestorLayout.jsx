import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  FiBell, FiExternalLink, FiGlobe, FiHome, FiMenu, FiMoon, FiSun, FiX,
} from 'react-icons/fi';
import { investorGet } from '../services/investorApi';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import InvestorProfileMenu from './InvestorProfileMenu';
import {
  getInvestorSectionForPath,
  investorNavigationHindi,
  investorNavigationSections,
} from '../config/investorNavigation';
import nletaLogo from '../../main-website/assets/logo.png';
import '../styles/investor.css';

const tenderPageTitles = {
  apply: 'Tender Application',
  document: 'Tender Document',
  'registration-payment': 'Registration Payment',
  boq: 'Bill of Quantities',
};

export default function InvestorLayout() {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();
  const { pathname, state } = location;
  const { language, theme, setLanguage, setTheme } = usePortalPreferences();
  const tenderRoute = pathname.match(/^\/investor\/tenders\/\d+(?:\/([^/]+))?\/?$/);
  const contextualNavigation = tenderRoute && (
    state?.returnTo === '/investor/applications'
    || state?.parentReturnTo === '/investor/applications'
  ) ? '/investor/applications' : null;
  const tenderPageTitle = tenderRoute
    ? tenderPageTitles[tenderRoute[1]] || 'Tender Details'
    : null;
  const navigationItems = investorNavigationSections.flatMap((section) => section.items);
  const pageTitle = tenderPageTitle
    || navigationItems.find((item) => item.end ? pathname === item.to : pathname.startsWith(item.to))?.label
    || 'Investor Portal';
  const [unreadCount, setUnreadCount] = useState(null);
  const activeSection = getInvestorSectionForPath(pathname, state);
  const [selectedSection, setSelectedSection] = useState(
    () => state?.investorSection || activeSection,
  );
  const translate = (label) => language === 'hi' ? investorNavigationHindi[label] || label : label;

  useEffect(() => {
    const requestedSection = state?.investorSection;
    const hasRequestedSection = investorNavigationSections.some((section) => section.key === requestedSection);
    setSelectedSection(hasRequestedSection ? requestedSection : activeSection);
  }, [activeSection, state?.investorSection]);

  useEffect(() => {
    let active = true;
    function loadUnreadCount() {
      investorGet('/investor/notifications/unread-count/')
        .then((data) => { if (active) setUnreadCount(data.unread_count || 0); })
        .catch(() => { if (active) setUnreadCount(null); });
    }
    loadUnreadCount();
    const intervalId = window.setInterval(loadUnreadCount, 60000);
    window.addEventListener('investor-notifications-updated', loadUnreadCount);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener('investor-notifications-updated', loadUnreadCount);
    };
  }, []);
  return (
    <div className={`investor-shell ${collapsed ? 'investor-shell--collapsed' : ''}`}>
      <aside className={`investor-sidebar ${open ? 'investor-sidebar--open' : ''}`}>
        <div className="investor-brand">
          <img src={nletaLogo} alt="NLETA" />
          <div><strong>NLETA e-Tender</strong><span>Investor Workspace</span></div>
          <button type="button" className="investor-sidebar-close" onClick={() => setOpen(false)} aria-label="Close navigation"><FiX /></button>
        </div>
        <NavLink to="/" onClick={() => setOpen(false)} className="investor-nav-link" title={collapsed ? 'Main Website' : undefined}>
          <FiExternalLink aria-hidden="true" />
          <span>Main Website</span>
        </NavLink>
        <nav className="investor-nav" aria-label="Investor navigation">
          {investorNavigationSections
            .filter((section) => section.key === selectedSection)
            .map((section) => {
              const SectionIcon = section.icon;
              return (
                <div className="investor-nav-section" key={section.key}>
                  <div className="investor-nav-section-heading" title={collapsed ? translate(section.label) : undefined}>
                    <SectionIcon aria-hidden="true" />
                    <span>{translate(section.label)}</span>
                  </div>
                  <div className="investor-nav-section-items">
                    {section.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.end}
                          onClick={() => setOpen(false)}
                          className={({ isActive }) => `investor-nav-link ${isActive || contextualNavigation === item.to ? 'active' : ''}`}
                          title={collapsed ? translate(item.label) : undefined}
                        >
                          <Icon aria-hidden="true" />
                          <span>{translate(item.label)}</span>
                        </NavLink>
                      );
                    })}
                  </div>
                </div>
              );
            })}
        </nav>
      </aside>
      {open && <button type="button" className="investor-sidebar-backdrop" aria-label="Close navigation" onClick={() => setOpen(false)} />}
      <div className="investor-workarea">
        <header className="investor-header">
          <button type="button" className="investor-menu-button" onClick={() => setOpen(true)} aria-label="Open navigation"><FiMenu /></button>
          <button type="button" className="investor-collapse-button" onClick={() => setCollapsed((value) => !value)} aria-label="Collapse sidebar"><FiMenu /></button>
          <div className="investor-header-context"><span>Investor / Tender Applicant Workspace</span><strong>{pageTitle}</strong></div>
          <div className="investor-header-actions">
            <label className="investor-language-picker" title={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
              <FiGlobe aria-hidden="true" />
              <span className="visually-hidden">{language === 'hi' ? 'भाषा बदलें' : 'Change language'}</span>
              <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
              </select>
            </label>
            <button
              type="button"
              className="investor-header-icon-button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              aria-label={language === 'hi'
                ? (theme === 'dark' ? 'लाइट मोड चालू करें' : 'डार्क मोड चालू करें')
                : (theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode')}
              title={language === 'hi'
                ? (theme === 'dark' ? 'लाइट मोड चालू करें' : 'डार्क मोड चालू करें')
                : (theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode')}
              aria-pressed={theme === 'dark'}
            >
              {theme === 'dark' ? <FiSun /> : <FiMoon />}
            </button>
            <NavLink to="/" className="investor-header-icon-button" aria-label="Open main website" title="Main website"><FiHome /></NavLink>
            <NavLink to="/investor/notifications" className="investor-notification-button" aria-label={unreadCount === null ? 'Notification count unavailable' : `${unreadCount} unread notifications`}><FiBell />{unreadCount > 0 && <span>{unreadCount > 99 ? '99+' : unreadCount}</span>}</NavLink>
            <InvestorProfileMenu />
          </div>
        </header>
        <main className="investor-main" key={pathname}><Outlet /></main>
      </div>
    </div>
  );
}
