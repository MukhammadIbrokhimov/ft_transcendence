import { useTranslation } from "react-i18next";
import { Link } from "react-router";

const NotFoundPage = () => {
  const { t } = useTranslation();

  return (
    <div className="p-4">
      <h1>{t("pages.notFound.title")}</h1>
      <Link to="/" className="text-primary hover:underline">
        {t("pages.notFound.home")}
      </Link>
    </div>
  );
};

export default NotFoundPage;
