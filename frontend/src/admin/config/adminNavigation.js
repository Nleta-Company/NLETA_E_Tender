import {
  FiCheckSquare,
  FiCreditCard,
  FiEye,
  FiFileText,
  FiFolder,
  FiGrid,
  FiHelpCircle,
  FiSettings,
  FiUsers,
  FiSearch,
} from 'react-icons/fi';

export const adminNavigationSections = [
  {
    key: 'profile',
    label: 'Dashboard',
    route: '/admin',
    icon: FiGrid,
    items: [
      { label: 'Overview', to: '/admin', icon: FiGrid, end: true },
    ],
  },
  {
    key: 'tender-management',
    label: 'Tender Administration',
    route: '/admin/tenders',
    icon: FiFileText,
    items: [
      { label: 'Manage All Tenders', to: '/admin/tenders', icon: FiFolder },
      { label: 'Tender Amendments', to: '/admin/amendments', icon: FiFileText },
      { label: 'Tender Publication Review', to: '/admin/publications', icon: FiEye },
    ],
  },
  {
    key: 'bid-management',
    label: 'Bid & Payment Oversight',
    route: '/admin/bids',
    icon: FiCheckSquare,
    items: [
      { label: 'Bid Monitoring', to: '/admin/bids', icon: FiSearch },
      { label: 'Payment Verification', to: '/admin/payments', icon: FiCreditCard },
      { label: 'Approvals', to: '/admin/approvals', icon: FiCheckSquare },
    ],
  },
  {
    key: 'records-support',
    label: 'User & Records Administration',
    route: '/admin/organisations',
    icon: FiFolder,
    items: [
      { label: 'Manage Organisations', to: '/admin/organisations', icon: FiUsers },
      { label: 'Manage Investors', to: '/admin/investors', icon: FiUsers },
      { label: 'Complaints & Disputes', to: '/admin/complaints', icon: FiHelpCircle },
      { label: 'Reports & Analytics', to: '/admin/reports', icon: FiFileText },
      { label: 'Audit Logs', to: '/admin/audit-logs', icon: FiFileText },
    ],
  },
  {
    key: 'settings',
    label: 'System Configuration',
    route: '/admin/settings',
    icon: FiSettings,
    items: [
      { label: 'Platform Settings', to: '/admin/settings', icon: FiSettings },
    ],
  },
];

export const adminNavigationHindi = {
  Dashboard: 'डैशबोर्ड',
  Overview: 'अवलोकन',
  'Tender Administration': 'निविदा प्रशासन',
  'Manage All Tenders': 'सभी निविदाएँ प्रबंधित करें',
  'Tender Amendments': 'निविदा संशोधन',
  'Tender Publication Review': 'निविदा प्रकाशन समीक्षा',
  'Bid & Payment Oversight': 'बोली और भुगतान निगरानी',
  'Bid Monitoring': 'बोली निगरानी',
  'Payment Verification': 'भुगतान सत्यापन',
  Approvals: 'अनुमोदन',
  'User & Records Administration': 'उपयोगकर्ता और रिकॉर्ड प्रशासन',
  'Manage Organisations': 'संगठन प्रबंधित करें',
  'Manage Investors': 'निवेशक प्रबंधित करें',
  'Complaints & Disputes': 'शिकायतें और विवाद',
  'Reports & Analytics': 'रिपोर्ट और विश्लेषण',
  'Audit Logs': 'ऑडिट लॉग',
  'System Configuration': 'सिस्टम कॉन्फ़िगरेशन',
  'Platform Settings': 'प्लेटफ़ॉर्म सेटिंग्स',
};

export function getAdminSectionForPath(pathname, locationState = {}) {
  const requestedSection = locationState?.adminSection;
  if (adminNavigationSections.some((section) => section.key === requestedSection)) return requestedSection;
  if (pathname === '/admin') return 'profile';
  if (pathname.startsWith('/admin/tenders')
    || pathname.startsWith('/admin/amendments')
    || pathname.startsWith('/admin/publications')) return 'tender-management';
  if (pathname.startsWith('/admin/bids')
    || pathname.startsWith('/admin/payments')
    || pathname.startsWith('/admin/approvals')
    || pathname.startsWith('/admin/verifications')) return 'bid-management';
  if (pathname.startsWith('/admin/organisations')
    || pathname.startsWith('/admin/investors')
    || pathname.startsWith('/admin/complaints')
    || pathname.startsWith('/admin/reports')
    || pathname.startsWith('/admin/audit-logs')) return 'records-support';
  if (pathname.startsWith('/admin/settings')) return 'settings';
  return 'profile';
}
