import localFont from "next/font/local";

const sans = localFont({
  src: [
    { path: "./fonts/geist-latin.woff2", weight: "100 900" },
    { path: "./fonts/geist-latin-ext.woff2", weight: "100 900" },
  ],
  variable: "--font-geist-sans",
  display: "swap",
});
const mono = localFont({
  src: [{ path: "./fonts/geist-mono-latin.woff2", weight: "100 900" }],
  variable: "--font-geist-mono",
  display: "swap",
});
const khmer = localFont({
  src: [{ path: "./fonts/kantumruy-pro-khmer.woff2", weight: "100 700" }],
  variable: "--font-khmer",
  display: "swap",
  declarations: [{ prop: "unicode-range", value: "U+1780-17FF, U+19E0-19FF, U+200B-200D, U+25CC" }],
});

export const fontClass = `${sans.variable} ${mono.variable} ${khmer.variable} antialiased`;

/** Runs before paint so the saved theme and language never flash. */
export const prefsScript = `try{var d=document.documentElement,t=localStorage.getItem("app.theme"),l=localStorage.getItem("app.lang");if(t)d.dataset.theme=t;if(l)d.lang=l}catch(e){}`;
