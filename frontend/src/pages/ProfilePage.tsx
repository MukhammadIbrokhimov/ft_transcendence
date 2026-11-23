import { useTranslation } from "react-i18next";

const ProfilePage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.profile.title")}</h1>
    </div>
  );
};

export default ProfilePage;
