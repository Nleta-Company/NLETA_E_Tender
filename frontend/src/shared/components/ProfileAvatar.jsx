import { useEffect, useState } from 'react';

export default function ProfileAvatar({
  imageKey = '',
  imageUrl = '',
  imageVersion = '',
  loadImage,
  name,
  className,
  imageClassName = 'profile-avatar-image',
  fallback,
}) {
  const [resolvedImageUrl, setResolvedImageUrl] = useState('');
  const [imageUnavailable, setImageUnavailable] = useState(false);

  useEffect(() => {
    let active = true;
    let objectUrl = '';
    setResolvedImageUrl('');
    setImageUnavailable(false);

    if (imageUrl) {
      setResolvedImageUrl(imageUrl);
      return undefined;
    }
    if (!imageKey || !loadImage) return undefined;

    async function resolveImage() {
      try {
        const image = await loadImage(imageKey);
        if (!active) return;
        if (image instanceof Blob) {
          objectUrl = URL.createObjectURL(image);
          setResolvedImageUrl(objectUrl);
        } else if (typeof image === 'string' && image) {
          setResolvedImageUrl(image);
        } else {
          setImageUnavailable(true);
        }
      } catch (error) {
        if (active) {
          console.error('Could not load profile avatar image.', error);
          setImageUnavailable(true);
        }
      }
    }

    resolveImage();
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [imageKey, imageUrl, imageVersion, loadImage]);

  const initials = (name || 'U').trim().charAt(0).toUpperCase() || 'U';
  return (
    <div
      className={className}
      title={imageUnavailable ? `${name || 'Profile'} image could not be loaded.` : name}
      aria-label={name || 'Profile'}
    >
      {resolvedImageUrl && !imageUnavailable
        ? <img className={imageClassName} src={resolvedImageUrl} alt={`${name || 'Profile'} image`} onError={() => setImageUnavailable(true)} />
        : (fallback || initials)}
    </div>
  );
}
