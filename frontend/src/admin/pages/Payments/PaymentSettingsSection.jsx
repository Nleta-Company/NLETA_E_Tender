import { useEffect, useState } from 'react';
import { adminDelete, adminGet, adminPatch, adminUpload } from '../../services/adminApi';

const PAYMENT_METHODS = [
  ['upi', 'UPI'],
  ['neft', 'NEFT'],
  ['cheque', 'Cheque'],
  ['bank_transfer', 'Bank transfer'],
  ['other', 'Other'],
];

const BANK_METHODS = ['neft', 'bank_transfer'];

function requestErrorMessage(error, fallback) {
  const data = error.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (data && typeof data === 'object') {
    const fieldError = Object.values(data)
      .flat()
      .find((value) => typeof value === 'string' && value.trim());
    if (fieldError) return fieldError;
  }
  if (error.response?.status) return `${fallback} (HTTP ${error.response.status}).`;
  return `${fallback} Check the Django server and API URL.`;
}

export default function PaymentSettingsSection() {
  const [configuration, setConfiguration] = useState(null);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');
  const [isSaving, setIsSaving] = useState(false);
  const [isQrBusy, setIsQrBusy] = useState(false);
  const [isLoading, setIsLoading] = useState(true);

  useEffect(() => {
    let active = true;
    adminGet('/admin/tender-payment-settings/')
      .then((data) => {
        if (active) setConfiguration(data);
      })
      .catch((requestError) => {
        if (active) setError(requestErrorMessage(requestError, 'Could not load payment settings.'));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, []);

  function updateConfiguration(field, value) {
    setConfiguration((current) => ({ ...current, [field]: value }));
  }

  function togglePaymentMethod(method) {
    if (!configuration) return;
    const enabled = configuration.enabled_methods.includes(method);
    updateConfiguration(
      'enabled_methods',
      enabled
        ? configuration.enabled_methods.filter((item) => item !== method)
        : [...configuration.enabled_methods, method],
    );
  }

  async function saveConfiguration(event) {
    event.preventDefault();
    if (isSaving) return;
    const bankMethodsEnabled = configuration.enabled_methods.some((method) => BANK_METHODS.includes(method));
    if (
      bankMethodsEnabled
      && (!configuration.bank_name.trim()
        || !configuration.bank_account_number.trim()
        || !configuration.bank_ifsc.trim())
    ) {
      setError('Add the bank name, account number and IFSC before enabling NEFT or bank transfer.');
      setMessage('');
      return;
    }
    setIsSaving(true);
    setMessage('');
    setError('');
    try {
      const saved = await adminPatch('/admin/tender-payment-settings/', {
        enabled_methods: configuration.enabled_methods,
        upi_id: configuration.upi_id,
        bank_name: configuration.bank_name,
        bank_branch: configuration.bank_branch,
        bank_account_number: configuration.bank_account_number,
        bank_ifsc: configuration.bank_ifsc,
        bank_micr: configuration.bank_micr,
      });
      setConfiguration(saved);
      setMessage('Payment settings saved.');
    } catch (requestError) {
      setError(requestErrorMessage(requestError, 'Could not save payment settings.'));
    } finally {
      setIsSaving(false);
    }
  }

  async function uploadQr(event) {
    const qr = event.target.files?.[0];
    if (!qr) return;
    const form = new FormData();
    form.append('qr', qr);
    setIsQrBusy(true);
    setError('');
    setMessage('');
    try {
      const saved = await adminUpload('/admin/tender-payment-settings/upi-qr/', form);
      setConfiguration((current) => ({
        ...current,
        upi_qr_url: saved.upi_qr_url,
        upi_qr_error: saved.upi_qr_error,
        updated_at: saved.updated_at,
      }));
      if (saved.upi_qr_url) {
        setMessage('UPI QR uploaded. It will appear to Organisations when they choose UPI.');
      } else {
        setError(saved.upi_qr_error || 'The QR was uploaded, but its preview could not be loaded.');
      }
    } catch (requestError) {
      setError(requestErrorMessage(requestError, 'Could not upload the UPI QR code.'));
    } finally {
      setIsQrBusy(false);
      event.target.value = '';
    }
  }

  async function removeQr() {
    setIsQrBusy(true);
    setError('');
    setMessage('');
    try {
      const saved = await adminDelete('/admin/tender-payment-settings/upi-qr/');
      setConfiguration((current) => ({
        ...current,
        upi_qr_url: saved.upi_qr_url,
        upi_qr_error: saved.upi_qr_error,
        updated_at: saved.updated_at,
      }));
      setMessage('UPI QR code removed.');
    } catch (requestError) {
      setError(requestErrorMessage(requestError, 'Could not remove the UPI QR code.'));
    } finally {
      setIsQrBusy(false);
    }
  }

  const enabledMethods = configuration?.enabled_methods || [];
  const upiEnabled = enabledMethods.includes('upi');
  const bankMethodsEnabled = enabledMethods.some((method) => BANK_METHODS.includes(method));
  const hasSavedBankDetails = Boolean(
    configuration?.bank_name
    || configuration?.bank_account_number
    || configuration?.bank_ifsc,
  );
  const showUpiSettings = upiEnabled || configuration?.upi_id || configuration?.upi_qr_url || configuration?.upi_qr_error;
  const showBankSettings = bankMethodsEnabled || hasSavedBankDetails;

  return (
    <section className="admin-panel admin-payment-settings-panel">
      <header>
        <div>
          <h2>Payment Instructions</h2>
          <p>Manage the payment methods and instructions shown to Organisations.</p>
        </div>
      </header>
      {message && <div className="admin-state" role="status">{message}</div>}
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {configuration ? (
        <form className="admin-payment-settings" onSubmit={saveConfiguration}>
          <div className="admin-payment-settings-note">
            Organisation publication fees are assigned manually by Admin after tender submission. Investor registration fees use the separate estimated-value schedule.
          </div>
          <fieldset className="admin-payment-methods">
            <legend>Payment methods shown to Organisations</legend>
            <p>Configure a UPI ID or QR before UPI becomes available to Organisations.</p>
            {PAYMENT_METHODS.map(([value, label]) => (
              <label key={value}>
                <input
                  type="checkbox"
                  checked={configuration.enabled_methods.includes(value)}
                  onChange={() => togglePaymentMethod(value)}
                  disabled={isSaving || isQrBusy}
                />
                <span>{label}</span>
              </label>
            ))}
          </fieldset>
          {showUpiSettings && (
            <section className="admin-payment-settings-section">
              <h3>UPI instructions</h3>
              <p>UPI ID and QR are optional. Organisations see whichever details are configured; missing details show as N/A.</p>
              <label>
                <span>UPI ID <small>(optional)</small></span>
                <input
                  value={configuration.upi_id}
                  onChange={(event) => updateConfiguration('upi_id', event.target.value)}
                  placeholder="name@bank"
                  disabled={isSaving || isQrBusy}
                />
              </label>
              <div className="admin-payment-qr">
                <div className="admin-payment-qr-copy">
                  <strong>UPI QR code</strong>
                  <span>Optional. If uploaded, the QR appears to Organisations. PNG, JPG or WebP; maximum 5 MB. Uploading saves immediately.</span>
                  <label className="admin-payment-qr-upload">
                    <span>{isQrBusy ? 'Updating QR…' : configuration.upi_qr_url ? 'Replace UPI QR' : 'Upload UPI QR'}</span>
                    <input
                      type="file"
                      accept="image/png,image/jpeg,image/webp"
                      onChange={uploadQr}
                      disabled={isQrBusy || isSaving}
                    />
                  </label>
                </div>
                {configuration.upi_qr_url && (
                  <div className="admin-payment-qr-preview">
                    <img src={configuration.upi_qr_url} alt="Saved UPI payment QR code" />
                    <button type="button" onClick={removeQr} disabled={isQrBusy || isSaving}>
                      {isQrBusy ? 'Updating…' : 'Remove QR'}
                    </button>
                  </div>
                )}
                {configuration.upi_qr_error && (
                  <span className="admin-payment-qr-error" role="alert">{configuration.upi_qr_error}</span>
                )}
              </div>
            </section>
          )}
          {showBankSettings && (
            <section className="admin-payment-settings-section">
              <h3>NEFT / Bank transfer instructions</h3>
              <p>These details are shown to Organisations when they choose NEFT or Bank transfer.</p>
              <div className="admin-payment-settings-grid">
                <label>
                  <span>Bank name <small>(required)</small></span>
                  <input
                    value={configuration.bank_name}
                    onChange={(event) => updateConfiguration('bank_name', event.target.value)}
                    required={bankMethodsEnabled}
                    disabled={isSaving || isQrBusy}
                  />
                </label>
                <label>
                  <span>Branch <small>(optional)</small></span>
                  <input
                    value={configuration.bank_branch}
                    onChange={(event) => updateConfiguration('bank_branch', event.target.value)}
                    disabled={isSaving || isQrBusy}
                  />
                </label>
                <label>
                  <span>Account number <small>(required)</small></span>
                  <input
                    value={configuration.bank_account_number}
                    onChange={(event) => updateConfiguration('bank_account_number', event.target.value)}
                    required={bankMethodsEnabled}
                    disabled={isSaving || isQrBusy}
                  />
                </label>
                <label>
                  <span>IFSC <small>(required)</small></span>
                  <input
                    value={configuration.bank_ifsc}
                    onChange={(event) => updateConfiguration('bank_ifsc', event.target.value)}
                    required={bankMethodsEnabled}
                    disabled={isSaving || isQrBusy}
                  />
                </label>
                <label>
                  <span>MICR <small>(optional)</small></span>
                  <input
                    value={configuration.bank_micr}
                    onChange={(event) => updateConfiguration('bank_micr', event.target.value)}
                    disabled={isSaving || isQrBusy}
                  />
                </label>
              </div>
            </section>
          )}
          <footer className="admin-payment-settings-save">
            <p>Save updates enabled methods, UPI ID and bank details. QR upload or removal is saved immediately.</p>
            <button type="submit" disabled={isSaving || isQrBusy}>
              {isSaving ? 'Saving settings…' : 'Save payment settings'}
            </button>
          </footer>
        </form>
      ) : isLoading ? (
        <div className="admin-empty">Loading payment settings…</div>
      ) : null}
    </section>
  );
}
