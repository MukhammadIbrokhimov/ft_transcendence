import type { FieldValues, Path, UseFormRegister } from "react-hook-form";
import { useTranslation } from "react-i18next";

type FormFieldProps<T extends FieldValues> = {
  name: Path<T>;
  label: string;
  type?: string;
  register: UseFormRegister<T>;
  error?: string;
};

const FormField = <T extends FieldValues>({
  name,
  label,
  type = "text",
  register,
  error,
}: FormFieldProps<T>) => {
  const { t, i18n } = useTranslation();
  const displayedErrors = error
    ?.split("\n")
    .map((message) => (i18n.exists(message) ? t(message) : message));
  return (
    <div className="mb-4 flex flex-col gap-1">
      <label htmlFor={name} className="text-sm font-medium text-text-muted">
        {label}
      </label>
      <input
        id={name}
        className={`block w-full rounded-md border bg-surface p-2 text-text shadow-sm outline-none transition-colors
  ${
    error
      ? "border-red-500 focus:ring-1 focus:ring-red-500"
      : "border-border focus:border-primary focus:ring-1 focus:ring-primary"
  }`}
        type={type}
        {...register(name)}
        aria-invalid={!!error}
        aria-describedby={error ? `${name}-error` : undefined}
      />
      {displayedErrors && displayedErrors.length > 0 && (
        <span id={`${name}-error`} role="alert" className="text-red-500 text-sm mt-1">
          {displayedErrors.map((message, index) => (
            <span key={`${name}-error-${index}`} className="block">
              {message}
            </span>
          ))}
        </span>
      )}
    </div>
  );
};

export default FormField;
