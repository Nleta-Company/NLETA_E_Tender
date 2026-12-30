import { useEffect, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  FiBell,
  FiExternalLink,
  FiGlobe,
  FiHome,
  FiMenu,
  FiMoon,
  FiSearch,
  FiSun,
  FiX,
} from 'react-icons/fi';
import { useAuth } from '../../shared/auth/AuthContext';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import { adminGet, adminPost } from '../services/adminApi';
import AdminProfileMenu from './AdminProfileMenu';
import {
  adminNavigationHindi,
  adminNavigationSections,
  getAdminSectionForPath,
} from '../config/adminNavigation';
import nletaLogo from '../../main-website/assets/logo.png';
import '../styles/admin.css';

export default function AdminLayout() {
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [notificationOpen, setNotificationOpen] = useState(false);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notificationError, setNotificationError] = useState('');
  const { pathname, search: locationSearch, state } = useLocation();
  const [globalSearch, setGlobalSearch] = useState(() => new URLSearchParams(locationSearch).get('search') || '');
  const navigate = useNavigate();
  const { user } = useAuth();
  const { language, theme, setLanguage, setTheme } = usePortalPreferences();
  const adminName = user?.fullName || 'NLETA Administrator';
  const activeSection = getAdminSectionForPath(pathname, state);
  const navigationItems = adminNavigationSections.flatMap((section) => section.items);
  const [selectedSection, setSelectedSection] = useState(
    () => state?.adminSection || activeSection,
  );
  const translate = (label) => language === 'hi' ? adminNavigationHindi[label] || label : label;

  useEffect(() => {
    const querySearch = new URLSearchParams(locationSearch).get('search') || '';
    setGlobalSearch(querySearch);
  }, [locationSearch]);

  function handleGlobalSearch(event) {
    event.preventDefault();
    const trimmed = globalSearch.trim();
    const searchablePaths = [
      '/admin/organisations',
      '/admin/investors',
      '/admin/tenders',
      '/admin/amendments',
      '/admin/complaints',
      '/admin/audit-logs',
    ];
    const targetPath = searchablePaths.some((prefix) => pathname.startsWith(prefix))
      ? pathname
      : '/admin/tenders';
    const nextParams = new URLSearchParams();
    if (trimmed) nextParams.set('search', trimmed);
    navigate(`${targetPath}${nextParams.toString() ? `?${nextParams.toString()}` : ''}`);
  }

  useEffect(() => {
    const requestedSection = state?.adminSection;
    const hasRequestedSection = adminNavigationSections.some((section) => section.key === requestedSection);
    setSelectedSection(hasRequestedSection ? requestedSection : activeSection);
  }, [activeSection, state?.adminSection]);

  useEffect(() => {
    const querySearch = new URLSearchParams(locationSearch).get('search') || '';
    setGlobalSearch(querySearch);
  }, [locationSearch]);

  function handleGlobalSearch(event) {
    event.preventDefault();
    const trimmed = globalSearch.trim();
    const searchablePaths = [
      '/admin/organisations',
      '/admin/investors',
      '/admin/tenders',
      '/admin/amendments',
      '/admin/complaints',
      '/admin/audit-logs',
    ];
    const targetPath = searchablePaths.some((prefix) => pathname.startsWith(prefix))
      ? pathname
      : '/admin/tenders';
    const nextParams = new URLSearchParams();
    if (trimmed) nextParams.set('search', trimmed);
    navigate(`${targetPath}${nextParams.toString() ? `?${nextParams.toString()}` : ''}`);
  }

  useEffect(() => {
    let active = true;
    const refresh = () => adminGet('/admin/notifications/')
      .then((data) => {
        if (!active) return;
        setNotifications(data.results || []);
        setUnreadCount(data.unread_count || 0);
        setNotificationError('');
      })
      .catch((error) => {
        if (active) setNotificationError(error.response?.data?.detail || 'Could not load notifications.');
      });
    refresh();
    const timer = window.setInterval(refresh, 60000);
    return () => { active = false; window.clearInterval(timer); };
  }, []);

  async function openNotification(notification) {
    try {
      await adminPost(`/admin/notifications/${notification.id}/read/`, {});
      setNotifications((current) => current.map((item) => item.id === notification.id ? { ...item, is_read: true } : item));
      setUnreadCount((current) => Math.max(0, current - (notification.is_read ? 0 : 1)));
    } catch (error) {
      setNotificationError(error.response?.data?.detail || 'Could not mark notification as read.');
    }
    setNotificationOpen(false);
    navigate(notification.url);
  }

  return (
    <div className={`admin-shell ${collapsed ? 'admin-shell--collapsed' : ''}`}>
      <aside className={`admin-sidebar ${open ? 'admin-sidebar--open' : ''}`}>
        <div className="admin-brand">
          <img src={nletaLogo} alt="NLETA" />
          <div><strong>NLETA e-Tender</strong><span>Administration</span></div>
          <button type="button" className="admin-sidebar-close" onClick={() => setOpen(false)} aria-label="Close navigation"><FiX /></button>
        </div>
        <div className="admin-sidebar-title">NLETA ADMINISTRATION</div>
        <NavLink
          to="/"
          onClick={() => setOpen(false)}
          className="admin-nav-link"
          title={collapsed ? 'Main Website' : undefined}
        >
          <FiExternalLink aria-hidden="true" />
          <span className="admin-nav-label">Main Website</span>
        </NavLink>
        <nav className="admin-nav" aria-label="Admin navigation">
          {adminNavigationSections
            .filter((section) => section.key === selectedSection)
            .map((section) => {
              const SectionIcon = section.icon;
              return (
                <div className="admin-nav-section" key={section.key}>
                  <div className="admin-nav-section-heading" title={collapsed ? translate(section.label) : undefined}>
                    <SectionIcon aria-hidden="true" />
                    <span>{translate(section.label)}</span>
                  </div>
                  <div className="admin-nav-section-items">
                    {section.items.map((item) => {
                      const Icon = item.icon;
                      return (
                        <NavLink
                          key={item.to}
                          to={item.to}
                          end={item.end}
                          onClick={() => setOpen(false)}
                          className={({ isActive }) => `admin-nav-link ${isActive ? 'active' : ''}`}
                          title={collapsed ? translate(item.label) : undefined}
                        >
                          <Icon aria-hidden="true" />
                          <span className="admin-nav-label">{translate(item.label)}</span>
                        </NavLink>
                      );
                    })}
                  </div>
                </div>
              );
            })}
        </nav>
      </aside>
      {open && <button type="button" className="admin-sidebar-backdrop" aria-label="Close navigation" onClick={() => setOpen(false)} />}
      <div className="admin-workarea">
        <header className="admin-header">
          <button type="button" className="admin-menu-button" onClick={() => setOpen(true)} aria-label="Open navigation"><FiMenu /></button>
          <button type="button" className="admin-collapse-button" onClick={() => setCollapsed((value) => !value)} aria-label="Collapse sidebar"><FiMenu /></button>
          <div className="admin-page-context">
            <span>{language === 'hi' ? 'प्रशासन कार्यक्षेत्र' : 'Admin Workspace'}</span>
            <strong>{adminName}</strong>
          </div>
          <form className="admin-header-search" onSubmit={handleGlobalSearch} role="search">
            <FiSearch aria-hidden="true" />
            <input
              aria-label="Global search"
              placeholder="Search records"
              value={globalSearch}
              onChange={(event) => setGlobalSearch(event.target.value)}
            />
          </form>
          <div className="admin-header-actions">
            <label className="admin-language-picker" title={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
              <FiGlobe aria-hidden="true" />
              <span className="visually-hidden">{language === 'hi' ? 'भाषा बदलें' : 'Change language'}</span>
              <select value={language} onChange={(event) => setLanguage(event.target.value)} aria-label={language === 'hi' ? 'भाषा बदलें' : 'Change language'}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
              </select>
            </label>
            <button
              type="button"
              className="admin-header-icon-button"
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
            <NavLink to="/" className="admin-header-icon-button" aria-label="Open main website" title="Main website"><FiHome /></NavLink>
            <div className="admin-notification-wrap">
              <button type="button" className="admin-notification-button" aria-label="Notifications" aria-expanded={notificationOpen} onClick={() => setNotificationOpen((value) => !value)}>
                <FiBell />{unreadCount > 0 && <span>{unreadCount > 99 ? '99+' : unreadCount}</span>}
              </button>
              {notificationOpen && (
                <div className="admin-notification-menu">
                  <strong>Tender review requests</strong>
                  {notificationError && <p className="admin-notification-error" role="alert">{notificationError}</p>}
                  {notifications.length ? notifications.map((notification) => (
                  <button
                    type="button"
                    className={notification.is_read ? '' : 'unread'}
                    key={notification.id}
                    aria-label={`Open ${notification.title}`}
                    onClick={() => openNotification(notification)}
                  >
                    <b>{notification.title}</b>
                    <span>{notification.message}</span>
                    <small>{notification.created_at?.replace('T', ' ').slice(0, 16)} · Open request</small>
                  </button>
                  )) : <p>No tender review notifications.</p>}
                  <NavLink to="/admin/tenders" onClick={() => setNotificationOpen(false)}>Manage All Tenders</NavLink>
                </div>
              )}
            </div>
            <AdminProfileMenu workspace />
          </div>
        </header>
        <main className="admin-main" key={pathname}><Outlet /></main>
      </div>
    </div>
  );
}
