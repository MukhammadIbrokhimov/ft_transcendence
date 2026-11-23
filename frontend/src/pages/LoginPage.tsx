import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { loginSchema } from "../validation/authSchemas";
import type { LoginFormData } from "../validation/authSchemas";
import FormField from "../components/forms/FormField";
import { useTranslation } from "react-i18next";

const LoginPage = () => {
  const { t } = useTranslation();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = (data: LoginFormData) => {
    console.log(data);
  };
  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-background">
      <h1 className="text-2xl font-bold text-text">{t("login.title")}</h1>
      <form
        onSubmit={handleSubmit(onSubmit)}
        className="w-full max-w-sm space-y-4 bg-surface p-6 rounded-lg shadow-md"
      >
        <FormField<LoginFormData>
          name="email"
          label={t("login.email")}
          type="email"
          register={register}
          error={errors.email?.message}
        />
        <FormField<LoginFormData>
          name="password"
          label={t("login.password")}
          type="password"
          register={register}
          error={errors.password?.message}
        />
        <button
          type="submit"
          className="w-full bg-primary text-text py-2 px-4 rounded-md hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {t("login.login")}
        </button>
        <p className="text-sm text-text-muted">
          {t("login.dontHaveAccount")}{" "}
          <a href="/signup" className="text-primary hover:underline">
            {t("login.signup")}
          </a>
        </p>
      </form>
    </div>
  );
};

export default LoginPage;
