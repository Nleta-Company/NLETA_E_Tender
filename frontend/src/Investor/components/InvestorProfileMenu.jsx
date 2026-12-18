import { useEffect, useRef, useState } from 'react';
import { FiLogOut } from 'react-icons/fi';
import { Link } from 'react-router-dom';
import { getApiErrorMessage } from '../../shared/auth/authApi';
import { useAuth } from '../../shared/auth/AuthContext';
import { usePortalPreferences } from '../../shared/preferences/PortalPreferencesContext';
import { investorGet } from '../services/investorApi';
import InvestorProfileAvatar from './InvestorProfileAvatar';
import {
  investorNavigationHindi,
  investorNavigationSections,
} from '../config/investorNavigation';

const menuText = {
  en: { profile: 'Profile', logout: 'Log out', signOutError: 'Could not sign out.' },
  hi: { profile: 'प्रोफ़ाइल', logout: 'लॉग आउट', signOutError: 'लॉग आउट नहीं हो सका।' },
};

export default function InvestorProfileMenu() {
  const { user, signOut } = useAuth();
  const { language } = usePortalPreferences();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [profile, setProfile] = useState(null);
  const containerRef = useRef(null);
  const name = user?.fullName || 'Investor';
  const text = menuText[language];
  const translate = (label) => language === 'hi' ? investorNavigationHindi[label] || label : label;

  useEffect(() => {
    let active = true;
    function updateProfile(event) {
      if (active && event.detail) setProfile(event.detail);
    }

    window.addEventListener('investor-profile-updated', updateProfile);
    investorGet('/investor/profile/')
      .then((savedProfile) => {
        if (active) setProfile(savedProfile);
      })
      .catch((profileError) => {
        if (active) {
          console.error('Could not load Investor profile for the header avatar.', profileError);
        }
      });
    return () => {
      active = false;
      window.removeEventListener('investor-profile-updated', updateProfile);
    };
  }, []);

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
    <div className="header-profile investor-profile-control" ref={containerRef}>
      <button
        className="investor-profile-menu-trigger"
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-label={text.profile}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-controls="investor-profile-menu"
        title={text.profile}
      >
        <InvestorProfileAvatar profile={profile} name={name} className="investor-user-avatar" />
      </button>
      {open && (
        <div className="profile-menu investor-profile-menu" role="menu" id="investor-profile-menu">
          <nav className="profile-menu-sections" aria-label={text.profile}>
            {investorNavigationSections.map(({ key, label, route, icon: Icon }) => (
              <Link
                key={key}
                role="menuitem"
                to={route}
                state={{ investorSection: key }}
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
