import { useCallback } from 'react';
import ProfileAvatar from '../../shared/components/ProfileAvatar';
import { investorDownload, investorGet } from '../services/investorApi';

function profileImageEndpoint(endpoint, signed) {
  const isAbsolute = /^[a-z][a-z\d+.-]*:\/\//i.test(endpoint);
  const url = new URL(endpoint, window.location.origin);
  if (signed) {
    url.searchParams.set('signed', '1');
  } else {
    url.searchParams.delete('signed');
  }
  return isAbsolute ? url.toString() : `${url.pathname}${url.search}`;
}

export default function InvestorProfileAvatar({
  profile,
  name,
  className,
  imageEndpoint = '/investor/profile/image/',
  getImage = investorGet,
  downloadImage = investorDownload,
}) {
  const loadImage = useCallback(async (endpoint) => {
    const response = await getImage(profileImageEndpoint(endpoint, true));
    if (!response?.has_image) return '';
    if (response.is_local) {
      return downloadImage(profileImageEndpoint(endpoint, false));
    }
    if (typeof response.url === 'string' && response.url) return response.url;
    throw new Error('The saved profile image is unavailable.');
  }, [getImage, downloadImage]);

  return (
    <ProfileAvatar
      imageKey={profile?.has_profile_image ? imageEndpoint : ''}
      imageVersion={profile?.updated_at || ''}
      loadImage={loadImage}
      name={name}
      className={className}
      imageClassName="investor-avatar-image"
    />
  );
}
