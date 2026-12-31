export function getAttachmentExtension(attachment) {
  if (!attachment) return '';
  if (typeof attachment.file_extension === 'string' && attachment.file_extension) {
    return attachment.file_extension.toLowerCase();
  }
  const source = String(attachment.file || attachment.download_url || attachment.preview_url || '').split('?')[0];
  const match = /\.([a-z0-9]+)$/i.exec(source);
  return match ? `.${match[1].toLowerCase()}` : '';
}

export function isPdfAttachment(attachment) {
  if (!attachment) return false;
  if (typeof attachment.is_pdf === 'boolean') return attachment.is_pdf;
  const extension = getAttachmentExtension(attachment);
  return extension === '.pdf';
}

export function isBoqAttachment(attachment) {
  const category = String(attachment?.category || '').trim().toLowerCase();
  const title = String(attachment?.title || '').trim().toLowerCase();
  return category === 'boq' || title.includes('bill of quantities') || /\bboq\b/.test(title);
}

export function findBoqAttachment(attachments = []) {
  return attachments.find((item) => isBoqAttachment(item)) || null;
}

export function findNitAttachment(attachments = []) {
  const nit = attachments.find((item) => {
    const category = String(item?.category || '').trim().toLowerCase();
    const title = String(item?.title || '').trim().toLowerCase();
    return category === 'nit' || title.includes('notice inviting tender') || /\bnit\b/.test(title);
  });
  return nit || findTenderDocumentAttachment(attachments);
}

export function findTenderDocumentAttachment(attachments = []) {
  const tenderDoc = attachments.find((item) => {
    const category = String(item?.category || '').trim().toLowerCase();
    const title = String(item?.title || '').trim().toLowerCase();
    return category === 'tender document' || title.includes('tender document');
  });
  if (tenderDoc) return tenderDoc;

  const nitDoc = attachments.find((item) => {
    const category = String(item?.category || '').trim().toLowerCase();
    const title = String(item?.title || '').trim().toLowerCase();
    return category === 'nit' || title.includes('notice inviting tender') || /\bnit\b/.test(title);
  });
  if (nitDoc) return nitDoc;

  return attachments.find((item) => isPdfAttachment(item)) || attachments[0] || null;
}

export function resolveRequestedAttachment(attachments = [], docParam = '', attachmentIdParam = '') {
  if (!attachments.length) return null;
  if (attachmentIdParam) {
    const matched = attachments.find((item) => String(item.id) === String(attachmentIdParam));
    if (matched) return matched;
  }
  const normalized = String(docParam || '').trim().toLowerCase();
  if (normalized === 'boq') return findBoqAttachment(attachments) || attachments[0];
  if (normalized === 'nit') return findNitAttachment(attachments);
  return findTenderDocumentAttachment(attachments);
}

export function buildAttachmentFilename(tender, attachment, fallbackExt = '.pdf') {
  const reference = String(tender?.tender_reference || tender?.tenderNo || tender?.id || 'NLETA-Tender')
    .replace(/[^a-z0-9._-]+/gi, '-')
    .replace(/^-+|-+$/g, '');
  const title = String(attachment?.title || attachment?.category || 'Document')
    .replace(/[^a-z0-9._-]+/gi, '-')
    .replace(/^-+|-+$/g, '');
  const extension = getAttachmentExtension(attachment) || fallbackExt;
  const base = title ? `${reference}-${title}` : reference;
  return base.toLowerCase().endsWith(extension) ? base : `${base}${extension}`;
}

export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
