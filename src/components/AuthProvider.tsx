
'use client';

import {
  createContext,
  useCallback,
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

  const setIdentity = useCallback(
    (currentUser: User | null, currentCompany: Company | null) => {
      setUser(currentUser);
      setCompany(currentCompany);
    },
    [],
  );

  const signOut = useCallback(async () => {
    try {
      await logout();
    } catch (error) {
      console.error('Logout error:', error);
    } finally {
      clearSession();
      setIdentity(null, null);
      window.location.href = '/login';
    }
  }, [setIdentity]);

  useEffect(() => {
    let isMounted = true;

    async function restoreSession() {
      try {
        const sessionValid = await initializeSession();

        if (!sessionValid) {
          clearSession();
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
    }

    void restoreSession();

    return () => {
      isMounted = false;
    };
  }, [setIdentity]);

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

export function useAuth() {
  return useContext(AuthContext);
}
