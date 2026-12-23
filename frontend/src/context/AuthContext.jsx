import { createContext, useContext, useEffect, useState } from 'react';
import { api, setCsrfToken } from '../services/api.js';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  async function refreshSession() {
    setLoading(true);
    try {
      const result = await api.get('/api/auth/session');
      setCsrfToken(result.csrf_token);
      setUser(result.authenticated ? result.user : null);
      return result.authenticated ? result.user : null;
    } catch (error) {
      setUser(null);
      setCsrfToken('');
      throw error;
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    refreshSession().catch(() => setUser(null));
    const verifyOnRestore = (event) => {
      if (event.persisted) {
        setUser(null);
        refreshSession().catch(() => setUser(null));
      }
    };
    const verifyAfterUnauthorized = () => {
      setUser(null);
      setCsrfToken('');
      setLoading(false);
    };
    window.addEventListener('pageshow', verifyOnRestore);
    window.addEventListener('attendance:unauthorized', verifyAfterUnauthorized);
    return () => {
      window.removeEventListener('pageshow', verifyOnRestore);
      window.removeEventListener('attendance:unauthorized', verifyAfterUnauthorized);
    };
  }, []);

  async function login(username, password) {
    const result = await api.post('/api/auth/login', { username, password });
    setCsrfToken(result.csrf_token);
    setUser(result.user);
    return result.user;
  }

  async function logout() {
    try {
      await api.post('/api/auth/logout', {});
    } finally {
      setUser(null);
      setCsrfToken('');
    }
  }

  return (
    <AuthContext.Provider value={{ user, loading, login, logout, refreshSession }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error('useAuth must be used within AuthProvider.');
  return context;
}