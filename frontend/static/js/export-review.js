import { readTables } from "./document-format.js";

function plain(value) {
  return value.replaceAll("**", "").trim();
}

function projectWeeks(value) {
  const match = /^(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)[ -]+weeks?$/i.exec(value.trim());
  if (!match) return null;
  return Number(match[1]) || ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"]
    .indexOf(match[1].toLowerCase()) + 1;
}

function lastWeek(value) {
  const numbers = [...value.matchAll(/\bweeks?\s+(\d{1,3})(?:\s*[-–—]\s*(\d{1,3}))?\b/gi)]
    .map((match) => Number(match[2] || match[1]));
  return numbers.length ? Math.max(...numbers) : null;
}

function amount(value, defaultCurrency) {
  const match = /^(USD|CAD|AUD|EUR|GBP|US\$|CA\$|AU\$|[$€£])?\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?\s*(USD|CAD|AUD|EUR|GBP)?$/i.exec(plain(value));
  if (!match) return null;
  const currencies = { "US$": "USD", "CA$": "CAD", "AU$": "AUD", "€": "EUR", "£": "GBP" };
  const prefix = match[1]?.toUpperCase();
  const suffix = match[4]?.toUpperCase();
  const first = currencies[prefix] || prefix;
  if (suffix && first && first !== "$" && suffix !== first) return null;
  const currency = suffix || first || defaultCurrency;
  const cents = Number(match[2].replaceAll(",", "")) * 100 + Number((match[3] || "").padEnd(2, "0"));
  return currency && Number.isSafeInteger(cents) && cents <= 1e14 ? { currency, cents } : null;
}

function paymentMismatch(budgetText, sections) {
  const budget = amount(budgetText);
  if (!budget) return null;
  for (const [key, text] of Object.entries(sections)) {
    for (const { columns, rows } of readTables(text)) {
      const labels = columns.map((column) => plain(column).toLowerCase());
      const payment = labels.findIndex((label) => /^(installment|payment)(?: (?:milestone|stage|schedule))?s?$/.test(label));
      const price = labels.findIndex((label) => /^(?:payment )?amount(?: \((?:usd|cad|aud|eur|gbp)\))?$/.test(label));
      if (payment < 0 || price < 0 || payment === price) continue;
      const columnCurrency = /\(([a-z]{3})\)$/.exec(labels[price])?.[1].toUpperCase();
      const installments = rows.filter((row) => !/^\s*(?:grand )?total\b/i.test(plain(row[payment])));
      const values = installments.map((row) => amount(row[price], columnCurrency || budget.currency));
      if (values.length < 2 || values.some((value) => !value || value.currency !== budget.currency)) continue;
      const total = values.reduce((sum, value) => sum + value.cents, 0);
      if (total !== budget.cents) {
        const format = (cents) => budget.currency === "$"
          ? "$" + (cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2 })
          : (cents / 100).toLocaleString("en-US", { style: "currency", currency: budget.currency, currencyDisplay: "code" });
        return { target: key, message: `Payment installments total ${format(total)}. The stated budget is ${format(budget.cents)}.` };
      }
    }
  }
  return null;
}

export function reviewDraft({ client_name, budget, timeline, sections }) {
  const issues = [
    ["client_name", client_name, "Add the client name."],
    ["budget", budget, "Confirm the budget."],
    ["timeline", timeline, "Confirm the timeline."],
  ].filter(([, value]) => !value?.trim() || /^(?:tbd|tbc|n\/a|to be (?:confirmed|determined))[.!]?$/i.test(value.trim()))
    .map(([target, , message]) => ({ target, message }));

  for (const [target, text] of Object.entries(sections)) {
    if (!text.trim()) issues.push({ target, message: "Add content to this section." });
  }

  const duration = projectWeeks(timeline || "");
  const planWeek = lastWeek(sections.plan.split(/\r?\n/).filter((line) => /^\s*Phase \d+:/i.test(line)).join("\n"));
  const milestoneTables = readTables(sections.milestones);
  const timedRows = milestoneTables.flatMap(({ rows }) => rows.map((row) => row.map(plain).join(" ")));
  const launchWeek = lastWeek(timedRows.filter((row) => /\b(?:launch|go[- ]live)\b/i.test(row)).join("\n"));
  const milestoneWeek = lastWeek(timedRows.join("\n"));
  if (duration && planWeek > duration) {
    issues.push({ target: "plan", message: `The implementation plan reaches week ${planWeek}, beyond the stated ${duration}-week timeline.` });
  }
  if (launchWeek && milestoneWeek > launchWeek) {
    issues.push({ target: "milestones", message: `A milestone falls in week ${milestoneWeek}, after the listed launch in week ${launchWeek}. Confirm whether it belongs after launch.` });
  } else if (duration && milestoneWeek > duration) {
    issues.push({ target: "milestones", message: `A milestone falls in week ${milestoneWeek}, beyond the stated ${duration}-week timeline.` });
  }

  const payment = paymentMismatch(budget || "", sections);
  if (payment) issues.push(payment);
  return issues;
}
