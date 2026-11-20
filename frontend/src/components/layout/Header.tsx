import { useTranslation } from "react-i18next";

const Header = () => {
	const { t, i18n } = useTranslation();

	const changeLanguage = (lng: string) => {
		i18n.changeLanguage(lng);
	};

	const handleLanguageChange = (event: React.ChangeEvent<HTMLSelectElement>) => {
		const selectedLanguage = event.target.value;
		changeLanguage(selectedLanguage);
	};

	return (
		<header>
			<h1>{t("header.login")}</h1>
			<select
				value={i18n.resolvedLanguage}
				onChange={handleLanguageChange}
			>
				<option value="en">English</option>
				<option value="de">Deutsch</option>
				<option value="es">Español</option>
				<option value="ar">العربية</option>
				<option value="fa">فارسی</option>
			</select>
		</header>
	);
}

export default Header;