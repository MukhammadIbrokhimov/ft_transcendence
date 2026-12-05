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
  const displayedError = error && i18n.exists(error) ? t(error) : error;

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
      {displayedError && (
        <span id={`${name}-error`} role="alert" className="text-red-500 text-sm mt-1">
          {displayedError}
        </span>
      )}
    </div>
  );
};

export default FormField;
