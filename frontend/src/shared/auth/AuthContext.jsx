import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
} from 'react';
import {
  getApiErrorMessage,
  getCurrentUser,
  loginRequest,
  logoutRequest,
} from './authApi';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [isLoading, setIsLoading] = useState(true);
  const [sessionError, setSessionError] = useState('');

  useEffect(() => {
    let active = true;

    getCurrentUser()
      .then(({ user: currentUser }) => {
        if (active) setUser(currentUser);
      })
      .catch((error) => {
        if (!active) return;
        if (error.response?.status === 401) {
          setUser(null);
          return;
        }
        setSessionError(getApiErrorMessage(error));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const signIn = useCallback(async (credentials) => {
    const { user: authenticatedUser } = await loginRequest(credentials);
    setUser(authenticatedUser);
    setSessionError('');
    return authenticatedUser;
  }, []);

  const acceptAuthenticatedUser = useCallback((authenticatedUser) => {
    setUser(authenticatedUser);
    setSessionError('');
  }, []);

  const signOut = useCallback(async () => {
    await logoutRequest();
    setUser(null);
  }, []);

  const value = useMemo(() => ({
    user,
    isLoading,
    sessionError,
    signIn,
    signOut,
    acceptAuthenticatedUser,
  }), [user, isLoading, sessionError, signIn, signOut, acceptAuthenticatedUser]);

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used inside AuthProvider.');
  }
  return context;
}
