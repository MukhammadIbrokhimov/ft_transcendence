import { useTranslation } from "react-i18next";

const Homepage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.home.title")}</h1>
    </div>
  );
};

export default Homepage;
