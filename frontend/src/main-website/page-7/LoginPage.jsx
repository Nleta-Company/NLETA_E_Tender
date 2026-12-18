import { useState } from 'react';
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom';
import { FaHome, FaShieldAlt } from 'react-icons/fa';
import { FiCheck, FiEye, FiEyeOff, FiLock, FiLogIn, FiUser } from 'react-icons/fi';
import { getApiErrorMessage } from '../../shared/auth/authApi';
import { useAuth } from '../../shared/auth/AuthContext';
import nletaLogo from '../assets/logo.png';

export default function LoginPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [notice, setNotice] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const navigate = useNavigate();
  const location = useLocation();
  const requestedDestination = location.state?.from;
  const { user, isLoading, signIn } = useAuth();

  async function handleSubmit(event) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const email = String(formData.get('email') || '').trim();
    const password = String(formData.get('password') || '');
    const rememberMe = formData.get('rememberMe') === 'on';
    setNotice('');
    setIsSubmitting(true);

    try {
      const signedInUser = await signIn({ email, password, rememberMe });
      if (typeof requestedDestination === 'string' && requestedDestination.startsWith('/')) {
        navigate(requestedDestination, { replace: true });
      } else if (signedInUser.role === 'admin') {
        navigate('/admin');
      } else if (signedInUser.role === 'organisation') {
        navigate('/organisation');
      } else if (signedInUser.role === 'investor') {
        navigate('/investor');
      } else {
        navigate('/');
      }
    } catch (error) {
      setNotice(getApiErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  if (!isLoading && user) return <Navigate to="/" replace />;

  return (
    <main className="login-page">
      <div className="login-card">
        <section
          className="login-brand-panel"
          style={{ backgroundImage: "url('/loginpageimg.png')" }}
          aria-label="NLETA e-Tender welcome"
        >
          <div className="login-brand">
            <img src={nletaLogo} alt="NLETA logo" />
            <span>
              <strong>NLETA e-Tender</strong>
              <small>National Lift Escalator Testing Agency</small>
            </span>
          </div>

          <div className="login-brand-divider" />

          <div className="login-welcome">
            <h1>Welcome Back!</h1>
            <p>To stay connected with us, please login with your account.</p>
          </div>

          <Link className="login-home-link" to="/">
            <FaHome aria-hidden="true" />
            Back to Home
          </Link>
        </section>

        <section className="login-form-panel" aria-labelledby="login-title">
          <div className="login-form-content">
            <header className="login-form-heading">
              <h2 id="login-title">Login to Your Account</h2>
              <p>Access your dashboard and manage your tenders</p>
            </header>

            <form className="login-form" onSubmit={handleSubmit}>
              <label className="login-field">
                <FiUser aria-hidden="true" />
                <input
                  type="email"
                  name="email"
                  autoComplete="email"
                  placeholder="Email"
                  aria-label="Email"
                  required
                />
              </label>

              <label className="login-field">
                <FiLock aria-hidden="true" />
                <input
                  type={showPassword ? 'text' : 'password'}
                  name="password"
                  autoComplete="current-password"
                  placeholder="Password"
                  aria-label="Password"
                  required
                />
                <button
                  className="login-password-toggle"
                  type="button"
                  onClick={() => setShowPassword((visible) => !visible)}
                  aria-label={showPassword ? 'Hide password' : 'Show password'}
                  aria-pressed={showPassword}
                >
                  {showPassword ? <FiEyeOff aria-hidden="true" /> : <FiEye aria-hidden="true" />}
                </button>
              </label>

              <div className="login-options">
                <label><input type="checkbox" name="rememberMe" defaultChecked /> Remember Me</label>
                <Link to="/help#contact-us">Forgot Password?</Link>
              </div>

              <button className="login-submit" type="submit" disabled={isSubmitting}>
                <FiLogIn aria-hidden="true" />
                {isSubmitting ? 'Signing in...' : 'Log In'}
              </button>

              {notice && <p className="login-form-status" role="status">{notice}</p>}

              <div className="login-signup">
                <span aria-hidden="true" />
                <p>Don't have an account? <Link to="/register">Sign Up</Link></p>
                <span aria-hidden="true" />
              </div>

              <div className="login-security">
                <span className="login-security-icon">
                  <FaShieldAlt aria-hidden="true" />
                  <FiCheck aria-hidden="true" />
                </span>
                <span>Secure <b>·</b> Transparent <b>·</b> Reliable</span>
              </div>
            </form>
          </div>
        </section>
      </div>
    </main>
  );
}
