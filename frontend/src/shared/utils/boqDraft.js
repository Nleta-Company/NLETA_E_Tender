export function createBoqDraft(boq, saved = {}) {
  if (!boq) return null;
  return {
    items: boq.items.map((_, index) => {
      const savedItem = saved.items?.[index] || {};
      return {
        bidder_rate: savedItem.bidder_rate ?? '',
        charges: Object.fromEntries(
          (boq.pricing_fields || []).map((field) => [
            field,
            savedItem.charges?.[field] ?? '',
          ]),
        ),
        ...(boq.pricing_fields?.includes('adjustment_amount')
          ? { adjustment_type: savedItem.adjustment_type || 'addition' }
          : {}),
      };
    }),
    remarks: saved.remarks || '',
  };
}

export function updateBoqDraftItem(draft, index, field, value) {
  if (!draft) return draft;
  return {
    ...draft,
    items: draft.items.map((item, itemIndex) => {
      if (itemIndex !== index) return item;
      if (field === 'bidder_rate' || field === 'adjustment_type') {
        return { ...item, [field]: value };
      }
      return {
        ...item,
        charges: { ...item.charges, [field]: value },
      };
    }),
  };
}
