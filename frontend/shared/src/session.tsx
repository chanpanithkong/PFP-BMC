"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { type Account, type Places, api, mayHaveSession, post, refreshSession, setSession } from "./api";
import en from "./en.json";
import km from "./km.json";

export type Lang = "en" | "km";
type Vars = Record<string, string | number>;

// English text is its own key. en.json holds labels for codes such as "pending" only.
const WORDS: Record<Lang, Record<string, string>> = { en, km };

interface Session {
  user: Account | null;
  loading: boolean;
  lang: Lang;
  setLang: (lang: Lang) => void;
  /** Translate interface text. Text written by users is never passed through this. */
  tr: (text: string, vars?: Vars) => string;
  places: Places | null;
  placeName: (code: string) => string;
  speciesName: (code: string) => string;
  login: (phone: string, code: string) => Promise<Account>;
  logout: () => Promise<void>;
  reload: () => Promise<void>;
}

const Context = createContext<Session | null>(null);

export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<Account | null>(null);
  const [loading, setLoading] = useState(true);
  const [lang, setLangState] = useState<Lang>("en");
  const [places, setPlaces] = useState<Places | null>(null);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    document.documentElement.lang = next;
    localStorage.setItem("app.lang", next);
  }, []);

  useEffect(() => {
    if (localStorage.getItem("app.lang") === "km") setLang("km");
    api<Places>("/places").then(setPlaces, () => undefined);
    (mayHaveSession() ? refreshSession() : Promise.resolve(null))
      .then(setUser, () => undefined)
      .finally(() => setLoading(false));
  }, [setLang]);

  const tr = useCallback(
    (text: string, vars?: Vars) => {
      const out = WORDS[lang][text] ?? text;
      return vars ? out.replace(/\{(\w+)\}/g, (m, k: string) => String(vars[k] ?? m)) : out;
    },
    [lang]
  );

  const value = useMemo<Session>(() => {
    const find = (list: Places["species"] | undefined, code: string) => list?.find((p) => p.code === code)?.[lang] ?? code;
    return {
      user,
      loading,
      lang,
      setLang,
      tr,
      places,
      placeName: (code) => find(places?.provinces, code),
      speciesName: (code) => find(places?.species, code),
      login: async (phone, code) => {
        const out = await post<{ access_token: string; account: Account }>("/login", { phone, code });
        setSession(out);
        setUser(out.account);
        return out.account;
      },
      logout: async () => {
        try {
          await post("/logout");
        } finally {
          setSession(null);
          setUser(null);
        }
      },
      reload: async () => setUser(await api<Account>("/me")),
    };
  }, [user, loading, lang, setLang, tr, places]);

  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useSession(): Session {
  const value = useContext(Context);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}

/** Name used by the shared GMS components. */
export const useAuth = useSession;
