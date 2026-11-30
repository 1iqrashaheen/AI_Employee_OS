
'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';

import { useAuth } from './AuthProvider';

const items = [
  ['Overview', '/dashboard', '⌂'],
  ['AI Assistant', '/dashboard/assistant', '✧'],
  ['CRM & Customers', '/dashboard/crm', '◉'],
  ['Email Assistant', '/dashboard/email', '✉'],
  ['WhatsApp', '/dashboard/whatsapp', '◌'],
  ['Tasks', '/dashboard/tasks', '☷'],
  ['Invoices', '/dashboard/invoices', '▤'],
  ['Quotations', '/dashboard/quotations', '▧'],
  ['Meetings', '/dashboard/meetings', '◷'],
  ['Documents', '/dashboard/documents', '▣'],
  ['Reports', '/dashboard/reports', '▥'],
  ['Automation', '/dashboard/automation', '⟳'],
] as const;

export default function Sidebar() {
  const path = usePathname();

  const { company, user, signOut } = useAuth();

  const companyName = company?.name || 'Workspace';
  const fullName = user?.full_name || 'User';

  const companyInitial = companyName
    .trim()
    .charAt(0)
    .toUpperCase() || 'W';

  const profileInitials =
    fullName
      .trim()
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join('') || 'U';

  function isActive(href: string) {
    if (href === '/dashboard') {
      return path === '/dashboard';
    }

    return path === href || path.startsWith(`${href}/`);
  }

  return (
    <aside className="sidebar">
      {/* Brand */}
      <Link href="/dashboard" className="brand">
        <span className="brand-mark">✦</span>

        <span>
          work<span className="brand-light">pilot</span>
          <small>AI EMPLOYEE OS</small>
        </span>
      </Link>

      {/* Company workspace */}
      <div className="workspace">
        <div className="workspace-avatar">
          {companyInitial}
        </div>

        <div>
          <b>{companyName}</b>
          <small>Business workspace</small>
        </div>

        <span className="chevron">⌄</span>
      </div>

      {/* Navigation */}
      <div className="nav-label">WORKSPACE</div>

      <nav className="nav-list" aria-label="Workspace navigation">
        {items.map(([label, href, icon]) => {
          const active = isActive(href);

          return (
            <Link
              key={href}
              href={href}
              className={`nav-link ${active ? 'active' : ''}`}
              aria-current={active ? 'page' : undefined}
            >
              <span className="nav-icon">{icon}</span>

              {label}

              {label === 'AI Assistant' && (
                <span className="new-pill">AI</span>
              )}
            </Link>
          );
        })}
      </nav>

      {/* Bottom section */}
      <div className="sidebar-bottom">
        <div className="help-card">
          <span>✦</span>

          <b>Need a hand?</b>

          <p>
            Your AI workspace is ready to help you get things done.
          </p>
        </div>

        {/* Logged-in user */}
        <div className="profile-row">
          <div className="profile-avatar">
            {profileInitials}
          </div>

          <div className="profile-meta">
            <b>{fullName}</b>
            <small>{user?.role || 'Member'}</small>
          </div>

          <button
            type="button"
            className="logout-icon"
            title="Sign out"
            aria-label="Sign out"
            onClick={() => void signOut()}
          >
            ↗
          </button>
        </div>
      </div>
    </aside>
  );
}
