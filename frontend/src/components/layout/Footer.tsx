import { useTranslation } from "react-i18next";

const Footer = () => {
  const { t } = useTranslation();
  return (
    <footer className="bg-surface w-full text-text-muted py-4 text-center border-t border-border">
      <p>{t("footer.copyright")}</p>
    </footer>
  );
};

export default Footer;
