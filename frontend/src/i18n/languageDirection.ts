const changeLanguageDirection = (language: string): void => {
  const rtlLanguages = ["ar", "fa"];
  const direction = rtlLanguages.includes(language) ? "rtl" : "ltr";

  document.documentElement.lang = language;
  document.documentElement.dir = direction;
};

export default changeLanguageDirection;
