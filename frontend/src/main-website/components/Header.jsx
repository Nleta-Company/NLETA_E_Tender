import { useEffect, useRef, useState } from 'react';
import {
  FiGlobe,
  FiLogOut,
  FiMenu,
  FiMoon,
  FiSearch,
  FiSun,
  FiX,
} from 'react-icons/fi';
import { FaHome } from 'react-icons/fa';
import { NavLink, Link, useLocation, useNavigate } from 'react-router-dom';
import nletaLogo from '../assets/logo.png';
import { getApiErrorMessage } from '../../shared/auth/authApi';
import { useAuth } from '../../shared/auth/AuthContext';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import OrganisationProfileMenu from '../../shared/components/OrganisationProfileMenu';
import InvestorProfileMenu from '../../Investor/components/InvestorProfileMenu';
import AdminProfileMenu from '../../admin/components/AdminProfileMenu';

const headerText = {
  en: {
    government: 'Government of India',
    ministry: 'Ministry of Housing & Urban Affairs',
    skip: 'Skip to main content',
    home: 'Home',
    tenders: 'Tenders',
    howItWorks: 'How It Works',
    results: 'Results',
    notices: 'Notices',
    about: 'About Us',
    help: 'Help',
    search: 'Search tenders',
    login: 'Login',
    register: 'Register',
    language: 'Change language',
    darkMode: 'Switch to dark mode',
    lightMode: 'Switch to light mode',
    increaseText: 'Increase text size',
    resetText: 'Reset text size',
    decreaseText: 'Decrease text size',
    profile: 'Profile',
    logout: 'Log out',
  },
  hi: {
    government: 'भारत सरकार',
    ministry: 'आवासन और शहरी कार्य मंत्रालय',
    skip: 'मुख्य सामग्री पर जाएँ',
    home: 'होम',
    tenders: 'निविदाएँ',
    howItWorks: 'कैसे काम करता है',
    results: 'परिणाम',
    notices: 'सूचनाएँ',
    about: 'हमारे बारे में',
    help: 'सहायता',
    search: 'निविदाएँ खोजें',
    login: 'लॉग इन',
    register: 'पंजीकरण',
    language: 'भाषा बदलें',
    darkMode: 'डार्क मोड चालू करें',
    lightMode: 'लाइट मोड चालू करें',
    increaseText: 'अक्षर बड़े करें',
    resetText: 'अक्षर सामान्य करें',
    decreaseText: 'अक्षर छोटे करें',
    profile: 'प्रोफ़ाइल',
    logout: 'लॉग आउट',
  },
};

