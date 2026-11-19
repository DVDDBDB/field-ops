import { createContext, useContext, useState } from "react";

const FocusContext = createContext(null);
const KEY = "fp_focus";

// REQ-239: header Focus switcher — a chosen supervisor filters every page to their team.
export function FocusProvider({ children }) {
  const [focus, setFocusState] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(KEY)) || null;
    } catch {
      return null;
    }
  });
  const setFocus = (f) => {
    setFocusState(f);
    if (f) sessionStorage.setItem(KEY, JSON.stringify(f));
    else sessionStorage.removeItem(KEY);
  };
  return <FocusContext.Provider value={{ focus, setFocus }}>{children}</FocusContext.Provider>;
}

export const useFocus = () => useContext(FocusContext);
