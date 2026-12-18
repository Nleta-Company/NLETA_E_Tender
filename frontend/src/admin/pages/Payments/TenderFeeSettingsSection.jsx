import { useEffect, useState } from 'react';
import { adminGet, adminPatch } from '../../services/adminApi';

function getErrorMessage(error) {
  const data = error.response?.data;
  if (typeof data?.detail === 'string') return data.detail;
  if (data && typeof data === 'object') {
    const message = Object.values(data)
      .flat()
      .find((value) => typeof value === 'string' && value.trim());
    if (message) return message;
  }
  return error.response?.status
    ? `Could not save fee settings (HTTP ${error.response.status}).`
    : 'Could not reach the fee settings service.';
}

export default function TenderFeeSettingsSection() {
  const [bands, setBands] = useState([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  useEffect(() => {
    let active = true;
    adminGet('/admin/investor-registration-fee-schedule/')
      .then((data) => {
        if (active) setBands(data.bands || []);
      })
      .catch((requestError) => {
        if (active) setError(getErrorMessage(requestError));
      })
      .finally(() => {
        if (active) setIsLoading(false);
      });
    return () => { active = false; };
  }, []);

  function updateFee(index, feeAmount) {
    setBands((current) => current.map((band, bandIndex) => (
      bandIndex === index ? { ...band, fee_amount: feeAmount } : band
    )));
  }

  async function saveSchedule(event) {
    event.preventDefault();
    if (isSaving) return;
    if (bands.length !== 7 || bands.some((band) => (
      !/^\d+(?:\.\d{1,2})?$/.test(String(band.fee_amount))
      || Number(band.fee_amount) <= 0
    ))) {
      setError('Enter a positive fee with up to two decimal places for every value band.');
      setMessage('');
      return;
    }

    setIsSaving(true);
    setError('');
    setMessage('');
    try {
      const saved = await adminPatch('/admin/investor-registration-fee-schedule/', {
        fees: bands.map((band) => band.fee_amount),
      });
      setBands(saved.bands);
      setMessage('Investor registration fee schedule saved. It applies to new registration requests; existing fees stay unchanged.');
    } catch (requestError) {
      setError(getErrorMessage(requestError));
    } finally {
      setIsSaving(false);
    }
  }

  return (
    <section className="admin-panel admin-tender-fee-settings">
      <header>
        <div>
          <h2>Investor Registration Fee Settings</h2>
          <p>Set the fee an Investor pays to register, based on the tender's estimated value.</p>
        </div>
      </header>
      {message && <div className="admin-state" role="status">{message}</div>}
      {error && <div className="admin-state admin-state--error" role="alert">{error}</div>}
      {isLoading ? (
        <div className="admin-empty">Loading fee schedule…</div>
      ) : (
        <form className="admin-tender-fee-form" onSubmit={saveSchedule}>
          <p className="admin-tender-fee-note">
            Lower bounds are exclusive after the first band; upper bounds are inclusive. The matching fee is assigned automatically when an Investor registers.
          </p>
          <div className="admin-tender-fee-grid">
            {bands.map((band, index) => (
              <label className="admin-tender-fee-band" key={band.label}>
                <span>{band.label}</span>
                <small>
                  Estimated value: ₹{Number(band.minimum_estimated_value).toLocaleString('en-IN')}
                  {band.maximum_estimated_value
                    ? ` – ₹${Number(band.maximum_estimated_value).toLocaleString('en-IN')}`
                    : ' and above'}
                </small>
                <span>Fee (₹)</span>
                <input
                  type="number"
                  min="0.01"
                  step="0.01"
                  value={band.fee_amount}
                  onChange={(event) => updateFee(index, event.target.value)}
                  disabled={isSaving}
                  required
                />
              </label>
            ))}
          </div>
          <button type="submit" className="admin-primary-button" disabled={isSaving || !bands.length}>
            {isSaving ? 'Saving fee schedule…' : 'Save fee schedule'}
          </button>
        </form>
      )}
    </section>
  );
}
