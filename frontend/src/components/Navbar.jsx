/**
 * MIRA Frontend - Main Navigation Bar
 */
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Sparkles, Settings, LogOut, User, MessageSquare } from 'lucide-react';

export default function Navbar() {
  const { user, isAuthenticated, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate('/login');
  };

  return (
    <header className="navbar">
      <div className="navbar-container">
        {/* Brand Logo */}
        <Link to="/" className="navbar-brand">
          <div className="brand-icon">
            <Sparkles size={20} className="sparkle-svg" />
          </div>
          <div className="brand-text">
            <span className="brand-name">MIRA</span>
            <span className="brand-tag">AI Voice Assistant</span>
          </div>
        </Link>

        {/* Center Multilingual Badge */}
        <div className="navbar-lang-badge">
          <span className="lang-pill">English</span>
          <span className="lang-dot">•</span>
          <span className="lang-pill">हिन्दी</span>
          <span className="lang-dot">•</span>
          <span className="lang-pill">తెలుగు</span>
        </div>

        {/* Right Navigation / User Actions */}
        <nav className="navbar-actions">
          {isAuthenticated ? (
            <div className="nav-user-menu">
              <Link to="/dashboard" className="nav-link">
                <MessageSquare size={17} />
                <span>Assistant</span>
              </Link>
              <Link to="/settings" className="nav-link">
                <Settings size={17} />
                <span>Settings</span>
              </Link>
              <div className="user-profile-badge">
                <User size={15} />
                <span className="user-name">{user?.username}</span>
              </div>
              <button onClick={handleLogout} className="btn-logout" title="Sign out">
                <LogOut size={16} />
              </button>
            </div>
          ) : (
            <div className="nav-guest-actions">
              <Link to="/login" className="btn-secondary">
                Sign In
              </Link>
              <Link to="/signup" className="btn-primary">
                Get Started
              </Link>
            </div>
          )}
        </nav>
      </div>
    </header>
  );
}
