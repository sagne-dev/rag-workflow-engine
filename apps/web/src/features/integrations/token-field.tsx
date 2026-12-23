import { controlClass, Field } from "@/components/ui/field";

interface TokenFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
}

/** Accepts only GitHub's fine-grained tokens. Older ones open every repository of a person. */
export function TokenField({ label, value, onChange }: TokenFieldProps) {
  return (
    <Field label={label} hint="It starts with github_pat_ and is stored encrypted. Nobody can read it here again.">
      {(ids) => (
        <input
          {...ids}
          className={controlClass}
          type="password"
          value={value}
          onChange={(event) => onChange(event.target.value.trim())}
          pattern="github_pat_[A-Za-z0-9_]{20,244}"
          title="A fine-grained token, which starts with github_pat_"
          autoComplete="off"
          spellCheck={false}
          required
        />
      )}
    </Field>
  );
}
