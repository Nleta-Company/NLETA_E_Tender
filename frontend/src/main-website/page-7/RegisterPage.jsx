import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { FaApple } from 'react-icons/fa';
import { FcGoogle } from 'react-icons/fc';
import { FiChevronDown, FiEye, FiEyeOff, FiLock, FiMail, FiUser, FiX } from 'react-icons/fi';
import { getApiErrorMessage, registerAccount } from '../../shared/auth/authApi';
import nletaLogo from '../assets/logo.png';

export default function RegisterPage() {
  const [showPassword, setShowPassword] = useState(false);
  const [notice, setNotice] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const navigate = useNavigate();

  function handleClose() {
    if (typeof window.history.state?.idx === 'number' && window.history.state.idx > 0) {
      navigate(-1);
      return;
    }

    navigate('/');
  }

  async function handleSubmit(event) {
    event.preventDefault();
    const formData = new FormData(event.currentTarget);
    const email = String(formData.get('email') || '').trim();
    const role = String(formData.get('accountType') || '');
    const fullName = String(formData.get('fullName') || '').trim();
    const password = String(formData.get('password') || '');
    setNotice('');
    setIsSubmitting(true);

    try {
      await registerAccount({ fullName, email, password, role });
      navigate('/verify-otp', { state: { email, role } });
    } catch (error) {
      setNotice(getApiErrorMessage(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <main className="register-page">
      <div className="register-shell">
        <div className="register-card">
          <section className="register-form-panel" aria-labelledby="register-title">
            <Link className="register-brand" to="/">
              <img src={nletaLogo} alt="NLETA logo" />
              <span>
                <strong>NLETA e-Tender</strong>
                <small>National Lift Escalator Testing Agency</small>
              </span>
            </Link>

            <div className="register-form-content">
              <header className="register-heading">
                <h1 id="register-title">Create an account</h1>
                <p>Register to explore tenders and start bidding</p>
              </header>

              <form className="register-form" onSubmit={handleSubmit}>
                <div className="register-control">
                  <label htmlFor="register-full-name">Full Name</label>
                  <span className="register-input">
                    <FiUser aria-hidden="true" />
                    <input
                      id="register-full-name"
                      type="text"
                      name="fullName"
                      autoComplete="name"
                      placeholder="Full Name"
                      required
                    />
                  </span>
                </div>

                <div className="register-control">
                  <label htmlFor="register-account-type">Account Type</label>
                  <span className="register-input">
                    <FiUser aria-hidden="true" />
                    <select id="register-account-type" name="accountType" defaultValue="" required>
                      <option value="" disabled>Select your role</option>
                      <option value="organisation">Organisations</option>
                      <option value="investor">Bidder</option>
                    </select>
                    <FiChevronDown aria-hidden="true" />
                  </span>
                </div>

                <div className="register-control">
                  <label htmlFor="register-email">Email</label>
                  <span className="register-input">
                    <FiMail aria-hidden="true" />
                    <input
                      id="register-email"
                      type="email"
                      name="email"
                      autoComplete="email"
                      placeholder="Email"
                      required
                    />
                  </span>
                </div>

                <div className="register-control">
                  <label htmlFor="register-password">Password</label>
                  <span className="register-input">
                    <FiLock aria-hidden="true" />
                    <input
                      id="register-password"
                      type={showPassword ? 'text' : 'password'}
                      name="password"
                      autoComplete="new-password"
                      placeholder="Password"
                      minLength={8}
                      required
                    />
                    <button
                      className="register-password-toggle"
                      type="button"
                      onClick={() => setShowPassword((visible) => !visible)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      aria-pressed={showPassword}
                    >
                      {showPassword ? <FiEyeOff aria-hidden="true" /> : <FiEye aria-hidden="true" />}
                    </button>
                  </span>
                </div>

                <button className="register-submit" type="submit" disabled={isSubmitting}>
                  {isSubmitting ? 'Sending code...' : 'Submit'}
                </button>

                {notice && <p className="register-status" role="status">{notice}</p>}

                <div className="register-providers" aria-label="Other registration options">
                  <button type="button" onClick={() => setNotice('Apple sign-up is not connected yet.')}>
                    <FaApple aria-hidden="true" />
                    Apple
                  </button>
                  <button type="button" onClick={() => setNotice('Google sign-up is not connected yet.')}>
                    <FcGoogle aria-hidden="true" />
                    Google
                  </button>
                </div>
              </form>
            </div>

            <footer className="register-footer">
              <p>Have an account? <Link to="/login">Sign in</Link></p>
              <Link to="/help#help-faqs">Terms &amp; Conditions</Link>
            </footer>
          </section>

          <section className="register-art-panel" aria-label="Portal registration artwork">
            <img src="/signuplpage%20img.png" alt="" />
            <div className="register-meeting-overlays" aria-hidden="true">
              <div className="register-meeting-shadow">
                <span>09:30am-10:00pm</span>
                <i />
              </div>
              <div className="register-meeting-card">
                <span>Meeting Review With Team <i /></span>
                <small>09:30am-10:00pm</small>
              </div>
            </div>
            <button
              className="register-close"
              type="button"
              onClick={handleClose}
              aria-label="Go back"
              title="Go back"
            >
              <FiX aria-hidden="true" />
            </button>
          </section>
        </div>
      </div>
    </main>
  );
}
