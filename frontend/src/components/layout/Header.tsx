import { useTranslation } from "react-i18next";
import type { ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../auth/useAuth";

const Header = () => {
  const { t, i18n } = useTranslation();
  const { user, logout, isLoggingOut } = useAuth();
  const navigate = useNavigate();

  const handleLanguageChange = (event: ChangeEvent<HTMLSelectElement>) => {
    i18n.changeLanguage(event.target.value);
  };

  const handleLogout = async () => {
    try {
      await logout();
    } catch {
      // The local session state is cleared by AuthContext.
    } finally {
      navigate("/login", { replace: true });
    }
  };

  return (
    <header className="sticky top-0 z-50 flex items-center justify-between gap-4 px-5 py-3 bg-surface border-b border-border shadow-sm">
      {/* Brand */}
      <Link to="/" className="shrink-0">
        <span className="text-xl sm:text-2xl font-bold tracking-tight text-primary">
          {t("header.title")}
        </span>
      </Link>

      {/* Header actions */}
      <div className="flex items-center gap-3 sm:gap-5 text-text">
        {/* Language selector */}
        <select
          className="bg-background text-text border border-border rounded-lg px-2 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
          aria-label={t("header.language")}
          value={i18n.resolvedLanguage}
          onChange={handleLanguageChange}
        >
          <option value="en">English</option>
          <option value="de">Deutsch</option>
          <option value="es">Español</option>
          <option value="ar">العربية</option>
          <option value="fa">فارسی</option>
        </select>

        {user ? (
          <div className="flex items-center gap-3">
            <Link to="/friends" className="text-sm font-medium hover:text-primary">
              {t("header.friends")}
            </Link>
            {/* User identity */}
            <div className="flex items-center gap-2">
              <img
                src={user.avatar || "/default-avatar.png"}
                alt={`${user.display_name}'s avatar`}
                onError={(event) => {
                  const image = event.currentTarget;
                  const fallbackSrc = "/default-avatar.png";

                  if (image.getAttribute("src") !== fallbackSrc) {
                    image.src = fallbackSrc;
                  }
                }}
                className="w-9 h-9 sm:w-10 sm:h-10 rounded-full object-cover border-2 border-border"
              />

              <span className="hidden sm:block text-sm font-medium max-w-32 truncate">
                {user.display_name}
              </span>
            </div>

            {/* Logout */}
            <button
              type="button"
              onClick={handleLogout}
              disabled={isLoggingOut}
              className="bg-primary text-background text-sm font-medium px-3 sm:px-4 py-2 rounded-lg hover:bg-primary/80 transition-colors focus:outline-none focus:ring-2 focus:ring-primary disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {isLoggingOut ? t("common.loading") : t("header.logout")}
            </button>
          </div>
        ) : (
          <Link
            to="/login"
            className="bg-primary text-background text-sm font-medium px-4 py-2 rounded-lg hover:bg-primary/80 transition-colors focus:outline-none focus:ring-2 focus:ring-primary"
          >
            {t("header.login")}
          </Link>
        )}
      </div>
    </header>
  );
};

export default Header;
