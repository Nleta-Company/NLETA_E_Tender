import { FiDownload, FiX } from 'react-icons/fi';
import { apiFileUrl } from '../../config/env';
import './BOQSheet.css';

const editableColumns = {
  9: 'adjustment_type',
  10: 'adjustment_amount',
  13: 'bidder_rate',
  14: 'excise_duty_amount',
  15: 'vat_amount',
  16: 'freight_amount',
  17: 'other_charges_amount',
  20: 'gst_percent',
};

function roundMoney(value) {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

function formatAmount(value) {
  return roundMoney(value).toLocaleString('en-IN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

function calculateLine(item, draftRow) {
  const rate = Number(draftRow?.bidder_rate) || 0;
  const quantity = item.quantity === null || item.quantity === undefined || item.quantity === ''
    ? null
    : Number(item.quantity);
  const base = roundMoney(quantity === null ? rate : quantity * rate);
  const charges = draftRow?.charges || {};
  const adjustment = Number(charges.adjustment_amount) || 0;
  const adjustmentSigned = draftRow?.adjustment_type === 'deduction' ? -adjustment : adjustment;
  const taxable = roundMoney(
    base
    + adjustmentSigned
    + (Number(charges.excise_duty_amount) || 0)
    + (Number(charges.vat_amount) || 0)
    + (Number(charges.freight_amount) || 0)
    + (Number(charges.other_charges_amount) || 0),
  );
  const gst = roundMoney(taxable * (Number(charges.gst_percent) || 0) / 100);
  return { base, total: roundMoney(taxable + gst) };
}

function workbookCellValue(value, rowNumber, columnNumber, boq, draft) {
  if (typeof value !== 'string' || !value.startsWith('=')) return value ?? '';

  const firstItemRow = 13;
  const itemIndex = rowNumber - firstItemRow;
  if (columnNumber === 53 && itemIndex >= 0 && itemIndex < boq.items.length) {
    return formatAmount(calculateLine(boq.items[itemIndex], draft?.items?.[itemIndex]).base);
  }
  if (columnNumber === 54 && itemIndex >= 0 && itemIndex < boq.items.length) {
    return formatAmount(calculateLine(boq.items[itemIndex], draft?.items?.[itemIndex]).total);
  }
  const summaryRow = Math.max(18, firstItemRow + boq.items.length);
  if (rowNumber === summaryRow && columnNumber === 53) {
    return formatAmount(boq.items.reduce((sum, item, index) => (
      sum + calculateLine(item, draft?.items?.[index]).base
    ), 0));
  }
  if (rowNumber === summaryRow && columnNumber === 54) {
    return formatAmount(boq.items.reduce((sum, item, index) => (
      sum + calculateLine(item, draft?.items?.[index]).total
    ), 0));
  }
  if (rowNumber === summaryRow + 1 && [53, 54].includes(columnNumber)) {
    return formatAmount(boq.items.reduce((sum, item, index) => (
      sum + calculateLine(item, draft?.items?.[index]).total
    ), 0));
  }
  return '';
}

function mergedRangeMap(mergedRanges = []) {
  const starts = new Map();
  const covered = new Set();
  mergedRanges.forEach((range) => {
    starts.set(`${range.min_row}-${range.min_column}`, range);
    for (let row = range.min_row; row <= range.max_row; row += 1) {
      for (let column = range.min_column; column <= range.max_column; column += 1) {
        if (row !== range.min_row || column !== range.min_column) {
          covered.add(`${row}-${column}`);
        }
      }
    }
  });
  return { starts, covered };
}

export default function BOQSheet({
  tender,
  boq,
  editable = false,
  draft,
  onItemChange,
  onDownload,
  canEdit = false,
  onEdit,
  editLoading = false,
  onSave,
  saveLabel = 'Save',
  saving = false,
  saveMessage = '',
  saveError = '',
  infoMessage = '',
  onCancel,
  downloadUrl,
  downloadFilename,
  downloading = false,
  downloadError = '',
  loading = false,
  loadError = '',
  onClose,
}) {
  const sheet = boq?.sheet;
  const ranges = mergedRangeMap(sheet?.merged_ranges);
  const itemCount = boq?.items?.length || 0;

  function renderCell(row, rowIndex, columnIndex) {
    const rowNumber = rowIndex + 1;
    const columnNumber = columnIndex + 1;
    const address = `${rowNumber}-${columnNumber}`;
    if (ranges.covered.has(address)) return null;

    const range = ranges.starts.get(address);
    const itemIndex = rowNumber - 13;
    const itemEditable = editable && itemIndex >= 0 && itemIndex < itemCount;
    const field = editableColumns[columnNumber];
    const configured = field === 'bidder_rate'
      || (field === 'adjustment_type' && boq.pricing_fields?.includes('adjustment_amount'))
      || boq.pricing_fields?.includes(field);
    const bidderInputCell = itemIndex >= 0 && itemIndex < itemCount && configured;
    const cellClass = [
      'boq-sheet-cell',
      rowNumber === 1 ? 'boq-sheet-cell--title' : '',
      rowNumber === 10 ? 'boq-sheet-cell--types' : '',
      rowNumber === 11 ? 'boq-sheet-cell--header' : '',
      rowNumber === 12 ? 'boq-sheet-cell--number' : '',
      bidderInputCell ? 'boq-sheet-cell--input' : '',
    ].filter(Boolean).join(' ');
    const itemDraft = draft?.items?.[itemIndex] || {};
    let value = workbookCellValue(row[columnIndex], rowNumber, columnNumber, boq, draft);
    if (bidderInputCell && !itemEditable) {
      if (field === 'adjustment_type') {
        value = itemDraft.charges?.adjustment_amount
          ? itemDraft.adjustment_type === 'deduction' ? 'Less(-)' : 'Excess(+)'
          : '';
      } else {
        value = field === 'bidder_rate'
          ? itemDraft.bidder_rate ?? ''
          : itemDraft.charges?.[field] ?? '';
      }
    }

    if (itemEditable && configured) {
      const inputValue = field === 'bidder_rate'
        ? itemDraft.bidder_rate ?? ''
        : field === 'adjustment_type'
          ? itemDraft.adjustment_type === 'deduction' ? 'Less(-)' : 'Excess(+)'
          : itemDraft.charges?.[field] ?? '';
      return (
        <td
          key={address}
          className={cellClass}
          colSpan={range ? range.max_column - range.min_column + 1 : undefined}
          rowSpan={range ? range.max_row - range.min_row + 1 : undefined}
        >
          {field === 'adjustment_type' ? (
            <select
              aria-label={`Adjustment direction for BOQ item ${itemIndex + 1}`}
              value={inputValue}
              disabled={!boq.pricing_fields?.includes('adjustment_amount')}
              onChange={(event) => onItemChange(itemIndex, field, event.target.value === 'Less(-)' ? 'deduction' : 'addition')}
            >
              <option value="Excess(+)">Excess(+)</option>
              <option value="Less(-)">Less(-)</option>
            </select>
          ) : (
            <input
              type="number"
              min="0"
              max={field === 'gst_percent' ? '100' : undefined}
              step="0.01"
              aria-label={`${field.replaceAll('_', ' ')} for BOQ item ${itemIndex + 1}`}
              value={inputValue}
              disabled={!onItemChange}
              onChange={(event) => onItemChange(itemIndex, field, event.target.value)}
            />
          )}
        </td>
      );
    }

    return (
      <td
        key={address}
        className={cellClass}
        colSpan={range ? range.max_column - range.min_column + 1 : undefined}
        rowSpan={range ? range.max_row - range.min_row + 1 : undefined}
        title={typeof value === 'string' && value.startsWith('=') ? value : undefined}
      >
        {value}
      </td>
    );
  }

  const content = (
    <section className={`boq-sheet-window${onClose ? ' boq-sheet-window--modal' : ' boq-sheet-window--inline'}`} role={onClose ? 'dialog' : undefined} aria-modal={onClose ? 'true' : undefined} aria-labelledby="boq-sheet-title">
      <header className="boq-sheet-toolbar">
        <div>
          <span>NLETA tender workbook · {sheet?.name || 'BoQ1'}</span>
          <strong id="boq-sheet-title">{tender?.tender_title || tender?.title || 'Bill of Quantities'}</strong>
        </div>
        <div className="boq-sheet-toolbar-actions">
          {onDownload ? (
            <button type="button" onClick={onDownload} disabled={downloading}>
              <FiDownload aria-hidden="true" /> {downloading ? 'Preparing…' : 'Download Excel'}
            </button>
          ) : downloadUrl ? (
            <a href={apiFileUrl(downloadUrl)} download={downloadFilename || `${tender?.tender_reference || tender?.tenderNo || 'tender'}-BOQ.xlsx`}>
              <FiDownload aria-hidden="true" /> Download Excel
            </a>
          ) : null}
          {canEdit && !editable && onEdit && (
            <button type="button" onClick={onEdit} disabled={editLoading}>
              {editLoading ? 'Loading…' : 'Edit'}
            </button>
          )}
          {editable && onSave && (
            <button type="button" onClick={onSave} disabled={saving}>
              {saving ? 'Saving…' : saveLabel}
            </button>
          )}
          {editable && onCancel && (
            <button type="button" onClick={onCancel} disabled={saving}>Cancel</button>
          )}
          {onClose && <button type="button" className="boq-sheet-close" onClick={onClose} aria-label="Close BOQ"><FiX /></button>}
        </div>
      </header>
      {(downloadError || saveError || saveMessage || infoMessage) && (
        <div className="boq-sheet-notices">
          {downloadError && <p className="boq-sheet-error" role="alert">{downloadError}</p>}
          {saveError && <p className="boq-sheet-error" role="alert">{saveError}</p>}
          {saveMessage && <p className="boq-sheet-save-message" role="status">{saveMessage}</p>}
          {infoMessage && <p className="boq-sheet-info-message">{infoMessage}</p>}
        </div>
      )}
      <div className="boq-sheet-scroll" role="region" aria-label={`${sheet?.name || 'BOQ'} spreadsheet`}>
        {sheet?.rows?.length ? (
          <table className="boq-sheet-table">
            <colgroup>
              {Array.from({ length: sheet.max_column }, (_, index) => {
                const workbookWidth = Number(sheet.column_widths?.[String(index + 1)]) || 10;
                return <col key={index} style={{ width: `${Math.max(64, workbookWidth * 7)}px` }} />;
              })}
            </colgroup>
            <tbody>
              {sheet.rows.map((row, rowIndex) => (
                <tr key={rowIndex} className={rowIndex === 0 ? 'boq-sheet-row--title' : ''}>
                  {row.map((_, columnIndex) => renderCell(row, rowIndex, columnIndex))}
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="boq-sheet-unavailable">
            {loading ? 'Loading the generated workbook…' : loadError || 'The generated workbook sheet could not be loaded. Please try again.'}
          </div>
        )}
      </div>
      <footer className="boq-sheet-footer">
        <span className="boq-sheet-tab" aria-current="page">{sheet?.name || 'BoQ1'}</span>
        <span>{editable
          ? 'Only highlighted bidder quotation fields are editable. Tender item details remain locked.'
          : 'Read-only tender workbook. Bidder quotation values are not shown here.'}</span>
      </footer>
    </section>
  );

  if (!onClose) return content;
  return (
    <div className="boq-sheet-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget) onClose();
    }}>
      {content}
    </div>
  );
}
