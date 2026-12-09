import { useSyncExternalStore } from 'react';
import { USER_STORAGE_KEY } from '@careerline/shared';

// The website remembers who is signed in under USER_STORAGE_KEY, as { state: { user } } (zustand
// persist). It holds a name and email, never a token: the session itself is an HttpOnly cookie.
export const isSignedIn = (storage: Pick<Storage, 'getItem'>): boolean => {
  try {
    const stored: unknown = JSON.parse(storage.getItem(USER_STORAGE_KEY) ?? 'null');
    return (
      typeof stored === 'object' &&
      stored !== null &&
      'state' in stored &&
      typeof stored.state === 'object' &&
      stored.state !== null &&
      'user' in stored.state &&
      Boolean(stored.state.user)
    );
  } catch {
    return false;
  }
};

/**
 * A classic script for the marketing pages' <head>: it runs before anything is drawn and sends a
 * signed-in visitor to the website. If their session has expired, the website clears the store and
 * shows sign-in, so this never loops.
 */
export const signedInRedirectScript = (target: string) =>
  `(function(){try{var s=JSON.parse(localStorage.getItem(${JSON.stringify(USER_STORAGE_KEY)})||'null');` +
  `if(s&&s.state&&s.state.user)location.replace(${JSON.stringify(target)});}catch(e){}})();\n`;

const subscribe = (onChange: () => void) => {
  window.addEventListener('storage', onChange);
  return () => window.removeEventListener('storage', onChange);
};

/** Signed in on this browser (false while prerendering and hydrating, then the real value) */
export const useSignedIn = () =>
  useSyncExternalStore(
    subscribe,
    () => isSignedIn(window.localStorage),
    () => false,
  );
