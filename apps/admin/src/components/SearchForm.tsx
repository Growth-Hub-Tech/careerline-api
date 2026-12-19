import { useState, type FormEvent } from 'react';
import { Button } from '@careerline/ui/Button';
import { TextField } from '@careerline/ui/TextField';

interface SearchFormProps {
  readonly label: string;
  readonly placeholder: string;
  readonly onSearch: (q: string | undefined) => void;
}

export const SearchForm = ({ label, placeholder, onSearch }: SearchFormProps) => {
  const [text, setText] = useState('');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSearch(text.trim() || undefined);
  };
  return (
    <form
      onSubmit={submit}
      className="grid max-w-[560px] gap-4 sm:grid-cols-[1fr_auto] sm:items-end"
    >
      <TextField
        label={label}
        placeholder={placeholder}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <Button type="submit" fullWidth={false} className="h-11">
        Search
      </Button>
    </form>
  );
};
