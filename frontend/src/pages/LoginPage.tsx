import { useForm } from "react-hook-form";
import { zodResolver } from "@hookform/resolvers/zod";
import { loginSchema } from "../validation/authSchemas";
import type { LoginFormData } from "../validation/authSchemas";
import FormField from "../components/forms/FormField";
import { useTranslation } from "react-i18next";
import { Link, useNavigate, useLocation, useSearchParams } from "react-router";
import { useAuth } from "../auth/useAuth";
import { ApiError } from "../api/client";

const LoginPage = () => {
  const { login, isLoggingIn } = useAuth();
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();
  const [searchParams] = useSearchParams();
  const githubError = searchParams.get("github_error");

  const requestedPath = location.state?.from?.pathname;

  const from =
    typeof requestedPath === "string" &&
    requestedPath.startsWith("/") &&
    !requestedPath.startsWith("//")
      ? requestedPath
      : "/";

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (data: LoginFormData) => {
    try {
      await login(data);

      const redirectPath = from === "/login" || from === "/signup" ? "/" : from;

      navigate(redirectPath, { replace: true });
    } catch (error) {
      if (error instanceof ApiError) {
        if (error.status === 400 || error.status === 401) {
          setError("root.server", {
            type: "server",
            message: t("validation.invalidCredentials"),
          });
          return;
        }
      }

      setError("root.server", {
        type: "server",
        message: t("validation.genericError"),
      });
    }
  };

  return (
    <div className="flex flex-col items-center justify-center min-h-screen gap-4 bg-background">
      <h1 className="text-2xl font-bold text-text">{t("login.title")}</h1>
      <form
        noValidate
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
        {errors.root?.server && (
          <p className="text-sm text-red-500" role="alert">
            {errors.root.server.message}
          </p>
        )}
        {githubError && (
          <p className="text-sm text-red-500" role="alert">
            {t(`login.githubErrors.${githubError}`, {
              defaultValue: t("login.githubErrors.github"),
            })}
          </p>
        )}
        <button
          type="submit"
          disabled={isLoggingIn}
          className="w-full bg-primary text-background py-2 px-4 rounded-md focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed"
        >
          {isLoggingIn ? t("common.loading") : t("login.login")}
        </button>
        <a
          href="/api/auth/github/login"
          className="block w-full text-center bg-primary text-background py-2 px-4 rounded-md focus:outline-none focus:ring-2 focus:ring-primary"
        >
          {t("login.github")}
        </a>
        <p className="text-sm text-text-muted">
          {t("login.dontHaveAccount")}{" "}
          <Link to="/signup" className="text-primary hover:underline">
            {t("login.signup")}
          </Link>
        </p>
      </form>
    </div>
  );
};

export default LoginPage;
