
'use client';

import Link from 'next/link';
import { useState, type FormEvent } from 'react';
import { useRouter } from 'next/navigation';

import { register } from '@/lib/api';
import { useAuth } from '@/components/AuthProvider';

type RegisterForm = {
  company_name: string;
  full_name: string;
  email: string;
  password: string;
};

export default function RegisterPage() {
  const router = useRouter();
  const { setIdentity } = useAuth();

  const [form, setForm] = useState<RegisterForm>({
    company_name: '',
    full_name: '',
    email: '',
    password: '',
  });

  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  function update(key: keyof RegisterForm, value: string) {
    setForm((previous) => ({
      ...previous,
      [key]: value,
    }));
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError('');

    const companyName = form.company_name.trim();
    const fullName = form.full_name.trim();
    const email = form.email.trim().toLowerCase();
    const password = form.password;

    if (companyName.length < 2) {
      setError('Company name must contain at least 2 characters.');
      return;
    }

    if (fullName.length < 2) {
      setError('Please enter your full name.');
      return;
    }

    if (password.length < 8) {
      setError('Password must contain at least 8 characters.');
      return;
    }

    if (new TextEncoder().encode(password).length > 72) {
      setError('Password must not exceed 72 bytes.');
      return;
    }

    if (!/[a-zA-Z]/.test(password) || !/[0-9]/.test(password)) {
      setError('Password must contain at least one letter and one number.');
      return;
    }

    setBusy(true);

    try {
      const response = await register({
        company_name: companyName,
        full_name: fullName,
        email,
        password,
      });

      // Store the newly registered user and company in shared auth state.
      setIdentity(response.user, response.company);

      router.replace('/dashboard');
      router.refresh();
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to create your account. Please try again.',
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
            START WORKING SMARTER
          </div>

          <h1>
            Your next chapter
            <br />
            <em>starts here.</em>
          </h1>

          <p>
            Create your company workspace and bring your everyday
            business operations together.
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

          <div className="form-kicker">GET STARTED</div>

          <h2>Create your workspace</h2>

          <p className="form-intro">
            Your first account becomes your company admin.
          </p>

          <form onSubmit={submit} className="auth-form">
            <label htmlFor="company_name">Company name</label>

            <input
              id="company_name"
              type="text"
              value={form.company_name}
              onChange={(e) => update('company_name', e.target.value)}
              placeholder="Acme Traders"
              minLength={2}
              autoComplete="organization"
              required
              disabled={busy}
            />

            <label htmlFor="full_name">Your full name</label>

            <input
              id="full_name"
              type="text"
              value={form.full_name}
              onChange={(e) => update('full_name', e.target.value)}
              placeholder="Alex Morgan"
              minLength={2}
              autoComplete="name"
              required
              disabled={busy}
            />

            <label htmlFor="email">Work email</label>

            <input
              id="email"
              type="email"
              value={form.email}
              onChange={(e) => update('email', e.target.value)}
              placeholder="you@company.com"
              autoComplete="email"
              required
              disabled={busy}
            />

            <label htmlFor="password">Password</label>

            <input
              id="password"
              type="password"
              value={form.password}
              onChange={(e) => update('password', e.target.value)}
              placeholder="At least 8 characters, letters + numbers"
              minLength={8}
              autoComplete="new-password"
              required
              disabled={busy}
            />

            <p className="field-hint">
              Use at least one letter and one number. Maximum 72 bytes.
            </p>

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
              {busy ? 'Creating workspace…' : 'Create workspace'}
              <span>→</span>
            </button>
          </form>

          <div className="auth-switch">
            Already have an account?{' '}
            <Link href="/login">Sign in</Link>
          </div>
        </div>
      </section>
    </main>
  );
}
