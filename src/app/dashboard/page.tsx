
'use client';

import { useEffect, useState } from 'react';
import Link from 'next/link';

import DashboardShell from '@/components/DashboardShell';
import {
  apiRequest,
  type ApiEnvelope,
} from '@/lib/api';
import { useAuth } from '@/components/AuthProvider';

type BackendHealth = {
  status: string;
  database: string;
};

type HealthStatus = 'checking' | 'healthy' | 'offline';

const modules = [
  {
    name: 'AI Assistant',
    desc: 'Your day-to-day work companion',
    href: '/dashboard/assistant',
    icon: '✧',
    tone: 'violet',
  },
  {
    name: 'Customer CRM',
    desc: 'Keep every relationship in view',
    href: '/dashboard/crm',
    icon: '◉',
    tone: 'blue',
  },
  {
    name: 'Email Assistant',
    desc: 'Draft, summarize and prioritize',
    href: '/dashboard/email',
    icon: '✉',
    tone: 'orange',
  },
  {
    name: 'Task Manager',
    desc: 'Turn plans into progress',
    href: '/dashboard/tasks',
    icon: '☷',
    tone: 'green',
  },
];

export default function DashboardPage() {
  const { user, company } = useAuth();

  const [health, setHealth] = useState<HealthStatus>('checking');

  useEffect(() => {
    let isMounted = true;

    async function checkBackend() {
      try {
        const response = await apiRequest<
          ApiEnvelope<BackendHealth>
        >('/health', {}, false);

        if (isMounted) {
          setHealth(
            response.data?.status === 'healthy'
              ? 'healthy'
              : 'offline',
          );
        }
      } catch (error) {
        console.error('Backend health check failed:', error);

        if (isMounted) {
          setHealth('offline');
        }
      }
    }

    void checkBackend();

    return () => {
      isMounted = false;
    };
  }, []);

  const firstName = user?.full_name?.trim().split(/\s+/)[0] || 'there';

  const accountStatus =
    user?.is_active === true
      ? 'Active'
      : user?.is_active === false
        ? 'Inactive'
        : 'Unknown';

  const companyName = company?.name || 'Your workspace';
  const accountRole = user?.role || 'Member';
  const companyPlan = company?.plan || 'Basic';

  return (
    <DashboardShell
      title="Overview"
      subtitle={`Welcome back, ${firstName}. Here's your business at a glance.`}
    >
      {/* Welcome banner */}
      <section className="welcome-banner">
        <div>
          <div className="banner-kicker">
            YOUR AI WORKSPACE IS READY
          </div>

          <h2>Make room for what matters.</h2>

          <p>
            Bring your everyday business work into one intelligent place.
          </p>

          <Link
            href="/dashboard/assistant"
            className="banner-button"
          >
            Explore AI Assistant <span>→</span>
          </Link>
        </div>

        <div className="banner-art">
          <div className="orbit orbit-one" />
          <div className="orbit orbit-two" />

          <div className="orbit-core">✦</div>

          <span className="orbit-chip chip-one">✉</span>
          <span className="orbit-chip chip-two">◉</span>
          <span className="orbit-chip chip-three">⌁</span>
        </div>
      </section>

      {/* Workspace overview */}
      <div className="section-title-row">
        <div>
          <h3>Workspace snapshot</h3>
          <p>Your business overview</p>
        </div>

        <span className={`api-status ${health}`}>
          <i />

          {health === 'healthy'
            ? 'Backend connected'
            : health === 'checking'
              ? 'Checking backend…'
              : 'Backend unavailable'}
        </span>
      </div>

      {/* Account and company information */}
      <section className="metric-grid">
        <div className="metric-card">
          <div className="metric-top">
            <span className="metric-icon purple">◉</span>
            <span className="metric-label">COMPANY</span>
          </div>

          <strong className="metric-company">
            {companyName}
          </strong>

          <small>Active workspace</small>
        </div>

        <div className="metric-card">
          <div className="metric-top">
            <span className="metric-icon blue">♙</span>
            <span className="metric-label">ACCOUNT ROLE</span>
          </div>

          <strong>{accountRole}</strong>

          <small>Workspace access level</small>
        </div>

        <div className="metric-card">
          <div className="metric-top">
            <span className="metric-icon green">✓</span>
            <span className="metric-label">ACCOUNT STATUS</span>
          </div>

          <strong>{accountStatus}</strong>

          <small>Account availability</small>
        </div>

        <div className="metric-card">
          <div className="metric-top">
            <span className="metric-icon orange">✧</span>
            <span className="metric-label">CURRENT PLAN</span>
          </div>

          <strong className="capitalize">
            {companyPlan}
          </strong>

          <small>Company subscription</small>
        </div>
      </section>

      {/* Application modules */}
      <div className="section-title-row module-heading">
        <div>
          <h3>Your tools</h3>
          <p>
            Jump back into the work that moves you forward.
          </p>
        </div>

        <span className="subtle-count">
          12 WORKSPACE MODULES
        </span>
      </div>

      <section className="module-grid">
        {modules.map((module) => (
          <Link
            href={module.href}
            key={module.name}
            className="module-card"
          >
            <span className={`module-icon ${module.tone}`}>
              {module.icon}
            </span>

            <span className="module-arrow">↗</span>

            <h4>{module.name}</h4>

            <p>{module.desc}</p>

            <span className="module-open">
              Open module <b>→</b>
            </span>
          </Link>
        ))}
      </section>

      {/* Backend integration notice */}
      <div className="notice-strip">
        <span>ⓘ</span>

        <p>
          <b>Module integration in progress.</b>{' '}
          Customer and task management will use live backend
          endpoints when they are available. The current dashboard
          displays authenticated company information and the
          backend health-check status.
        </p>
      </div>
    </DashboardShell>
  );
}
