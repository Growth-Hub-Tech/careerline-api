import { useId, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { LuArrowLeft } from 'react-icons/lu';

interface TestLayoutProps {
  readonly title: string;
  /** The skill areas the test covers, listed in the side panel */
  readonly skills?: readonly string[];
  readonly children: ReactNode;
}

// A test screen: a side panel with the way out and what the test covers, beside the main card
export const TestLayout = ({ title, skills = [], children }: TestLayoutProps) => {
  const skillsId = useId();

  return (
    <div className="mx-auto flex w-full max-w-[1280px] flex-col gap-6 lg:flex-row lg:items-stretch lg:gap-[52px]">
      <aside className="flex w-full shrink-0 flex-col gap-8 rounded-xl bg-white p-6 lg:min-h-[778px] lg:w-[274px] lg:px-10 lg:py-[72px]">
        <Link
          to="/dashboard"
          className="inline-flex w-fit items-center gap-2 rounded-md text-[17px] text-indigo-700 transition-colors hover:text-indigo-900 focus-ring"
        >
          <LuArrowLeft size={18} aria-hidden="true" />
          Back To Dashboard
        </Link>

        <div className="flex flex-col gap-5">
          <h1 className="text-[17px] leading-[1.35] font-semibold text-slate-900">{title}</h1>
          {skills.length > 0 && (
            <>
              <h2 id={skillsId} className="sr-only">
                Skills in this test
              </h2>
              <ol aria-labelledby={skillsId} className="flex flex-col">
                {skills.map((skill, index) => (
                  <li key={skill} className="flex gap-4">
                    <span aria-hidden="true" className="flex flex-col items-center">
                      <span className="size-5 shrink-0 rounded-full bg-indigo-200" />
                      {index < skills.length - 1 && (
                        <span className="min-h-10 w-px flex-1 bg-indigo-200" />
                      )}
                    </span>
                    <span className="pb-6 text-[13px] leading-5 text-slate-700">{skill}</span>
                  </li>
                ))}
              </ol>
            </>
          )}
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col rounded-xl bg-white px-5 py-8 sm:px-12 sm:py-14">
        {children}
      </div>
    </div>
  );
};
