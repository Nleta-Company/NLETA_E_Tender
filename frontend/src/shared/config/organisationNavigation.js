import {
  FiBell,
  FiBriefcase,
  FiChevronDown,
  FiFileText,
  FiFolder,
  FiHelpCircle,
  FiHome,
  FiSettings,
  FiUser,
  FiX,
} from 'react-icons/fi';

export const organisationNavigationSections = [
  {
    key: 'profile',
    label: 'Profile',
    route: '/organisation',
    icon: FiUser,
    items: [
      { label: 'Home / Dashboard', to: '/organisation', icon: FiHome, end: true },
      { label: 'Organisation Profile', to: '/organisation/profile', icon: FiUser },
    ],
  },
  {
    key: 'tender-management',
    label: 'Tender Management',
    route: '/organisation/tenders',
    icon: FiFileText,
    items: [
      { label: 'Create New Tender', to: '/organisation/tenders/create', icon: FiFileText },
      { label: 'Payment & Verification', to: '/organisation/payment', icon: FiBriefcase },
      { label: 'My Tenders', to: '/organisation/tenders', icon: FiFolder, end: true },
      { label: 'Publication Status', to: '/organisation/publication', icon: FiChevronDown },
      { label: 'Corrigendum', to: '/organisation/amendments', icon: FiFileText },
      { label: 'Cancellation', to: '/organisation/cancellation', icon: FiX },
    ],
  },
  {
    key: 'bid-management',
    label: 'Bid Management',
    route: '/organisation/bids',
    icon: FiBriefcase,
    items: [
      { label: 'Received Bids', to: '/organisation/bids', icon: FiFolder },
      { label: 'Technical Evaluation', to: '/organisation/technical-evaluation', icon: FiFileText },
      { label: 'Clarifications', to: '/organisation/clarifications', icon: FiHelpCircle },
      { label: 'Financial Evaluation', to: '/organisation/financial-evaluation', icon: FiBriefcase },
      { label: 'Tender Award', to: '/organisation/award', icon: FiBriefcase },
      { label: 'Contract & Work Tracking', to: '/organisation/contracts', icon: FiFolder },
    ],
  },
  {
    key: 'records-support',
    label: 'Records & Support',
    route: '/organisation/reports',
    icon: FiFolder,
    items: [
      { label: 'Reports & Documents', to: '/organisation/reports', icon: FiFileText },
      { label: 'Notifications', to: '/organisation/notifications', icon: FiBell },
      { label: 'Help & Support', to: '/organisation/help', icon: FiHelpCircle },
    ],
  },
  {
    key: 'settings',
    label: 'Settings',
    route: '/organisation/settings',
    icon: FiSettings,
    items: [
      { label: 'Account Settings', to: '/organisation/settings', icon: FiSettings },
    ],
  },
];

export const organisationNavigationHindi = {
  Profile: 'प्रोफ़ाइल',
  'Home / Dashboard': 'होम / डैशबोर्ड',
  'Organisation Profile': 'संगठन प्रोफ़ाइल',
  'Tender Management': 'निविदा प्रबंधन',
  'Create New Tender': 'नई निविदा बनाएँ',
  'Payment & Verification': 'भुगतान और सत्यापन',
  'My Tenders': 'मेरी निविदाएँ',
  'Publication Status': 'प्रकाशन स्थिति',
  Corrigendum: 'शुद्धिपत्र',
  Cancellation: 'निरस्तीकरण',
  'Bid Management': 'बोली प्रबंधन',
  'Received Bids': 'प्राप्त बोलियाँ',
  'Technical Evaluation': 'तकनीकी मूल्यांकन',
  Clarifications: 'स्पष्टीकरण',
  'Financial Evaluation': 'वित्तीय मूल्यांकन',
  'Tender Award': 'निविदा आवंटन',
  'Contract & Work Tracking': 'अनुबंध और कार्य प्रगति',
  'Records & Support': 'रिकॉर्ड और सहायता',
  'Reports & Documents': 'रिपोर्ट और दस्तावेज़',
  Notifications: 'सूचनाएँ',
  'Help & Support': 'सहायता',
  Settings: 'सेटिंग्स',
  'Account Settings': 'खाता सेटिंग्स',
};

export function getOrganisationSectionForPath(pathname) {
  if (pathname.startsWith('/organisation/settings')) return 'settings';
  if (pathname.startsWith('/organisation/profile')) return 'profile';
  if (pathname.startsWith('/organisation/tenders')
    || pathname.startsWith('/organisation/payment')
    || pathname.startsWith('/organisation/publication')
    || pathname.startsWith('/organisation/amendments')
    || pathname.startsWith('/organisation/cancellation')) return 'tender-management';
  if (pathname.startsWith('/organisation/bids')
    || pathname.startsWith('/organisation/technical-evaluation')
    || pathname.startsWith('/organisation/financial-evaluation')
    || pathname.startsWith('/organisation/award')
    || pathname.startsWith('/organisation/contracts')
    || pathname.startsWith('/organisation/clarifications')) return 'bid-management';
  if (pathname.startsWith('/organisation/reports')
    || pathname.startsWith('/organisation/notifications')
    || pathname.startsWith('/organisation/help')) return 'records-support';
  return 'profile';
}
