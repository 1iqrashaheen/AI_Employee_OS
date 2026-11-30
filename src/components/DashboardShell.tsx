
'use client';

import { useState, type ReactNode } from 'react';

import Sidebar from './Sidebar';
import { useAuth } from './AuthProvider';

type DashboardShellProps = {
  children: ReactNode;
  title?: string;
  subtitle?: string;
};

export default function DashboardShell({
  children,
  title = 'Overview',
  subtitle = "Here's what's happening in your workspace.",
}: DashboardShellProps) {
  const [open, setOpen] = useState(false);

  const { user, company, signOut } = useAuth();

  const fullName = user?.full_name || 'User';
  const firstLetter = fullName.trim().charAt(0).toUpperCase() || 'U';

  const closeSidebar = () => {
    setOpen(false);
  };

  return (
    <div className="app-shell">
      {/* Sidebar */}
      <div className={open ? 'sidebar-wrap open' : 'sidebar-wrap'}>
        <Sidebar />
      </div>

      {/* Mobile navigation overlay */}
      {open && (
        <button
          type="button"
          className="mobile-scrim"
          onClick={closeSidebar}
          aria-label="Close navigation"
        />
      )}

      {/* Main content */}
      <main className="main-area">
        <header className="topbar">
          <button
            type="button"
            className="menu-toggle"
            onClick={() => setOpen((previous) => !previous)}
            aria-label={open ? 'Close navigation' : 'Open navigation'}
            aria-expanded={open}
          >
            ☰
          </button>

          <div className="breadcrumb">
            Workspace <span>/</span> <b>{title}</b>
          </div>

          <div className="top-actions">
            <span className="status-dot" />

            <span className="online-text">
              All systems operational
            </span>

            <button
              type="button"
              className="icon-button"
              title="Notifications"
              aria-label="Notifications"
            >
              ♧<i />
            </button>

            <div
              className="top-avatar"
              title={`${fullName}${company?.name ? ` · ${company.name}` : ''}`}
              aria-label={`Logged in as ${fullName}`}
            >
              {firstLetter}
            </div>

            <button
              type="button"
              className="icon-button"
              title="Sign out"
              aria-label="Sign out"
              onClick={() => void signOut()}
            >
              ↪
            </button>
          </div>
        </header>

        <div className="page-content">
          <div className="page-heading">
            <div>
              <div className="eyebrow">YOUR WORKSPACE</div>

              <h1>{title}</h1>

              <p>{subtitle}</p>
            </div>

            <div className="date-chip">
              ◷ &nbsp; Workspace overview
            </div>
          </div>

          {children}

          <footer className="footer">
            © 2026 Workpilot AI · Built for better work
            <span>Made to work smarter ✦</span>
          </footer>
        </div>
      </main>
    </div>
  );
}
