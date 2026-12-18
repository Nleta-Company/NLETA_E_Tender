import { createContext, useContext, useEffect, useMemo, useState } from 'react';

const PortalPreferencesContext = createContext(null);

function readStoredValue(key, fallback) {
  const value = window.localStorage.getItem(key);
  return value === null ? fallback : value;
}

export function PortalPreferencesProvider({ children }) {
  const [theme, setTheme] = useState(() => readStoredValue('nleta-theme', 'light') === 'dark' ? 'dark' : 'light');
  const [language, setLanguage] = useState(() => readStoredValue('nleta-language', 'en') === 'hi' ? 'hi' : 'en');
  const [fontScale, setFontScale] = useState(() => {
    const storedScale = Number(readStoredValue('nleta-font-scale', '1'));
    return Number.isFinite(storedScale) ? Math.min(1.3, Math.max(0.8, storedScale)) : 1;
  });

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.lang = language;
    document.documentElement.style.setProperty('--portal-zoom', String(fontScale));
    document.documentElement.style.setProperty('--portal-layout-width', `${100 / fontScale}%`);
    window.localStorage.setItem('nleta-theme', theme);
    window.localStorage.setItem('nleta-language', language);
    window.localStorage.setItem('nleta-font-scale', String(fontScale));
  }, [theme, language, fontScale]);

  const value = useMemo(() => ({
    theme,
    language,
    fontScale,
    setTheme,
    setLanguage,
    increaseFontScale: () => setFontScale((current) => Math.min(1.3, Number((current + 0.1).toFixed(1)))),
    resetFontScale: () => setFontScale(1),
    decreaseFontScale: () => setFontScale((current) => Math.max(0.8, Number((current - 0.1).toFixed(1)))),
  }), [theme, language, fontScale]);

  return (
    <PortalPreferencesContext.Provider value={value}>
      {children}
    </PortalPreferencesContext.Provider>
  );
}

export function usePortalPreferences() {
  const context = useContext(PortalPreferencesContext);
  if (!context) {
    throw new Error('usePortalPreferences must be used inside PortalPreferencesProvider.');
  }
  return context;
}