export default function Header() {
  const [open, setOpen] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [profileError, setProfileError] = useState('');
  const profileMenuRef = useRef(null);
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const { user, isLoading, signOut } = useAuth();
  const {
    theme,
    language,
    setTheme,
    setLanguage,
    increaseFontScale,
    resetFontScale,
    decreaseFontScale,
  } = usePortalPreferences();
  const text = headerText[language];

  useEffect(() => {
    if (!profileOpen) return undefined;
    function closeProfileMenu(event) {
      if (!profileMenuRef.current?.contains(event.target)) setProfileOpen(false);
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') setProfileOpen(false);
    }
    document.addEventListener('pointerdown', closeProfileMenu);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('pointerdown', closeProfileMenu);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [profileOpen]);

  async function handleSignOut() {
    setProfileError('');
    try {
      await signOut();
      setProfileOpen(false);
    } catch (error) {
      setProfileError(getApiErrorMessage(error));
    }
  }

  function openSearch() {
    const focusSearch = () => window.setTimeout(() => {
      document.getElementById('tender-search-input')?.focus();
    }, 100);
    if (pathname === '/') {
      document.getElementById('tender-search-input')?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      focusSearch();
    } else {
      navigate('/');
      focusSearch();
    }
  }

  return (
    <>
      <div className="gov-strip">
        <div className="shell gov-strip-inner">
          <div className="gov-title">
            <span>{text.government}</span>
            <b>|</b>
            <span>{text.ministry}</span>
          </div>
          <div className="access-links" id="accessibility-controls">
            <a href="#main-content">{text.skip}</a>
            <b aria-hidden="true">|</b>
            <button type="button" onClick={increaseFontScale} title={text.increaseText} aria-label={text.increaseText}>A+</button>
            <button type="button" onClick={resetFontScale} title={text.resetText} aria-label={text.resetText}>A</button>
            <button type="button" onClick={decreaseFontScale} title={text.decreaseText} aria-label={text.decreaseText}>A-</button>
            <b aria-hidden="true">|</b>
            <button
              className="theme-toggle"
              type="button"
              onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}
              title={theme === 'dark' ? text.lightMode : text.darkMode}
              aria-label={theme === 'dark' ? text.lightMode : text.darkMode}
            >
              {theme === 'dark' ? <FiSun aria-hidden="true" /> : <FiMoon aria-hidden="true" />}
            </button>
            <FiGlobe aria-hidden="true" />
            <label className="language-picker">
              <span className="visually-hidden">{text.language}</span>
              <select value={language} onChange={(event) => setLanguage(event.target.value)} title={text.language} aria-label={text.language}>
                <option value="en">English</option>
                <option value="hi">हिन्दी</option>
              </select>
              <img className="down-arrow" src="/angle-arrow-down.png" alt="" aria-hidden="true" />
            </label>
          </div>
        </div>
      </div>
      <header className="portal-header">
        <div className="shell header-inner">
          <Link className="brand" to="/">
            <img src={nletaLogo} alt="NLETA logo" />
            <span><strong>NLETA e-Tender</strong><small>National Lift Escalator Testing Agency</small></span>
          </Link>
          <button
            className="menu-toggle"
            onClick={() => setOpen(!open)}
            aria-label="Toggle navigation"
            aria-expanded={open}
            aria-controls="primary-navigation"
          >
            {open ? <FiX /> : <FiMenu />}
          </button>
          <nav className={open ? 'main-nav open' : 'main-nav'} id="primary-navigation">
            <NavLink to="/" className={({ isActive }) => isActive ? 'nav-item active' : 'nav-item'} onClick={() => setOpen(false)}>
              <FaHome /> <span>{text.home}</span>
            </NavLink>
            <Link className={pathname === '/categories' ? 'nav-item active' : 'nav-item'} to="/categories" onClick={() => setOpen(false)}>{text.tenders} <img className="down-arrow" src="/angle-arrow-down.png" alt="" aria-hidden="true" /></Link>
            <Link className={pathname === '/how-it-works' ? 'nav-item active' : 'nav-item'} to="/how-it-works" onClick={() => setOpen(false)}>{text.howItWorks}</Link>
            <Link className={pathname === '/results' ? 'nav-item active' : 'nav-item'} to="/results" onClick={() => setOpen(false)}>{text.results}</Link>
            <Link className="nav-item" to="/results#latest-notices" onClick={() => setOpen(false)}>{text.notices}</Link>
            <Link className={pathname === '/about' ? 'nav-item active' : 'nav-item'} to="/about" onClick={() => setOpen(false)}>{text.about}</Link>
            <Link className={pathname === '/help' ? 'nav-item active' : 'nav-item'} to="/help#help-faqs" onClick={() => setOpen(false)}>{text.help} <img className="down-arrow" src="/angle-arrow-down.png" alt="" aria-hidden="true" /></Link>
          </nav>
          <div className="header-actions">
            <button className="search-button" type="button" aria-label={text.search} title={text.search} onClick={openSearch}><FiSearch /></button>
            {isLoading ? (
              <span className="header-auth-loading" aria-label="Checking sign-in status" />
            ) : user ? (
              user.role === 'organisation' ? (
                <OrganisationProfileMenu />
              ) : user.role === 'investor' ? (
                <InvestorProfileMenu />
              ) : user.role === 'admin' ? (
                <AdminProfileMenu />
              ) : (
                <div className="header-profile" ref={profileMenuRef}>
                  <button
                    className="profile-avatar"
                    type="button"
                    onClick={() => setProfileOpen((current) => !current)}
                    aria-label={`Open ${user.fullName}'s profile menu`}
                    aria-expanded={profileOpen}
                    aria-haspopup="menu"
                    aria-controls="profile-menu"
                    title={text.profile}
                  >
                    {user.initial || user.fullName?.trim().charAt(0).toUpperCase() || user.email.charAt(0).toUpperCase()}
                  </button>
                  {profileOpen && (
                    <div className="profile-menu" role="menu" id="profile-menu">
                      <div className="profile-menu-identity">
                        <strong>{user.fullName}</strong>
                        <span>{user.email}</span>
                        <small>{user.roleLabel}</small>
                      </div>
                      {profileError && <p role="alert">{profileError}</p>}
                      <button className="profile-menu-logout" type="button" role="menuitem" onClick={handleSignOut}>
                        <FiLogOut aria-hidden="true" /> {text.logout}
                      </button>
                    </div>
                  )}
                </div>
              )
            ) : (
              <>
                <Link className="login-button" to="/login">{text.login}</Link>
                <Link className="register-button" to="/register">{text.register}</Link>
              </>
            )}
          </div>
        </div>
      </header>
    </>
  );
}
