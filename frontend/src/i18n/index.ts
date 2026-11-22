import i18n from "i18next";
import { initReactI18next } from "react-i18next";

import en from "./locales/en/translation.json";
import de from "./locales/de/translation.json";
import es from "./locales/es/translation.json";
import ar from "./locales/ar/translation.json";
import fa from "./locales/fa/translation.json";
import changeLanguageDirection from "./languageDirection";

const supportedLanguages = ["en", "de", "es", "ar", "fa"];

const storedLanguage = localStorage.getItem("language");

const savedLanguage =
  storedLanguage && supportedLanguages.includes(storedLanguage) ? storedLanguage : "en";

i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    de: { translation: de },
    es: { translation: es },
    ar: { translation: ar },
    fa: { translation: fa },
  },
  lng: savedLanguage,
  fallbackLng: "en",
  interpolation: {
    escapeValue: false,
  },
});

i18n.on("languageChanged", (lng) => {
  localStorage.setItem("language", lng);
  changeLanguageDirection(lng);
});

changeLanguageDirection(i18n.language);

export default i18n;
