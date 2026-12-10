import { Link } from 'react-router-dom';

export const NotFound = () => (
  <div className="flex flex-col gap-4">
    <h1 className="font-heading text-[28px] font-bold text-fg">Page not found</h1>
    <Link to="/" className="w-fit font-medium text-indigo-600 underline dark:text-indigo-300">
      Back to the admin area
    </Link>
  </div>
);
