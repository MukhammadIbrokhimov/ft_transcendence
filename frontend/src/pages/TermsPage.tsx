import { useTranslation } from "react-i18next";

const TermsPage = () => {
  const { t } = useTranslation();

  return (
    <div className="p-4">
      <h1>{t("pages.terms.title")}</h1>
      <p>{t("pages.terms.body")}</p>
    </div>
  );
};

export default TermsPage;
