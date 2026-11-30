
'use client';

import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

import {
  clearSession,
  fetchMe,
  initializeSession,
  logout,
  type User,
  type Company,
} from '@/lib/api';

type AuthContextValue = {
  user: User | null;
  company: Company | null;
  loading: boolean;
  setIdentity: (user: User | null, company: Company | null) => void;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthContextValue>({
  user: null,
  company: null,
  loading: true,
  setIdentity: () => {},
  signOut: async () => {},
});

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [company, setCompany] = useState<Company | null>(null);
  const [loading, setLoading] = useState(true);

  const setIdentity = (
    currentUser: User | null,
    currentCompany: Company | null,
  ) => {
    setUser(currentUser);
    setCompany(currentCompany);
  };

  const signOut = async () => {
    try {
      await logout();
    } catch (error) {
      console.error('Logout error:', error);
      clearSession();
    } finally {
      setIdentity(null, null);
      window.location.href = '/login';
    }
  };

  useEffect(() => {
    let isMounted = true;

    const restoreSession = async () => {
      try {
        const sessionValid = await initializeSession();

        if (!sessionValid) {
          clearSession();

          if (isMounted) {
            setIdentity(null, null);
          }

          return;
        }

        const me = await fetchMe();

        if (isMounted) {
          setIdentity(me.user, me.company);
        }
      } catch (error) {
        console.error('Session restoration failed:', error);

        clearSession();

        if (isMounted) {
          setIdentity(null, null);
        }
      } finally {
        if (isMounted) {
          setLoading(false);
        }
      }
    };

    void restoreSession();

    return () => {
      isMounted = false;
    };
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        company,
        loading,
        setIdentity,
        signOut,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export const useAuth = () => useContext(AuthContext);
