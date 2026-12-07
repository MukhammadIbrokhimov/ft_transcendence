import { useTranslation } from "react-i18next";
import { Link } from "react-router";

const Homepage = () => {
  const { t } = useTranslation();

  return (
    <div>
      <h1>{t("pages.home.title")}</h1>
      <Link className="text-primary underline" to="/game">
        {t("pages.game.title")}
      </Link>
    </div>
  );
};

export default Homepage;
