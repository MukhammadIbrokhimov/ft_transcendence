import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { signupSchema } from "../validation/authSchemas";
import type { SignupFormData } from "../validation/authSchemas";
import FormField from "../components/forms/FormField";
import { useTranslation } from "react-i18next";
import { useAuth } from "../auth/AuthContext";
import { useNavigate, Link } from "react-router";

const SignupPage = () => {
  const { t } = useTranslation();
  const { signup } = useAuth();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<SignupFormData>({
    resolver: zodResolver(signupSchema),
  });

  const onSubmit = async (data: SignupFormData) => {
    const { confirmPassword, ...signupData } = data; // Exclude confirmPassword from the data sent to the API
    try {
      await signup(signupData);
      navigate("/profile", { replace: true });
    } catch (error) {
      console.error(error);
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-background">
      <h1 className="text-2xl font-bold text-text">{t("signup.title")}</h1>
      <form
        noValidate
        onSubmit={handleSubmit(onSubmit)}
        className="w-full max-w-sm space-y-4 bg-surface p-6 rounded-lg shadow-md"
      >
        <FormField<SignupFormData>
          name="display_name"
          label={t("signup.displayName")}
          type="text"
          register={register}
          error={errors.display_name?.message}
        />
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
          className="w-full bg-primary text-background py-2 px-4 rounded-md focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {t("signup.signup")}
        </button>
        <p className="text-sm text-text-muted">
          {t("signup.alreadyHaveAccount")}{" "}
          <Link to="/login" className="text-primary hover:underline">
            {t("signup.login")}
          </Link>
        </p>
      </form>
    </div>
  );
};

export default SignupPage;
