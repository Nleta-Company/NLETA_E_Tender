import { useEffect, useRef, useState } from 'react';
import { FiLogOut } from 'react-icons/fi';
import { Link } from 'react-router-dom';
import { getApiErrorMessage } from '../../shared/auth/authApi';
import { useAuth } from '../../shared/auth/AuthContext';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import {
  adminNavigationHindi,
  adminNavigationSections,
} from '../config/adminNavigation';

const menuText = {
  en: { adminMenu: 'Administrator menu', logout: 'Log out', signOutError: 'Could not sign out.' },
  hi: { adminMenu: 'प्रशासक मेनू', logout: 'लॉग आउट', signOutError: 'लॉग आउट नहीं हो सका।' },
};

export default function AdminProfileMenu({ workspace = false }) {
  const { user, signOut } = useAuth();
  const { language } = usePortalPreferences();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const containerRef = useRef(null);
  const text = menuText[language];
  const name = user?.fullName || 'NLETA Administrator';
  const initial = name.trim().charAt(0).toUpperCase() || 'N';
  const translate = (label) => language === 'hi' ? adminNavigationHindi[label] || label : label;

  useEffect(() => {
    if (!open) return undefined;
    function closeOutside(event) {
      if (!containerRef.current?.contains(event.target)) setOpen(false);
    }
    function closeOnEscape(event) {
      if (event.key === 'Escape') setOpen(false);
    }
    document.addEventListener('pointerdown', closeOutside);
    document.addEventListener('keydown', closeOnEscape);
    return () => {
      document.removeEventListener('pointerdown', closeOutside);
      document.removeEventListener('keydown', closeOnEscape);
    };
  }, [open]);

  async function handleSignOut() {
    setError('');
    try {
      await signOut();
      setOpen(false);
    } catch (signOutError) {
      setError(getApiErrorMessage(signOutError) || text.signOutError);
    }
  }

  return (
    <div className="header-profile admin-profile-control" ref={containerRef}>
      <button
        className={workspace ? 'admin-profile-avatar' : 'profile-avatar'}
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-label={text.adminMenu}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-controls="admin-profile-menu"
        title={name}
      >
        {initial}
      </button>
      {open && (
        <div className="profile-menu admin-profile-menu" role="menu" id="admin-profile-menu">
          <nav className="profile-menu-sections" aria-label={text.adminMenu}>
            {adminNavigationSections.map(({ key, label, route, icon: Icon }) => (
              <Link
                key={key}
                role="menuitem"
                to={route}
                state={{ adminSection: key }}
                title={translate(label)}
                onClick={() => setOpen(false)}
              >
                <Icon aria-hidden="true" />
                <span>{translate(label)}</span>
              </Link>
            ))}
          </nav>
          {error && <p role="alert">{error}</p>}
          <button className="profile-menu-logout" type="button" role="menuitem" onClick={handleSignOut}>
            <FiLogOut aria-hidden="true" /> {text.logout}
          </button>
        </div>
      )}
    </div>
  );
}
