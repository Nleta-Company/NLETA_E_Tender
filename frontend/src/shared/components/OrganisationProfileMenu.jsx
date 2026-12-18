import { useEffect, useRef, useState } from 'react';
import { FiLogOut } from 'react-icons/fi';
import { Link } from 'react-router-dom';
import { getApiErrorMessage } from '../auth/authApi';
import { organisationDownload, organisationGet } from '../auth/organisationApi';
import { useAuth } from '../auth/AuthContext';
import { usePortalPreferences } from '../preferences/PortalPreferencesContext';
import ProfileAvatar from './ProfileAvatar';
import {
  organisationNavigationHindi,
  organisationNavigationSections,
} from '../config/organisationNavigation';

const menuText = {
  en: { profile: 'Profile', logout: 'Log out', signOutError: 'Could not sign out.' },
  hi: { profile: 'प्रोफ़ाइल', logout: 'लॉग आउट', signOutError: 'लॉग आउट नहीं हो सका।' },
};

export default function OrganisationProfileMenu({ workspace = false }) {
  const { user, signOut } = useAuth();
  const { language } = usePortalPreferences();
  const [open, setOpen] = useState(false);
  const [error, setError] = useState('');
  const [profile, setProfile] = useState(null);
  const containerRef = useRef(null);
  const text = menuText[language];
  const profileName = profile?.organisation_name?.trim() || user?.fullName?.trim();
  const initial = profileName?.charAt(0).toUpperCase() || user?.initial || user?.email?.charAt(0).toUpperCase() || 'O';

  useEffect(() => {
    let active = true;
    function updateProfile(event) {
      if (active && event.detail) setProfile(event.detail);
    }

    window.addEventListener('organisation-profile-updated', updateProfile);
    organisationGet('/organisation/profile/')
      .then((savedProfile) => {
        if (active) setProfile(savedProfile);
      })
      .catch((profileError) => {
        if (active) console.error('Could not load Organisation profile image for the account menu.', profileError);
      });

    return () => {
      active = false;
      window.removeEventListener('organisation-profile-updated', updateProfile);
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
    <div
      className={`header-profile organisation-profile-control${workspace ? ' organisation-profile-control--workspace' : ''}`}
      ref={containerRef}
    >
      <button
        className={workspace ? 'organisation-user-avatar' : 'profile-avatar'}
        type="button"
        onClick={() => setOpen((current) => !current)}
        aria-label={text.profile}
        aria-expanded={open}
        aria-haspopup="menu"
        aria-controls="organisation-profile-menu"
        title={text.profile}
      >
        <ProfileAvatar
          imageKey={profile?.logo_url || ''}
          imageVersion={profile?.updated_at || ''}
          loadImage={organisationDownload}
          name={profileName || 'Organisation'}
          className="organisation-profile-menu-avatar"
          fallback={initial}
        />
      </button>
      {open && (
        <div className="profile-menu profile-menu--organisation" role="menu" id="organisation-profile-menu">
          <nav className="profile-menu-sections" aria-label={text.profile}>
            {organisationNavigationSections.map(({ key, label, route, icon: Icon }) => {
              const translatedLabel = language === 'hi' ? organisationNavigationHindi[label] : label;
              return (
                <Link
                  key={key}
                  role="menuitem"
                  to={route}
                  state={{ organisationSection: key }}
                  title={translatedLabel}
                  onClick={() => setOpen(false)}
                >
                  <Icon aria-hidden="true" />
                  <span>{translatedLabel}</span>
                </Link>
              );
            })}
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
