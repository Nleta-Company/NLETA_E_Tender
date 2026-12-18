import {
  FiBell,
  FiBriefcase,
  FiClipboard,
  FiCreditCard,
  FiFileText,
  FiFolder,
  FiHelpCircle,
  FiHome,
  FiSearch,
  FiStar,
  FiUser,
} from 'react-icons/fi';

export const investorNavigationSections = [
  {
    key: 'profile',
    label: 'Profile',
    route: '/investor',
    icon: FiUser,
    items: [
      { label: 'Dashboard', to: '/investor', icon: FiHome, end: true },
      { label: 'Company Profile', to: '/investor/profile', icon: FiUser },
    ],
  },
  {
    key: 'tender-management',
    label: 'Tender Management',
    route: '/investor/tenders',
    icon: FiFileText,
    items: [
      { label: 'Browse Tenders', to: '/investor/tenders', icon: FiSearch },
      { label: 'Saved Tenders', to: '/investor/saved', icon: FiStar },
      { label: 'Payments', to: '/investor/payments', icon: FiCreditCard },
    ],
  },
  {
    key: 'bid-management',
    label: 'Bid Management',
    route: '/investor/applications',
    icon: FiBriefcase,
    items: [
      { label: 'My Applications', to: '/investor/applications', icon: FiFolder },
      { label: 'Bid Status & History', to: '/investor/history', icon: FiClipboard },
      { label: 'Awarded Tenders', to: '/investor/awards', icon: FiBriefcase },
      { label: 'Contracts & Work Orders', to: '/investor/contracts', icon: FiFolder },
    ],
  },
  {
    key: 'records-support',
    label: 'Records & Support',
    route: '/investor/clarifications',
    icon: FiFolder,
    items: [
      { label: 'Clarifications', to: '/investor/clarifications', icon: FiHelpCircle },
      { label: 'Corrigendum & Updates', to: '/investor/corrigendum', icon: FiClipboard },
      { label: 'Help & Support', to: '/investor/support', icon: FiHelpCircle },
    ],
  },
  {
    key: 'settings',
    label: 'Settings',
    route: '/investor/notifications',
    icon: FiBell,
    items: [
      { label: 'Notifications', to: '/investor/notifications', icon: FiBell },
    ],
  },
];

export const investorNavigationHindi = {
  Profile: 'प्रोफ़ाइल',
  Dashboard: 'डैशबोर्ड',
  'Company Profile': 'कंपनी प्रोफ़ाइल',
  'Tender Management': 'निविदा प्रबंधन',
  'Browse Tenders': 'निविदाएँ देखें',
  'Saved Tenders': 'सहेजी गई निविदाएँ',
  Payments: 'भुगतान',
  'Bid Management': 'बोली प्रबंधन',
  'My Applications': 'मेरे आवेदन',
  'Bid Status & History': 'बोली स्थिति और इतिहास',
  'Awarded Tenders': 'आवंटित निविदाएँ',
  'Contracts & Work Orders': 'अनुबंध और कार्य आदेश',
  'Records & Support': 'रिकॉर्ड और सहायता',
  Clarifications: 'स्पष्टीकरण',
  'Corrigendum & Updates': 'शुद्धिपत्र और अपडेट',
  'Help & Support': 'सहायता',
  Settings: 'सेटिंग्स',
  Notifications: 'सूचनाएँ',
};

export function getInvestorSectionForPath(pathname, locationState = {}) {
  if (locationState?.returnTo === '/investor/applications'
    || locationState?.parentReturnTo === '/investor/applications') return 'bid-management';
  if (pathname === '/investor' || pathname.startsWith('/investor/profile')) return 'profile';
  if (pathname.startsWith('/investor/tenders/')) {
    return /\/(apply|boq\/edit)\/?$/.test(pathname) ? 'bid-management' : 'tender-management';
  }
  if (pathname.startsWith('/investor/applications')
    || pathname.startsWith('/investor/history')
    || pathname.startsWith('/investor/awards')
    || pathname.startsWith('/investor/contracts')) return 'bid-management';
  if (pathname.startsWith('/investor/clarifications')
    || pathname.startsWith('/investor/corrigendum')
    || pathname.startsWith('/investor/support')) return 'records-support';
  if (pathname.startsWith('/investor/notifications')) return 'settings';
  if (pathname.startsWith('/investor/tenders')
    || pathname.startsWith('/investor/saved')
    || pathname.startsWith('/investor/payments')) return 'tender-management';
  return 'profile';
}
