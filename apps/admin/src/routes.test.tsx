import { isValidElement } from 'react';
import type { RouteObject } from 'react-router-dom';
import { RequireAdmin } from './components/RequireAdmin';
import { routes } from './routes';

// Every page with whether an admin session guards it
const pagesOf = (list: readonly RouteObject[], guarded = false): [string, boolean][] =>
  list.flatMap((route) => {
    const inside =
      guarded || (isValidElement(route.element) && route.element.type === RequireAdmin);
    const own: [string, boolean][] =
      route.path || route.index ? [[route.path ?? '(index)', inside]] : [];
    return [...own, ...pagesOf(route.children ?? [], inside)];
  });

describe('admin routes', () => {
  it('guard every page but sign-in with an admin session', () => {
    const open = pagesOf(routes)
      .filter(([, guarded]) => !guarded)
      .map(([path]) => path);
    expect(open).toEqual(['/sign-in']);
  });
});
