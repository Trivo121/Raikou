import React, { useState } from 'react';
import { LoaderCircle } from 'lucide-react';
import { Link, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthProvider';
import Brand from '../components/Brand';
import { usePageTitle } from '../hooks/usePageTitle';

/* ─────────────────────────────────────────────
   KEYFRAME ANIMATIONS
───────────────────────────────────────────── */
const KEYFRAMES = `
  @keyframes riseIn {
    from { opacity: 0; transform: translateY(16px); }
    to   { opacity: 1; transform: translateY(0);    }
  }
`;

/* ─────────────────────────────────────────────
   DESIGN TOKENS (Strict adherence to your spec)
───────────────────────────────────────────── */
const T = {
  bg: 'rgb(0, 0, 0)',
  text: 'rgb(255, 255, 255)',
  textMuted: 'rgba(255, 255, 255, 0.6)',
  border: 'rgba(255, 255, 255, 0.1)',
  card: 'rgba(255, 255, 255, 0.02)',
};

/* ─────────────────────────────────────────────
   TYPOGRAPHY SYSTEM
───────────────────────────────────────────── */
const headingFont = { fontFamily: "'Space Grotesk', sans-serif" };
const bodyFont = { fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif" };

const FIELD = 'h-12 w-full rounded-xl border border-white/10 bg-black/50 px-4 text-sm text-white outline-none transition duration-200 placeholder:text-white/30 hover:border-white/20 focus:border-sky-500 focus:ring-1 focus:ring-sky-500';

export default function Login() {
  const { signInWithGoogle, signInWithPassword, signUp } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [isSignUp, setIsSignUp] = useState(false);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  // Which way in is under way ('password' or 'google'), so only that button reports progress.
  const [pending, setPending] = useState(null);
  const isLoading = pending !== null;
  const [error, setError] = useState(null);
  const [successMsg, setSuccessMsg] = useState(null);

  usePageTitle(isSignUp ? 'Request access' : 'Sign in');

  const destination = location.state?.from?.pathname || '/dashboard';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setPending('password');
    setError(null);
    setSuccessMsg(null);

    try {
      let result;
      if (isSignUp) {
        result = await signUp({ email, password });
        const { error } = result || {};
        if (error) throw error;
        setSuccessMsg("Success! Please check your email to confirm your account.");
      } else {
        result = await signInWithPassword({ email, password });
        const { error } = result || {};
        if (error) throw error;
        navigate(destination, { replace: true });
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setPending(null);
    }
  };

  const handleGoogleAuth = async () => {
    setPending('google');
    setError(null);
    setSuccessMsg(null);

    try {
      const { data, error: oauthError } = (await signInWithGoogle()) || {};
      if (oauthError) throw oauthError;
      if (!data?.url) {
        throw new Error('Google sign-in could not be started. Please try again.');
      }

      // A full-page redirect is reliable across browsers and cannot be
      // blocked like an OAuth popup.
      window.location.assign(data.url);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Google sign-in failed. Please try again.');
      setPending(null);
    }
  };

  return (
    <>
      <style>{KEYFRAMES}</style>

      <div
        className="min-h-screen flex flex-col relative overflow-x-clip selection:bg-sky-500 selection:text-white"
        style={{ ...bodyFont, backgroundColor: T.bg, color: T.text }}
      >

        {/* ══════════════════════════════════════
            MINIMAL TOP NAV
        ══════════════════════════════════════ */}
        <nav
          className="fixed top-0 left-0 right-0 z-50"
          style={{
            borderBottom: '1px solid rgba(255,255,255,0.05)',
            backgroundColor: 'rgba(0,0,0,0.88)',
            backdropFilter: 'blur(18px)',
            WebkitBackdropFilter: 'blur(18px)',
          }}
        >
          <div className="mx-auto flex h-[60px] w-full max-w-[1180px] items-center px-5 sm:px-10">
            <Link to="/" aria-label="Raikou home" className="rounded-sm transition-opacity hover:opacity-80">
              <Brand />
            </Link>
          </div>
        </nav>

        {/* ══════════════════════════════════════
            AUTH CONTAINER
        ══════════════════════════════════════ */}
        <main className="flex-1 flex flex-col items-center justify-center px-5 pb-10 pt-[100px] w-full relative z-10">

          {/* Background Ambient Glow */}
          <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[600px] h-[600px] bg-sky-500/5 blur-[120px] rounded-full pointer-events-none -z-10" />

          {/* Framer-style rigid card */}
          <div
            className="w-full max-w-[420px] p-6 sm:p-10 rounded-2xl backdrop-blur-xl shadow-2xl"
            style={{
              backgroundColor: T.card,
              border: `1px solid ${T.border}`,
              animation: 'riseIn 0.6s cubic-bezier(0.16, 1, 0.3, 1) both'
            }}
          >

            {/* Header */}
            <div className="mb-8">
              <h1
                style={{ ...headingFont, fontSize: '32px', lineHeight: '1.1', letterSpacing: '-0.022em' }}
                className="font-medium text-white mb-3"
              >
                {isSignUp ? 'Request access' : 'Welcome back'}
              </h1>
              <p className="text-sm leading-relaxed" style={{ color: T.textMuted }}>
                {isSignUp
                  ? 'Join the private beta to work with SAR and optical satellite imagery.'
                  : 'Sign in to open your SAR and optical projects.'}
              </p>
            </div>

            {error && (
              <div role="alert" className="mb-5 rounded-lg border border-red-500/25 bg-red-500/10 p-3 text-xs leading-5 text-red-200">
                {error}
              </div>
            )}
            
            {successMsg && (
              <div role="status" className="mb-5 rounded-lg border border-emerald-400/25 bg-emerald-400/10 p-3 text-xs leading-5 text-emerald-200">
                {successMsg}
              </div>
            )}

            {/* Main Form */}
            <form onSubmit={handleSubmit} className="flex flex-col gap-5">

              {/* Email Input */}
              <div className="flex flex-col gap-2">
                <label htmlFor="email" className="text-xs font-medium" style={{ color: T.textMuted }}>
                  Email
                </label>
                <input
                  id="email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="you@example.com"
                  autoComplete="email"
                  className={FIELD}
                />
              </div>

              {/* Password Input */}
              <div className="flex flex-col gap-2">
                <label htmlFor="password" className="text-xs font-medium" style={{ color: T.textMuted }}>
                  Password
                </label>
                <input
                  id="password"
                  type="password"
                  required
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="••••••••"
                  autoComplete={isSignUp ? 'new-password' : 'current-password'}
                  className={FIELD}
                />
              </div>

              {/* Submit Button */}
              <button
                type="submit"
                disabled={isLoading}
                className="mt-2 inline-flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-sky-500 text-sm font-medium text-white transition hover:bg-sky-400 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50 disabled:hover:bg-sky-500"
              >
                {pending === 'password' && <LoaderCircle size={16} className="animate-spin" />}
                {pending === 'password'
                  ? (isSignUp ? 'Sending request…' : 'Signing in…')
                  : (isSignUp ? 'Request access' : 'Sign in')}
              </button>
            </form>

            {/* Divider */}
            <div className="flex items-center gap-4 my-6">
              <div className="flex-1 h-px" style={{ backgroundColor: T.border }} />
              <span className="text-xs" style={{ color: T.textMuted }}>or</span>
              <div className="flex-1 h-px" style={{ backgroundColor: T.border }} />
            </div>

            {/* Google OAuth Button */}
            <button
              onClick={handleGoogleAuth}
              type="button"
              disabled={isLoading}
              className="flex h-12 w-full items-center justify-center gap-3 rounded-xl border border-white/10 text-sm font-medium text-white transition hover:border-white/20 hover:bg-white/[0.04] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-50"
            >
              <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
                <path d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z" fill="#4285F4" />
                <path d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z" fill="#34A853" />
                <path d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z" fill="#FBBC05" />
                <path d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z" fill="#EA4335" />
              </svg>
              {pending === 'google' ? 'Opening Google…' : 'Continue with Google'}
            </button>

            {/* Toggle Sign Up / Sign In */}
            <div className="mt-8 text-center">
              <span className="text-sm" style={{ color: T.textMuted }}>
                {isSignUp ? 'Already have an account?' : "Don't have an account?"}{' '}
                <button
                  type="button"
                  onClick={() => { setIsSignUp(!isSignUp); setError(null); setSuccessMsg(null); }}
                  className="rounded-sm font-medium text-sky-400 transition-colors hover:text-white"
                >
                  {isSignUp ? 'Sign in' : 'Request access'}
                </button>
              </span>
            </div>

          </div>
        </main>
      </div>
    </>
  );
}
