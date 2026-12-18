import { useEffect, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../../shared/auth/AuthContext';
import {
  getApiErrorMessage,
  resendOtp,
  verifyOtp,
} from '../../shared/auth/authApi';

const OTP_LENGTH = 5;

export default function OtpVerificationPage() {
  const { state } = useLocation();
  const email = state?.email;
  const [digits, setDigits] = useState(() => Array(OTP_LENGTH).fill(''));
  const [notice, setNotice] = useState('');
  const [noticeType, setNoticeType] = useState('error');
  const [isVerifying, setIsVerifying] = useState(false);
  const [isResending, setIsResending] = useState(false);
  const inputRefs = useRef([]);
  const navigate = useNavigate();
  const { acceptAuthenticatedUser } = useAuth();

  useEffect(() => {
    if (!email) navigate('/register', { replace: true });
  }, [email, navigate]);

  function updateDigit(index, value) {
    const digit = value.replace(/\D/g, '').slice(-1);
    setDigits((current) => current.map((item, position) => position === index ? digit : item));
    setNotice('');

    if (digit && index < OTP_LENGTH - 1) {
      inputRefs.current[index + 1]?.focus();
    }
  }

  function handlePaste(event) {
    const pastedDigits = event.clipboardData.getData('text').replace(/\D/g, '').slice(0, OTP_LENGTH);
    if (!pastedDigits) return;

    event.preventDefault();
    const nextDigits = Array(OTP_LENGTH).fill('');
    pastedDigits.split('').forEach((digit, index) => {
      nextDigits[index] = digit;
    });
    setDigits(nextDigits);
    setNotice('');
    inputRefs.current[Math.min(pastedDigits.length, OTP_LENGTH - 1)]?.focus();
  }

  async function handlePasteFromClipboard() {
    setNotice('');
    if (!navigator.clipboard?.readText) {
      setNoticeType('error');
      setNotice('Clipboard access is unavailable. Use Ctrl+V in the first code field.');
      return;
    }

    try {
      const code = (await navigator.clipboard.readText()).trim();
      if (!/^\d{5}$/.test(code)) {
        setNoticeType('error');
        setNotice('Copy just the five-digit code, then try pasting it again.');
        return;
      }

      setDigits(code.split(''));
      setNoticeType('success');
      setNotice('Code pasted. Select Verify & Proceed to continue.');
      inputRefs.current[OTP_LENGTH - 1]?.focus();
    } catch (error) {
      if (error?.name !== 'NotAllowedError' && error?.name !== 'SecurityError') {
        throw error;
      }
      setNoticeType('error');
      setNotice('Clipboard access was blocked. Use Ctrl+V in the first code field instead.');
    }
  }

  function handleKeyDown(index, event) {
    if (event.key === 'Backspace' && !digits[index] && index > 0) {
      inputRefs.current[index - 1]?.focus();
    } else if (event.key === 'ArrowLeft' && index > 0) {
      event.preventDefault();
      inputRefs.current[index - 1]?.focus();
    } else if (event.key === 'ArrowRight' && index < OTP_LENGTH - 1) {
      event.preventDefault();
      inputRefs.current[index + 1]?.focus();
    } else if (event.key.length === 1 && !/\d/.test(event.key)) {
      event.preventDefault();
    }
  }

  async function handleVerify(event) {
    event.preventDefault();
    setNotice('');
    setIsVerifying(true);

    try {
      const { user } = await verifyOtp({ email, code: digits.join('') });
      acceptAuthenticatedUser(user);
      navigate('/');
    } catch (error) {
      setNoticeType('error');
      setNotice(getApiErrorMessage(error));
    } finally {
      setIsVerifying(false);
    }
  }

  async function handleResend() {
    setNotice('');
    setIsResending(true);

    try {
      const response = await resendOtp({ email });
      setDigits(Array(OTP_LENGTH).fill(''));
      setNoticeType('success');
      setNotice(response.detail);
      inputRefs.current[0]?.focus();
    } catch (error) {
      setNoticeType('error');
      setNotice(getApiErrorMessage(error));
    } finally {
      setIsResending(false);
    }
  }

  return (
    <main className="otp-page">
      <div className="otp-layout">
        <section className="otp-art-panel" aria-label="OTP verification illustration">
          <img src="/otppageimg.png" alt="" />
        </section>

        <section className="otp-card" aria-labelledby="otp-title">
          <div className="otp-card-content">
            <h1 id="otp-title">OTP Verification</h1>
            <p className="otp-description">Enter OTP Code sent to your email id</p>
            <p className="otp-email">{email}</p>

            <form className="otp-form" onSubmit={handleVerify}>
              <div className="otp-inputs" role="group" aria-label="One-time password">
                {digits.map((digit, index) => (
                  <input
                    key={index}
                    ref={(element) => { inputRefs.current[index] = element; }}
                    className="otp-digit"
                    type="text"
                    inputMode="numeric"
                    autoComplete={index === 0 ? 'one-time-code' : 'off'}
                    aria-label={`OTP digit ${index + 1}`}
                    maxLength={1}
                    pattern="[0-9]"
                    value={digit}
                    placeholder="_"
                    required
                    disabled={isVerifying || isResending}
                    onChange={(event) => updateDigit(index, event.target.value)}
                    onKeyDown={(event) => handleKeyDown(index, event)}
                    onPaste={handlePaste}
                  />
                ))}
              </div>

              <div className="otp-resend">
                <button
                  className="otp-paste-button"
                  type="button"
                  onClick={handlePasteFromClipboard}
                  disabled={isVerifying || isResending}
                >
                  Paste copied code
                </button>
                <p>Didn't receive OTP code?</p>
                <button
                  className="otp-resend-button"
                  type="button"
                  onClick={handleResend}
                  disabled={isVerifying || isResending}
                >
                  {isResending ? 'Sending...' : 'Resend Code'}
                </button>
              </div>

              <button className="otp-verify-button" type="submit" disabled={isVerifying || isResending}>
                {isVerifying ? 'Verifying...' : 'Verify & Proceed'}
              </button>
              {notice && <p className={`otp-status otp-status--${noticeType}`} role="status">{notice}</p>}
            </form>
          </div>
        </section>
      </div>
    </main>
  );
}
