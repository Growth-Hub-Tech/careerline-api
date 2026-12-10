import { useEffect, useRef, useState } from 'react';
import { LuMenu, LuX } from 'react-icons/lu';
import logo from '../../assets/careerline.png';

interface NavItem {
  readonly label: string;
  readonly path: string;
}

const TAKE_TEST_PATH = '/sign-up';

const NAV_ITEMS: readonly NavItem[] = [
  { label: 'For Individuals', path: '/for-individuals' },
  { label: 'For Organizations', path: '/for-organizations' },
  { label: 'For Recruiters', path: '/for-recruiters' },
  { label: 'How it works', path: '/how-it-works' },
];

const linkBase =
  'flex items-center gap-1 rounded-md text-[15px] font-medium transition-colors focus-ring';

interface SiteHeaderProps {
  /** The page's path, to mark its link as current */
  readonly currentPath: string;
  /** Someone is signed in on this browser: offer their dashboard instead of logging in */
  readonly signedIn: boolean;
}

// The public site's header, shared by the landing pages and the website's public pages. Links
// are plain anchors: the two apps share one address, so every link may cross from one to the other.
export const SiteHeader = ({ currentPath, signedIn }: SiteHeaderProps) => {
  const account = signedIn
    ? { label: 'Go to dashboard', path: '/dashboard' }
    : { label: 'Log in', path: '/sign-in' };
  const [isMenuOpen, setIsMenuOpen] = useState(false);
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setIsMenuOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    document.body.style.overflow = isMenuOpen ? 'hidden' : '';
    return () => {
      document.body.style.overflow = '';
    };
  }, [isMenuOpen]);

  return (
    <nav
      ref={navRef}
      aria-label="Main"
      className="sticky top-0 z-50 w-full border-b-2 border-[#F2F4F7] bg-white/95 backdrop-blur"
    >
      <div className="mx-auto w-full max-w-[1440px] px-5 sm:px-6 lg:px-8">
        <div className="mx-auto grid h-20 w-full max-w-[1280px] grid-cols-[1fr_auto] items-center lg:grid-cols-[1fr_auto_1fr]">
          <a
            href="/"
            className="flex h-full items-center justify-self-start self-center rounded-md focus-ring"
            aria-label="CareerLine AI home"
          >
            <img
              src={logo}
              alt=""
              decoding="async"
              className="block h-5 w-auto max-w-full object-contain object-center [image-rendering:-webkit-optimized-contrast] min-[400px]:h-6 sm:h-8"
            />
          </a>

          <ul className="hidden items-center gap-10 lg:flex">
            {NAV_ITEMS.map((item) => {
              const active = item.path === currentPath;
              return (
                <li key={item.path}>
                  <a
                    href={item.path}
                    aria-current={active ? 'page' : undefined}
                    className={`${linkBase} ${active ? 'text-[#6C5CCF]' : 'text-[#4A4560] hover:text-[#6C5CCF]'}`}
                  >
                    {item.label}
                  </a>
                </li>
              );
            })}
          </ul>

          <div className="hidden items-center justify-self-end gap-6 lg:flex">
            <a
              href={account.path}
              className={`${linkBase} whitespace-nowrap text-[#1a1a2e] hover:text-[#6C5CCF]`}
            >
              {account.label}
            </a>
            <a
              href={TAKE_TEST_PATH}
              className="whitespace-nowrap rounded-full bg-indigo-600 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-indigo-700 focus-ring"
            >
              Take a test
            </a>
          </div>

          {/* Mobile: Take a test + menu button sit together in the header */}
          <div className="flex items-center justify-self-end gap-2 lg:hidden">
            <a
              href={TAKE_TEST_PATH}
              className="flex h-[30px] items-center whitespace-nowrap rounded-xl bg-[#6C5CCF] px-4 text-base font-semibold text-white transition-colors hover:bg-[#5B4CBF] focus-ring"
            >
              Take a test
            </a>
            <button
              type="button"
              className="rounded-md p-1 text-[#1a1a2e] focus-ring"
              aria-label={isMenuOpen ? 'Close menu' : 'Open menu'}
              aria-expanded={isMenuOpen}
              aria-controls="mobile-menu"
              onClick={() => setIsMenuOpen((prev) => !prev)}
            >
              {isMenuOpen ? (
                <LuX size={24} aria-hidden="true" />
              ) : (
                <LuMenu size={24} aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </div>

      {isMenuOpen && (
        <div
          id="mobile-menu"
          className="flex h-[calc(100dvh-5rem)] flex-col border-t border-[#eceef4] bg-white lg:hidden"
        >
          <ul className="flex-1 overflow-y-auto px-5 py-2 sm:px-6">
            {NAV_ITEMS.map((item) => {
              const active = item.path === currentPath;
              return (
                <li key={item.path} className="border-b border-[#eceef4]">
                  <a
                    href={item.path}
                    aria-current={active ? 'page' : undefined}
                    className={`block w-full py-4 text-base font-medium focus-ring ${
                      active ? 'text-[#6C5CCF]' : 'text-[#4A4560]'
                    }`}
                  >
                    {item.label}
                  </a>
                </li>
              );
            })}
          </ul>

          <div className="flex flex-col gap-3 border-t border-[#eceef4] px-5 py-5 sm:px-6">
            <a
              href={account.path}
              className="w-full rounded-lg border border-[#d9d5f0] px-4 py-3 text-center text-sm font-semibold text-[#1a1a2e] hover:border-[#6C5CCF] hover:text-[#6C5CCF] focus-ring"
            >
              {account.label}
            </a>
          </div>
        </div>
      )}
    </nav>
  );
};
