import { useState } from 'react';
import { FiCheck, FiCopy } from 'react-icons/fi';

export default function CopyableValue({ label, value }) {
  const [copyState, setCopyState] = useState('');
  const text = typeof value === 'string' ? value.trim() : String(value ?? '').trim();

  if (!text) return null;

  async function copyValue() {
    try {
      if (!navigator.clipboard?.writeText) {
        throw new Error('Clipboard access is unavailable.');
      }
      await navigator.clipboard.writeText(text);
      setCopyState('copied');
    } catch {
      setCopyState('error');
    }
  }

  return (
    <div className="copyable-value">
      <span>{label}</span>
      <div>
        <strong>{text}</strong>
        <button type="button" onClick={copyValue} aria-label={`Copy ${label}`}>
          {copyState === 'copied' ? <FiCheck aria-hidden="true" /> : <FiCopy aria-hidden="true" />}
          {copyState === 'copied' ? 'Copied' : 'Copy'}
        </button>
      </div>
      {copyState === 'error' && <small role="status">Copy failed. Select and copy the value manually.</small>}
    </div>
  );
}
