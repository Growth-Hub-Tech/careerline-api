import { useEffect, useId, useRef, useState, type KeyboardEvent, type ReactNode } from 'react';

export interface MenuItem {
  readonly id: string;
  readonly label: string;
  readonly onSelect: () => void;
  readonly disabled?: boolean;
  readonly tone?: 'default' | 'danger';
}

interface MenuProps {
  /** What the button shows */
  readonly label: ReactNode;
  /** The button's accessible name when label is only an icon */
  readonly buttonLabel?: string;
  readonly items: readonly MenuItem[];
  readonly align?: 'start' | 'end';
  readonly buttonClassName?: string;
}

// WAI-ARIA menu button: Enter, Space or the arrows open it; arrows, Home and End move;
// Escape closes it and returns focus to the button; Tab or a click outside closes it
export const Menu = ({
  label,
  buttonLabel,
  items,
  align = 'start',
  buttonClassName = '',
}: MenuProps) => {
  const menuId = useId();
  const [active, setActive] = useState<number | null>(null);
  const button = useRef<HTMLButtonElement>(null);
  const root = useRef<HTMLDivElement>(null);
  const itemRefs = useRef<(HTMLButtonElement | null)[]>([]);
  const isOpen = active !== null;
  const enabled = items.flatMap((item, index) => (item.disabled ? [] : [index]));

  useEffect(() => {
    if (active !== null) itemRefs.current[active]?.focus();
  }, [active]);

  useEffect(() => {
    if (!isOpen) return;
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setActive(null);
    };
    document.addEventListener('pointerdown', onPointerDown);
    return () => document.removeEventListener('pointerdown', onPointerDown);
  }, [isOpen]);

  const open = (at: 'first' | 'last') => {
    const index = at === 'first' ? enabled[0] : enabled.at(-1);
    if (index !== undefined) setActive(index);
  };

  const close = (refocus: boolean) => {
    setActive(null);
    if (refocus) button.current?.focus();
  };

  const onButtonKeyDown = (event: KeyboardEvent<HTMLButtonElement>) => {
    if (['ArrowDown', 'Enter', ' '].includes(event.key)) {
      event.preventDefault();
      open('first');
    } else if (event.key === 'ArrowUp') {
      event.preventDefault();
      open('last');
    }
  };

  const onMenuKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const position = enabled.indexOf(active ?? -1);
    const last = enabled.length - 1;
    const moves: Record<string, number> = {
      ArrowDown: position >= last ? 0 : position + 1,
      ArrowUp: position <= 0 ? last : position - 1,
      Home: 0,
      End: last,
    };
    if (event.key === 'Escape') {
      event.preventDefault();
      close(true);
    } else if (event.key === 'Tab') {
      close(false);
    } else if (moves[event.key] !== undefined) {
      event.preventDefault();
      setActive(enabled[moves[event.key] ?? 0] ?? null);
    }
  };

  const choose = (item: MenuItem) => {
    close(true);
    item.onSelect();
  };

  return (
    <div ref={root} className="relative inline-block">
      <button
        ref={button}
        type="button"
        aria-haspopup="menu"
        aria-expanded={isOpen}
        aria-controls={isOpen ? menuId : undefined}
        aria-label={buttonLabel}
        onClick={() => (isOpen ? close(false) : open('first'))}
        onKeyDown={onButtonKeyDown}
        className={`focus-ring inline-flex items-center gap-2 rounded-lg px-3 py-2 text-[14px] font-medium text-fg hover:bg-surface-muted ${buttonClassName}`}
      >
        {label}
      </button>
      {isOpen && (
        <div
          id={menuId}
          role="menu"
          aria-label={buttonLabel ?? (typeof label === 'string' ? label : undefined)}
          tabIndex={-1}
          onKeyDown={onMenuKeyDown}
          className={`absolute z-30 mt-1 min-w-44 rounded-xl border border-line bg-surface-raised p-1 shadow-popover ${
            align === 'end' ? 'right-0' : 'left-0'
          }`}
        >
          {items.map((item, index) => (
            <button
              key={item.id}
              ref={(node) => {
                itemRefs.current[index] = node;
              }}
              type="button"
              role="menuitem"
              tabIndex={-1}
              disabled={item.disabled}
              aria-disabled={item.disabled}
              onClick={() => choose(item)}
              className={`focus-ring flex w-full rounded-lg px-3 py-2 text-left text-[14px] hover:bg-surface-muted focus:bg-surface-muted disabled:opacity-50 ${
                item.tone === 'danger' ? 'text-danger' : 'text-fg'
              }`}
            >
              {item.label}
            </button>
          ))}
        </div>
      )}
    </div>
  );
};
