
import { useTranslation } from "react-i18next";
import type { ChangeEvent } from "react";
import { Link, useNavigate } from "react-router";
import { useAuth } from "../../auth/AuthContext";

const Header = () => {
  const { t, i18n } = useTranslation();
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLanguageChange = (event: ChangeEvent<HTMLSelectElement>) => {
    i18n.changeLanguage(event.target.value);
  };

  const handleLogout = async () => {
    try {
      await logout();
      navigate("/login", { replace: true });
    } catch (error) {
      console.error("Logout failed:", error);
    }
  };

  return (
    <header className="flex flex-wrap justify-between items-center gap-3 p-4 bg-surface border-b border-border">
      <Link to="/">
        <span className="text-xl font-bold text-primary break-words">
          {t("header.title")}
        </span>
      </Link>

      <div className="flex shrink-0 items-center gap-2 sm:gap-4 text-text">
        <select
          className="bg-surface text-text border border-border rounded px-2 py-1"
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
          <div className="flex items-center gap-2">
            <span>{user.display_name}</span>
            <button
              type="button"
              onClick={handleLogout}
              className="bg-primary text-background px-3 py-1 rounded hover:bg-primary/80 focus:outline-none focus:ring-2 focus:ring-primary"
            >
              {t("header.logout")}
            </button>
          </div>
        ) : (
          <Link
            to="/login"
            className="bg-primary text-background px-3 py-1 rounded hover:bg-primary/80 focus:outline-none focus:ring-2 focus:ring-primary"
          >
            {t("header.login")}
          </Link>
        )}
      </div>
    </header>
  );
};

export default Header;
