// Lists interface text that has no Khmer entry in shared/src/km.json. Run: npm run check
import { readdirSync, readFileSync, existsSync } from "node:fs";
import path from "node:path";

const root = import.meta.dirname;
const walk = (dir) =>
  readdirSync(dir, { withFileTypes: true }).flatMap((f) =>
    f.name === "node_modules" || f.name === ".next" ? [] : f.isDirectory() ? walk(path.join(dir, f.name)) : [path.join(dir, f.name)]
  );
const found = new Set();
const add = (text) => /[A-Za-z]{2}/.test(text) && !/[\u1780-\u17ff]|·/.test(text) && found.add(text.replace(/\\"/g, '"'));
const literals = (code) =>
  [...code.matchAll(/([=!]== )?"((?:[^"\\\n]|\\.)*)"/g)].forEach((m) => m[1] || add(m[2])); // skip compared values

for (const file of ["web/src", "admin/src", "shared/src"].flatMap((d) => walk(path.join(root, d))).filter((f) => /\.tsx?$/.test(f))) {
  const code = readFileSync(file, "utf8");
  // Every string inside the first argument of tr(...), including both sides of a condition.
  for (const m of code.matchAll(/\btr\(/g)) {
    let depth = 1, i = m.index + 3, quote = "";
    for (; i < code.length && depth; i++) {
      const c = code[i];
      if (quote) quote = c === "\\" ? (i++, quote) : c === quote ? "" : quote;
      else if (c === '"' || c === "`") quote = c;
      else if ("([{".includes(c)) depth++;
      else if (")]}".includes(c)) depth--;
      else if (c === "," && depth === 1) break;
    }
    literals(code.slice(m.index + 3, i));
  }
  for (const m of code.matchAll(/\b(?:label|hint|title|subtitle|placeholder|text)(?:=|: )"([^"]+)"/g)) add(m[1]);
  for (const m of code.matchAll(/(?:setError|setFailed|amountField)\("([^"]+)"|new ApiError\(\w+, "([^"]+)"/g)) add(m[1] ?? m[2]);
  for (const m of code.matchAll(/(?:facts|rows|summary)[^=]*= \[(.*?)\n  \];/gs)) for (const r of m[1].matchAll(/^\s+\["([^"]+)"/gm)) add(r[1]);
}
const backend = path.join(root, "../backend/app");
if (existsSync(backend)) {
  for (const file of walk(backend).filter((f) => f.endsWith(".py"))) {
    const code = readFileSync(file, "utf8");
    for (const m of code.matchAll(/HTTPException\(\d+, "([^"]+)"|Refused\("([^"]+)"|"detail": "([^"]+)"|media\.error = "([^"]+)"/g)) add(m[1] ?? m[2] ?? m[3] ?? m[4]);
    for (const m of code.matchAll(/AUDIT_KINDS = \((.*?)\)/gs)) for (const k of m[1].matchAll(/"(\w+)"/g)) add(`event.${k[1]}`);
  }
}
for (const s of ["buyer", "seller", "moderator", "admin", "new", "pending", "approved", "rejected", "available", "reserved", "sold", "expired", "open",
  "closed", "active", "removed", "male", "female", "mixed", "unknown", "declined", "lot_reserved", "lot_unavailable", "new_rule", "Admin", "Seller",
  "Buyer", "Moderator", "Photo and papers", "Animals", "Price and place", "Check and send", "Chat on this site only", "Also show my profile contact on this lot",
  "Lots", "Farm profiles", "Time", "Who", "Action", "Result", "Record"]) found.add(s);

const km = JSON.parse(readFileSync(path.join(root, "shared/src/km.json"), "utf8"));
const missing = [...found].filter((k) => !km[k]).sort();
const holes = (s) => [...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort().join();
const broken = Object.entries(km).filter(([k, v]) => holes(k) !== holes(v)).map(([k]) => k);
if (missing.length) console.log(`Missing Khmer (${missing.length}):\n${missing.join("\n")}`);
if (broken.length) console.log(`Different placeholders:\n${broken.join("\n")}`);
if (missing.length || broken.length) process.exit(1);
console.log(`Khmer complete: ${found.size} strings`);
