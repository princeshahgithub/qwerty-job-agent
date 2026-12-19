const fs = require("fs");
const path = require("path");
const html = fs.readFileSync(path.join(__dirname, "..", "docs", "index.html"), "utf8");
const required = [
  "demo_1", "queued_review", "hiring@examplelabs.example", "from_posting",
  "demo_2", "needs_contact", "careers@acme.com", "guessed",
  "demo_3", "deferred_cap", "python3 main.py approve JOB_ID DOMAIN",
  "no network, no LLM, no sending"
];
let failures = 0;
for (const text of required) {
  if (!html.includes(text)) { console.error("missing: " + text); failures += 1; }
}
if (html.includes("<!--") || html.includes("//")) { console.error("comment found"); failures += 1; }
if (/[^\x00-\x7F]/.test(html)) { console.error("non-ASCII found"); failures += 1; }
if (failures) { process.exit(1); }
console.log("validate-demo: " + required.length + " checks pass");
