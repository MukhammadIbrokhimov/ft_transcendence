import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { signupSchema } from "../validation/authSchemas";
import type { SignupFormData } from "../validation/authSchemas";
import FormField from "../components/forms/FormField";
import { useTranslation } from "react-i18next";

const SignupPage = () => {
  const { t } = useTranslation();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignupFormData>({
    resolver: zodResolver(signupSchema),
  });

  const onSubmit = (data: SignupFormData) => {
    console.log(data);
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-background">
      <h1 className="text-2xl font-bold text-text">{t("signup.title")}</h1>
      <form
        onSubmit={handleSubmit(onSubmit)}
        className="w-full max-w-sm space-y-4 bg-surface p-6 rounded-lg shadow-md"
      >
        <FormField<SignupFormData>
          name="username"
          label={t("signup.username")}
          type="text"
          register={register}
          error={errors.username?.message}
        />
        <FormField<SignupFormData>
          name="email"
          label={t("signup.email")}
          type="email"
          register={register}
          error={errors.email?.message}
        />
        <FormField<SignupFormData>
          name="password"
          label={t("signup.password")}
          type="password"
          register={register}
          error={errors.password?.message}
        />
        <FormField<SignupFormData>
          name="confirmPassword"
          label={t("signup.confirmPassword")}
          type="password"
          register={register}
          error={errors.confirmPassword?.message}
        />
        <button
          type="submit"
          className="w-full bg-primary text-text py-2 px-4 rounded-md hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {t("signup.signup")}
        </button>
      </form>
    </div>
  );
};

export default SignupPage;
