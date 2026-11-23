import { useTranslation } from "react-i18next";
import type { ChangeEvent } from "react";
import { Link } from "react-router";

const Header = () => {
  const { t, i18n } = useTranslation();

  const handleLanguageChange = (event: ChangeEvent<HTMLSelectElement>) => {
    i18n.changeLanguage(event.target.value);
  };

  return (
    <header className="flex flex-wrap justify-between items-center gap-3 p-4 bg-surface border-b border-border">
      <Link to="/">
        <span className="text-xl font-bold text-primary break-words">{t("header.title")}</span>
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
        <Link
          to="/login"
          className="bg-primary text-background border border-border rounded px-4 py-2 transition-colors duration-300"
        >
          {t("header.login")}
        </Link>
      </div>
    </header>
  );
};

export default Header;
