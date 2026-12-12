import type { FormEvent } from 'react';
import { Navigate, useNavigate } from 'react-router-dom';
import { AUTH_PATHS, AuthHeader, ORGANISATION_ROLES, ROLES } from '../Auth';
import { isIndividualType, useCurrentUser, useSignOutAndOpen, useUserStore } from '../../lib/user';
import { Button } from '@careerline/ui/Button';

// An individual account chooses how it will use CareerLine. Recruiting and team audits need an
// organisation account, which is created at sign-up, so those two only explain how to get one.
export const GetStarted = () => {
  const navigate = useNavigate();
  const user = useCurrentUser();
  const signOutAndOpen = useSignOutAndOpen();

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const chosen = new FormData(e.currentTarget).get('role');
    const role = ROLES.find((r) => r.key === chosen);
    if (!role) return;
    useUserStore.getState().chooseUserType(role.key);
    navigate(role.nextPath);
  };

  // An organisation member's role already decides their type
  if (!isIndividualType(user.userType)) {
    return <Navigate to="/dashboard" replace />;
  }

  return (
    <div className="flex min-h-dvh w-full flex-col bg-white">
      <AuthHeader />

      <main className="flex flex-1 justify-center px-5 py-12 sm:px-8 sm:py-16 lg:py-[120px]">
        <form className="w-full max-w-108" onSubmit={onSubmit}>
          <fieldset>
            <legend className="max-w-75 font-heading text-[24px] leading-tight font-bold text-slate-950 sm:text-[26px]">
              How are you planning to use Careerline?
            </legend>

            <div className="mt-8 flex flex-col gap-4">
              {ROLES.map(({ key, title, description, icon: Icon, iconClass }) => (
                <label
                  key={key}
                  className="group flex cursor-pointer items-center gap-4 rounded-xl border border-slate-200 bg-white p-4 transition-colors hover:border-indigo-300 has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50 has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-indigo-600 sm:gap-5 sm:p-5"
                >
                  <input type="radio" name="role" value={key} required className="sr-only" />
                  <span
                    className={`flex size-12 shrink-0 items-center justify-center rounded-lg ${iconClass}`}
                  >
                    <Icon size={22} aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block font-heading text-[18px] font-semibold text-slate-950">
                      {title}
                    </span>
                    <span className="mt-1 block text-[13px] leading-[1.4] text-slate-600">
                      {description}
                    </span>
                  </span>
                  <span
                    aria-hidden="true"
                    className="flex size-[22px] shrink-0 items-center justify-center rounded-full border-2 border-slate-600 transition-colors group-has-[:checked]:border-indigo-600"
                  >
                    <span className="size-2.5 scale-0 rounded-full bg-indigo-600 transition-transform group-has-[:checked]:scale-100" />
                  </span>
                </label>
              ))}
            </div>
          </fieldset>

          <Button type="submit" fullWidth={false} className="mt-8">
            Continue
          </Button>

          <section aria-labelledby="for-organisations" className="mt-12">
            <h2
              id="for-organisations"
              className="font-heading text-[18px] font-semibold text-slate-950"
            >
              For organisations
            </h2>
            <ul className="mt-4 flex flex-col gap-3">
              {ORGANISATION_ROLES.map(({ key, title, description, icon: Icon, iconClass }) => (
                <li
                  key={key}
                  className="flex items-center gap-4 rounded-xl border border-dashed border-slate-200 p-4 sm:gap-5"
                >
                  <span
                    className={`flex size-10 shrink-0 items-center justify-center rounded-lg ${iconClass}`}
                  >
                    <Icon size={20} aria-hidden="true" />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-semibold text-slate-900">{title}</span>
                    <span className="mt-0.5 block text-[13px] leading-[1.4] text-slate-600">
                      {description}
                    </span>
                  </span>
                </li>
              ))}
            </ul>
            <p className="mt-4 text-[14px] leading-normal text-slate-600">
              These need an organisation account. You are signed in as {user.email}, an individual
              account. Sign out, then create an organisation account; you become its owner.
            </p>
            <Button
              type="button"
              variant="transparent"
              border="solid"
              fullWidth={false}
              className="mt-4"
              isLoading={signOutAndOpen.isPending || signOutAndOpen.isSuccess}
              onClick={() => signOutAndOpen.mutate(`${AUTH_PATHS.signUp}?account=organisation`)}
            >
              Sign out and create an organisation account
            </Button>
          </section>
        </form>
      </main>
    </div>
  );
};
