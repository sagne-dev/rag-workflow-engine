import { type ReactNode, useId } from "react";

export const controlClass =
  "min-h-10 w-full rounded-md border border-control bg-background px-3 py-2 text-base sm:text-sm";

interface FieldProps {
  label: string;
  hint?: string;
  children: (ids: { id: string; "aria-describedby"?: string }) => ReactNode;
}

/** A labelled form control. Spread the given attributes on the control. */
export function Field({ label, hint, children }: FieldProps) {
  const id = useId();
  const hintId = `${id}-hint`;
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children({ id, ...(hint && { "aria-describedby": hintId }) })}
      {hint && (
        <p id={hintId} className="text-sm text-muted">
          {hint}
        </p>
      )}
    </div>
  );
}
