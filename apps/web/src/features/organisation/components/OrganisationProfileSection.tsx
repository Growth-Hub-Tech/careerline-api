import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { useQuery } from '@tanstack/react-query';
import { ApiError, describeError, type Organisation } from '@careerline/shared';
import {
  organisationProfileSchema,
  toOrganisationProfile,
  type OrganisationProfileValues,
} from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { organisationQueries, useUpdateOrganisation } from '../api/organisation';
import { OrganisationFields } from './OrganisationFields';

const valuesOf = (organisation: Organisation): OrganisationProfileValues => ({
  name: organisation.name,
  description: organisation.description ?? '',
  industry: organisation.industry ?? '',
  size: organisation.size ?? '',
  website: organisation.website ?? '',
  contactEmail: organisation.contact_email ?? '',
  country: organisation.country ?? '',
});

const ProfileForm = ({ organisation }: { organisation: Organisation }) => {
  const update = useUpdateOrganisation();
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string>();
  const {
    register,
    handleSubmit,
    setError: setFieldError,
    formState: { errors, isSubmitting },
  } = useForm<OrganisationProfileValues>({
    resolver: zodResolver(organisationProfileSchema),
    defaultValues: valuesOf(organisation),
  });

  const save = handleSubmit(async (values) => {
    setSaved(false);
    setError(undefined);
    try {
      await update.mutateAsync(toOrganisationProfile(values));
      setSaved(true);
    } catch (saveError) {
      if (saveError instanceof ApiError && saveError.code === 'organisation_name_taken') {
        setFieldError('name', { message: 'Another organisation already has this name.' });
        return;
      }
      setError(describeError(saveError));
    }
  });

  return (
    <form onSubmit={save} noValidate className="flex flex-col gap-4">
      {error && <Alert variant="error">{error}</Alert>}
      <OrganisationFields
        full
        field={(name) => ({ registration: register(name), error: errors[name]?.message })}
      />
      {saved && <Alert variant="success">The organisation’s details are saved.</Alert>}
      <Button type="submit" fullWidth={false} className="self-start" isLoading={isSubmitting}>
        Save organisation
      </Button>
    </form>
  );
};

// Settings: the organisation's details, for owners and admins (organisation.manage)
export const OrganisationProfileSection = () => {
  const organisation = useQuery(organisationQueries.me());
  return (
    <Section title="Your organisation">
      <QueryState query={organisation} loadingTitle="Loading your organisation">
        {(details) => <ProfileForm organisation={details} />}
      </QueryState>
    </Section>
  );
};
