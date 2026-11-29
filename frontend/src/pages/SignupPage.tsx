
import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { signupSchema } from "../validation/authSchemas";
import type { SignupFormData } from "../validation/authSchemas";
import FormField from "../components/forms/FormField";
import { useTranslation } from "react-i18next";
import { useAuth } from "../auth/AuthContext";
import { useNavigate, Link } from "react-router";
import { ApiError } from "../api/client";

const SignupPage = () => {
  const { t } = useTranslation();
  const { signup, isSigningUp } = useAuth();
  const navigate = useNavigate();

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<SignupFormData>({
    resolver: zodResolver(signupSchema),
  });

  const backendErrorTranslations: Record<string, string> = {
    "A user with that display name already exists.":
      "validation.displayNameExists",

    "A user with that username already exists.":
      "validation.usernameExists",

    "A user with that email already exists":

      "validation.emailExists",

    "This password is too common.":
      "validation.passwordCommon",
  };

  const onSubmit = async (data: SignupFormData) => {
    try {
      const { confirmPassword, ...signupData } = data;

      await signup(signupData);
      navigate("/profile", { replace: true });
    } catch (error) {
      console.error("Signup failed:", error);

      if (error instanceof ApiError && error.data) {
        const backendErrors = error.data as Record<string, unknown>;

        Object.entries(backendErrors).forEach(([field, value]) => {

          const messages = Array.isArray(value)
            ? value.filter((message): message is string =>
              typeof message === "string"
            )
            : typeof value === "string"
              ? [value]
              : [];

          const translatedMessages = messages.map((message) => {
            const translationKey = backendErrorTranslations[message];

            console.log("Backend field:", field);
console.log("Backend message:", message);
console.log("Matched translation:", backendErrorTranslations[message]);

            return translationKey
              ? t(translationKey)
              : t("validation.genericError");
          });

          const message = translatedMessages.length
            ? translatedMessages.join(" ")
            : t("validation.genericError");

          if (
            ["username", "email", "password", "display_name"].includes(field)
          ) {
            setError(field as keyof SignupFormData, {
              type: "server",
              message,
            });
          } else {
            setError("root.server", {
              type: "server",
              message,
            });
          }
        });
      } else {
        setError("root.server", {
          type: "server",
          message: t("validation.genericError"),
        });
      }
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-background">
      <h1 className="text-2xl font-bold text-text">
        {t("signup.title")}
      </h1>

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

        {errors.root?.server && (
          <p className="text-sm text-red-500">
            {errors.root.server.message}
          </p>
        )}

        <button
          type="submit"
          disabled={isSigningUp}
          className="w-full bg-primary text-background py-2 px-4 rounded-md focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isSigningUp ? t("common.loading") : t("signup.signup")}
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
