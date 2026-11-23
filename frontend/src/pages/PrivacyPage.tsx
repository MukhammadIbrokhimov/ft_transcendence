import { useTranslation } from "react-i18next";

const PrivacyPage = () => {
  const { t } = useTranslation();

  return (
    <div className="p-4">
      <h1>{t("pages.privacy.title")}</h1>
      <p>{t("pages.privacy.body")}</p>
    </div>
  );
};

export default PrivacyPage;
