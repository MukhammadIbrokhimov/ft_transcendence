import { useTranslation } from "react-i18next";

const SignupPage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.signup.title")}</h1>
    </div>
  );
};

export default SignupPage;
