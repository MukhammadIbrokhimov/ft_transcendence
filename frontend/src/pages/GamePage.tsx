import { useTranslation } from "react-i18next";

const GamePage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.game.title")}</h1>
    </div>
  );
};

export default GamePage;
