import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation } from 'react-router-dom';
import {
  FiBell,
  FiExternalLink,
  FiGlobe,
  FiHome,
  FiMenu,
  FiMoon,
  FiSun,
  FiX,
} from 'react-icons/fi';
import { useAuth } from '../../shared/auth/AuthContext';
import { organisationGet } from '../../shared/auth/organisationApi';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import {
  getOrganisationSectionForPath,
  organisationNavigationHindi,
  organisationNavigationSections,
} from '../../shared/config/organisationNavigation';
import OrganisationProfileMenu from '../../shared/components/OrganisationProfileMenu';
import nletaLogo from '../../main-website/assets/logo.png';
import '../styles/organisation.css';

export default function OrganisationLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const location = useLocation();
  const { user } = useAuth();
  const { language, theme, setLanguage, setTheme } = usePortalPreferences();
  const [profileName, setProfileName] = useState('');
  const [unreadCount, setUnreadCount] = useState(null);
  const activeSection = getOrganisationSectionForPath(location.pathname);
  const [selectedSection, setSelectedSection] = useState(
    () => location.state?.organisationSection || activeSection,
  );
  const translate = (label) => language === 'hi' ? organisationNavigationHindi[label] || label : label;

  useEffect(() => {
    const requestedSection = location.state?.organisationSection;
    const hasRequestedSection = organisationNavigationSections.some((section) => section.key === requestedSection);
    setSelectedSection(hasRequestedSection ? requestedSection : activeSection);
  }, [activeSection, location.state?.organisationSection]);

  useEffect(() => {
    let active = true;
    function updateFromProfile(event) {
      if (event.detail?.organisation_name && active) {
        setProfileName(event.detail.organisation_name);
      }
    }

    window.addEventListener('organisation-profile-updated', updateFromProfile);
    organisationGet('/organisation/profile/')
      .then((profile) => {
        if (active && profile.organisation_name) setProfileName(profile.organisation_name);
      })
      .catch((error) => {
        console.error('Could not load Organisation name for workspace header.', error);
      });

    return () => {
      active = false;
      window.removeEventListener('organisation-profile-updated', updateFromProfile);
    };
  }, []);

  useEffect(() => {
    let active = true;
    const refreshUnreadCount = () => {
      organisationGet('/organisation/notifications/unread-count/')
        .then((result) => {
          if (active) setUnreadCount(result.unread_count);
        })
        .catch((error) => {
          if (active) setUnreadCount(null);
          console.error('Could not load Organisation unread notification count.', error);
        });
    };

    refreshUnreadCount();
    const intervalId = window.setInterval(refreshUnreadCount, 30000);
    window.addEventListener('organisation-notifications-updated', refreshUnreadCount);
    return () => {
      active = false;
      window.clearInterval(intervalId);
      window.removeEventListener('organisation-notifications-updated', refreshUnreadCount);
    };
  }, []);

  const organisationName = profileName || user?.fullName || 'Organisation';
  const notificationLabel = unreadCount === null
    ? 'Notifications (unread count unavailable)'
    : `Notifications${unreadCount ? `, ${unreadCount} unread` : ', none unread'}`;

  return (
    <div className={`organisation-shell ${collapsed ? 'organisation-shell--collapsed' : ''}`}>
      <aside className={`organisation-sidebar ${sidebarOpen ? 'organisation-sidebar--open' : ''}`}>
        <div className="organisation-brand">
          <img src={nletaLogo} alt="NLETA" />
          <div>
            <strong>NLETA e-Tender</strong>
            <span>Organisation Workspace</span>
          </div>
          <button type="button" className="organisation-sidebar-close" onClick={() => setSidebarOpen(false)} aria-label="Close menu">
            <FiX />
          </button>
        </div>
        <NavLink
          to="/"
          onClick={() => setSidebarOpen(false)}
          className="organisation-nav-link"
          title={collapsed ? 'Main Website' : undefined}
        >
          <FiExternalLink aria-hidden="true" />
          <span>Main Website</span>
        </NavLink>
        <nav className="organisation-nav" aria-label="Organisation workspace navigation">
          {organisationNavigationSections
            .filter((section) => section.key === selectedSection)
            .map((section) => {
              const SectionIcon = section.icon;
              return (
                <div className="organisation-nav-section" key={section.key}>
                  <div className="organisation-nav-section-heading" title={collapsed ? translate(section.label) : undefined}>
                    <SectionIcon aria-hidden="true" />
                    <span>{translate(section.label)}</span>
                  </div>
                  <div className="organisation-nav-section-items">
                    {section.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.end}
                          onClick={() => setSidebarOpen(false)}
                          className={({ isActive }) => `organisation-nav-link ${isActive ? 'active' : ''}`}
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

      {sidebarOpen && <button className="organisation-sidebar-backdrop" type="button" aria-label="Close navigation" onClick={() => setSidebarOpen(false)} />}

      <div className="organisation-workarea">
        <header className="organisation-header">
          <button type="button" className="organisation-menu-button" onClick={() => setSidebarOpen(true)} aria-label="Open navigation">
            <FiMenu />
          </button>
          <button
            type="button"
            className="organisation-collapse-button"
            onClick={() => setCollapsed((value) => !value)}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          >
            <FiMenu />
          </button>
          <div className="organisation-header-context">
            <span>{language === 'hi' ? 'संगठन कार्यक्षेत्र' : 'Organisation Workspace'}</span>
            <strong>{organisationName}</strong>
          </div>
          <div className="organisation-header-actions">
            <label className="organisation-language-picker" title={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
              <FiGlobe aria-hidden="true" />
              <span className="visually-hidden">{language === 'hi' ? 'भाषा बदलें' : 'Change language'}</span>
              <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
              </select>
            </label>
            <button
              type="button"
              className="organisation-icon-button"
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
            <NavLink
              to="/"
              className="organisation-icon-button organisation-home-button"
              aria-label={language === 'hi' ? 'मुख्य वेबसाइट खोलें' : 'Open main website'}
              title={language === 'hi' ? 'मुख्य वेबसाइट खोलें' : 'Main website'}
            >
              <FiHome />
            </NavLink>
            <NavLink
              to="/organisation/notifications"
              className="organisation-icon-button"
              aria-label={language === 'hi' ? 'सूचनाएँ' : notificationLabel}
              title={language === 'hi' ? 'सूचनाएँ' : notificationLabel}
            >
              <FiBell />
              {unreadCount > 0 && <span aria-hidden="true">{unreadCount > 99 ? '99+' : unreadCount}</span>}
            </NavLink>
            <OrganisationProfileMenu workspace />
          </div>
        </header>
        <main className="organisation-main" key={location.pathname}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}
