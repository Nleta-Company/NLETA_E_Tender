import { useEffect, useState } from 'react';
import { FiSearch } from 'react-icons/fi';

const dropdownArrow = <img className="down-arrow" src="/angle-arrow-down.png" alt="" aria-hidden="true" />;

export default function FilterBar({ filters, onFiltersChange }) {
  const [search, setSearch] = useState(filters.search || '');

  useEffect(() => setSearch(filters.search || ''), [filters.search]);

  function submitSearch(event) {
    event.preventDefault();
    onFiltersChange({ ...filters, search: search.trim() });
  }

  function updateFilter(field, value) {
    onFiltersChange({ ...filters, [field]: value });
  }

  function clearFilters() {
    setSearch('');
    onFiltersChange({ tenderType: '', status: '', category: '', search: '' });
  }

  return (
    <section className="filter-section" aria-label="Tender filters">
      <form className="shell filter-inner" onSubmit={submitSearch}>
        <span className="filter-label">Filter by:</span>
        <label className="filter-select">
          <select value={filters.tenderType} onChange={(event) => updateFilter('tenderType', event.target.value)} aria-label="Filter by tender type">
            <option value="" disabled>Tender type</option>
            <option>Open Tender</option><option>RWA Tender</option><option>Government Tender</option>
          </select>{dropdownArrow}
        </label>
        <label className="filter-select">
          <select value={filters.status} onChange={(event) => updateFilter('status', event.target.value)} aria-label="Filter by tender status">
            <option value="" disabled>Tender status</option>
            <option value="open">Open for bidding</option><option value="upcoming">Upcoming</option><option value="closed">Closed</option><option value="awarded">Awarded</option>
          </select>{dropdownArrow}
        </label>
        <label className="filter-select">
          <select value={filters.category} onChange={(event) => updateFilter('category', event.target.value)} aria-label="Filter by work category">
            <option value="" disabled>Work category</option>
            <option>Lift Installation</option>
            <option>Lift AMC</option>
            <option>Escalator</option>
            <option>Modernization</option>
            <option>Safety Audit</option>
            <option>Car Stacker</option>
            <option>Scissor Lift</option>
            <option>Hydraulic Lift</option>
            <option>Moving Walk</option>
            <option>Travelator</option>
          </select>{dropdownArrow}
        </label>
        <div className="search-field">
          <input id="tender-search-input" value={search} onChange={(event) => setSearch(event.target.value)} aria-label="Search tenders" placeholder="Search title, tender number, organisation..." />
          <button type="submit" aria-label="Submit search"><FiSearch /></button>
        </div>
        <button type="button" className="filter-clear" onClick={clearFilters}>Clear filters</button>
      </form>
    </section>
  );
}
