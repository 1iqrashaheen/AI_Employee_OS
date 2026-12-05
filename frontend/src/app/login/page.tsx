
'use client';

import Link from 'next/link';
import { useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';

import { login } from '@/lib/api';
import { useAuth } from '@/components/AuthProvider';

export default function LoginPage() {
  const router = useRouter();
  const { setIdentity } = useAuth();

  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');

    const normalizedEmail = email.trim().toLowerCase();

    if (!normalizedEmail || !password) {
      setError('Please enter your email address and password.');
      return;
    }

    setBusy(true);

    try {
      const response = await login(normalizedEmail, password);

      // Safely handle optional user and company values.
      setIdentity(response.user ?? null, response.company ?? null);

      router.replace('/dashboard');
      router.refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to sign in. Please check your credentials and API connection.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-visual">
        <Link href="/login" className="brand brand-on-dark">
          <span className="brand-mark">✦</span>
          <span>
            work<span className="brand-light">pilot</span>
            <small>AI EMPLOYEE OS</small>
          </span>
        </Link>

        <div className="visual-copy">
          <div className="visual-tag">
            <span />
            YOUR BUSINESS, IN SYNC
          </div>

          <h1>
            Less busywork.
            <br />
            <em>More big ideas.</em>
          </h1>

          <p>
            One intelligent workspace to keep your business moving.
            Let your AI team take care of the busywork.
          </p>

          <div className="visual-stats">
            <div>
              <b>01</b>
              <span>One workspace</span>
            </div>

            <div>
              <b>AI</b>
              <span>Built-in assistance</span>
            </div>

            <div>
              <b>24/7</b>
              <span>Always in motion</span>
            </div>
          </div>
        </div>

        <div className="visual-foot">
          A smarter way to work, every day. <span>✦</span>
        </div>
      </section>

      <section className="auth-form-side">
        <div className="auth-form-wrap">
          <div className="mobile-brand">
            <span className="brand-mark">✦</span>
            workpilot
          </div>

          <div className="form-kicker">WELCOME BACK</div>

          <h2>Sign in to your workspace</h2>

          <p className="form-intro">
            Enter your details to pick up where you left off.
          </p>

          <form onSubmit={submit} className="auth-form">
            <label htmlFor="email">Email address</label>

            <input
              id="email"
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@company.com"
              autoComplete="username"
              required
              disabled={busy}
            />

            <label htmlFor="password">Password</label>

            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              autoComplete="current-password"
              required
              disabled={busy}
            />

            <div className="form-between">
              <span>Secure company access</span>
              <span className="lock-label">▣ Encrypted</span>
            </div>

            {error && (
              <div className="form-error" role="alert">
                {error}
              </div>
            )}

            <button
              type="submit"
              className="primary-button"
              disabled={busy}
            >
              {busy ? 'Signing in…' : 'Sign in to workspace'}
              <span>→</span>
            </button>
          </form>

          <div className="auth-switch">
            New to Workpilot?{' '}
            <Link href="/register">Create an account</Link>
          </div>

          <div className="auth-note">
            By continuing, you agree to your organization’s acceptable
            use policies.
          </div>
        </div>
      </section>
    </main>
  );
}
