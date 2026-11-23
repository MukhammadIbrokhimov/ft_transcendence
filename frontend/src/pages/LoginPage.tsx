import { useTranslation } from "react-i18next";

const LoginPage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.login.title")}</h1>
    </div>
  );
};

export default LoginPage;
