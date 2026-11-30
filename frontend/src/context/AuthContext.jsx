/**
 * MIRA Frontend - Authentication Context
 * Manages user authentication state, profile, and JWT token persistence.
 */
import { createContext, useContext, useState, useEffect } from 'react';
import { api, getStoredToken, setStoredToken } from '../services/api';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(getStoredToken());
  const [loading, setLoading] = useState(true);
  const [configuredProviders, setConfiguredProviders] = useState([]);

  // Fetch current user details on boot if token exists
  useEffect(() => {
    async function loadUser() {
      const stored = getStoredToken();
      if (!stored) {
        setUser(null);
        setLoading(false);
        return;
      }

      try {
        const userData = await api.getMe();
        setUser(userData);
        // Also load configured AI providers to know if user needs onboarding
        try {
          const configs = await api.getSavedAIConfigs();
          setConfiguredProviders(configs || []);
        } catch {
          setConfiguredProviders([]);
        }
      } catch (err) {
        console.warn('Session expired or invalid token:', err);
        setStoredToken(null);
        setToken(null);
        setUser(null);
      } finally {
        setLoading(false);
      }
    }

    loadUser();
  }, []);

  const login = async (usernameOrEmail, password) => {
    const res = await api.login(usernameOrEmail, password);
    setStoredToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);

    // Refresh provider list
    try {
      const configs = await api.getSavedAIConfigs();
      setConfiguredProviders(configs || []);
    } catch {
      setConfiguredProviders([]);
    }

    return res.user;
  };

  const register = async (userData) => {
    const res = await api.register(userData);
    setStoredToken(res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    setConfiguredProviders([]);
    return res.user;
  };

  const logout = () => {
    setStoredToken(null);
    setToken(null);
    setUser(null);
    setConfiguredProviders([]);
  };

  const refreshUser = async () => {
    try {
      const userData = await api.getMe();
      setUser(userData);
      const configs = await api.getSavedAIConfigs();
      setConfiguredProviders(configs || []);
      return userData;
    } catch (err) {
      console.error('Failed to refresh user:', err);
      return null;
    }
  };

  const hasConfiguredAI = configuredProviders.length > 0;

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isAuthenticated: !!user,
        loading,
        configuredProviders,
        hasConfiguredAI,
        login,
        register,
        logout,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth must be used within an AuthProvider');
  }
  return context;
}
