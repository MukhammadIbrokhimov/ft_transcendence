import { useTranslation } from "react-i18next";
import { Link } from "react-router";

const ErrorPage = () => {
  const { t } = useTranslation();

  return (
    <div className="p-4">
      <h1>{t("pages.error.title")}</h1>
      <Link to="/" className="text-primary hover:underline">
        {t("pages.error.home")}
      </Link>
    </div>
  );
};

export default ErrorPage;
