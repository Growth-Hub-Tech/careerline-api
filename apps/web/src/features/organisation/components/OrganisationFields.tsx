import type { UseFormRegisterReturn } from 'react-hook-form';
import type { OrganisationProfileValues } from '@careerline/validation';
import { Select } from '@careerline/ui/Select';
import { Textarea } from '@careerline/ui/Textarea';
import { TextField } from '@careerline/ui/TextField';

type FieldName = keyof OrganisationProfileValues;

interface OrganisationFieldsProps {
  /** The form's registration and error for one field (the form decides where it lives) */
  readonly field: (name: FieldName) => {
    readonly registration: UseFormRegisterReturn;
    readonly error?: string;
  };
  /** Also ask for the description and contact email (Settings; sign-up keeps it short) */
  readonly full?: boolean;
}

const SIZES = ['1-10', '11-50', '51-200', '201-1000', '1000+'].map((value) => ({
  value,
  label: `${value} people`,
}));

// An organisation's details, shared by the organisation sign-up and Settings
export const OrganisationFields = ({ field, full = false }: OrganisationFieldsProps) => {
  const text = (name: FieldName) => {
    const { registration, error } = field(name);
    return { ...registration, error };
  };

  return (
    <div className="flex flex-col gap-4">
      <TextField
        label="Organisation name"
        autoComplete="organization"
        hint="No two organisations on CareerLine share a name."
        {...text('name')}
      />
      {full && (
        <Textarea label="What the organisation does (optional)" rows={3} {...text('description')} />
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Industry (optional)" placeholder="e.g. Banking" {...text('industry')} />
        <Select
          label="Size (optional)"
          placeholder="Choose a size"
          options={SIZES}
          {...text('size')}
        />
        <TextField label="Country (optional)" autoComplete="country-name" {...text('country')} />
        <TextField
          label="Website (optional)"
          type="url"
          placeholder="https://"
          autoComplete="url"
          {...text('website')}
        />
      </div>
      {full && (
        <TextField
          label="Contact email (optional)"
          type="email"
          autoComplete="email"
          {...text('contactEmail')}
        />
      )}
    </div>
  );
};
