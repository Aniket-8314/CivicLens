import React, { useState } from 'react';
import { LanguageContext } from './languageContext';
import { TRANSLATIONS } from '../i18n/translations';

export const LanguageProvider = ({ children }) => {
  const [lang, setLang] = useState(() => localStorage.getItem('civiclens_lang') || 'en');

  const toggleLanguage = () => {
    const next = lang === 'en' ? 'hi' : 'en';
    localStorage.setItem('civiclens_lang', next);
    setLang(next);
  };

  const t = (key) => TRANSLATIONS[lang]?.[key] || TRANSLATIONS.en[key] || key;

  return (
    <LanguageContext.Provider value={{ lang, toggleLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  );
};
