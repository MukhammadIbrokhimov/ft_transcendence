import { useTranslation } from "react-i18next";
import { Link } from "react-router";

const Footer = () => {
  const { t } = useTranslation();
  return (
    <footer className="flex flex-wrap items-center justify-center gap-3 bg-surface w-full text-text-muted py-4 px-4 border-t border-border">
      <p>{t("footer.copyright")}</p>
      <div className="flex flex-wrap justify-center gap-4">
        <a
          href="https://github.com/MukhammadIbrokhimov/ft_transcendence"
          target="_blank"
          rel="noopener noreferrer"
          className="text-text-muted hover:text-primary transition-colors duration-300"
        >
          {t("footer.github")}
        </a>
        <Link
          to="/privacy-policy"
          className="text-text-muted hover:text-primary transition-colors duration-300"
        >
          {t("footer.privacy")}
        </Link>
        <Link
          to="/terms-of-service"
          className="text-text-muted hover:text-primary transition-colors duration-300"
        >
          {t("footer.terms")}
        </Link>
      </div>
    </footer>
  );
};

export default Footer;
