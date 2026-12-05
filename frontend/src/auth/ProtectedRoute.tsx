import { Navigate, Outlet, useLocation } from "react-router";
import { useAuth } from "../auth/useAuth";
import { useTranslation } from "react-i18next";

export default function ProtectedRoute() {
  const { user, isLoading, hasAuthError, retryAuth } = useAuth();
  const location = useLocation();
  const { t } = useTranslation();

  if (isLoading) {
    return <p>{t("auth.checkingAuthentication")}</p>;
  }

  if (hasAuthError) {
    return (
      <div role="alert" className="flex flex-col items-center gap-3">
        <p>{t("auth.authenticationError")}</p>
        <button
          type="button"
          onClick={retryAuth}
          className="rounded-md bg-primary px-4 py-2 text-background"
        >
          {t("common.retry")}
        </button>
      </div>
    );
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  return <Outlet />;
}
