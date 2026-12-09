// Build-time settings (VITE_*, listed in turbo.json). Unset values are '' (a contact card with no
// value is hidden). Set the same VITE_CONTACT_* on the landing site as on the website.
const setting = (value: string | undefined) => value?.trim() ?? '';

export const config = {
  contact: {
    email: setting(import.meta.env.VITE_CONTACT_EMAIL as string | undefined),
    phone: setting(import.meta.env.VITE_CONTACT_PHONE as string | undefined),
    address: setting(import.meta.env.VITE_CONTACT_ADDRESS as string | undefined),
  },
} as const;
