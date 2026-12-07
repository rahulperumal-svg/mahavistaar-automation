import fs from "node:fs/promises";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const [runtime, inputPath, outputPath, startedAt] = process.argv.slice(2);
const requireRuntime = createRequire(path.join(runtime, "package.json"));
const { SpreadsheetFile, Workbook } = await import(
  pathToFileURL(requireRuntime.resolve("@oai/artifact-tool")).href
);

const BLUE = "#1F4E79";
const MID_BLUE = "#2E75B6";
const ROW_BLUE = "#F2F9FF";
const DARK = "#182C40";
const RESULT_FILLS = { Pass: "#DEF1E3", Fail: "#FCE4E3", Error: "#FCE4E3", Skip: "#FFF2CC" };
const DETAIL_HEADERS = [
  "Case ID", "Language", "District", "Test case", "Question", "Response", "Overall Status",
  "API Status", "API Evidence / Failure", "Response (s)", "TTS", "TTS Evidence",
  "AI Judge", "AI Judge Reason", "AI Model",
];
const DETAIL_WIDTHS = [29, 10, 14, 33, 49, 67, 15, 18, 53, 14, 10, 32, 16, 45, 18];
const SUMMARY_WIDTHS = [6, 31, 14, 10, 10, 10, 12, 16, 12, 11, 14];

function text(value) {
  const content = String(value ?? "")
    .replace(/([?&](?:token|key|access_token|api_key)=)[^\s&#"'<>]+/gi, "$1[redacted]")
    .replace(/[\u0000-\u0008\u000B\u000C\u000E-\u001F]/g, "")
    .slice(0, 32767);
  return content.startsWith("=") ? "'" + content : content;
}

function evidence(row) {
  const lines = text(row.failure_detail).split(/\r?\n/).map(line => line.trim()).filter(Boolean);
  const headline = lines.find(line => /^(?:E\s+)?(?:AssertionError:|TimeoutError:|TTS failed|Failed:)/.test(line));
  const judge = lines.find(line => /^(?:E\s+)?Reason\s*:/.test(line));
  return [text(row.service_evidence), judge || headline || lines[0]]
    .filter(Boolean)
    .map(line => line.replace(/^E\s+/, "").slice(0, 380))
    .join("\n");
}

function textCell(sheet, cell, value) {
  sheet.getRange(cell).values = [[value]];
}

function formulaCell(sheet, cell, formula) {
  sheet.getRange(cell).formulas = [[formula]];
}

function banner(sheet, area, value, fill, size) {
  const range = sheet.getRange(area);
  range.merge();
  textCell(sheet, area.split(":")[0], value);
  range.format = {
    fill, font: { name: "Arial", size, bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center", verticalAlignment: "center",
  };
}

function setWidths(sheet, widths, rows) {
  widths.forEach((width, index) => {
    sheet.getRangeByIndexes(0, index, rows, 1).format.columnWidth = width;
  });
}

function header(sheet, row, columns) {
  const range = sheet.getRangeByIndexes(row - 1, 0, 1, columns.length);
  range.values = [columns];
  range.format = {
    fill: BLUE, font: { name: "Arial", size: 10, bold: true, color: "#FFFFFF" },
    horizontalAlignment: "center", verticalAlignment: "center", rowHeight: 23, wrapText: true,
  };
}

function resultColors(sheet, column, first, last) {
  const range = sheet.getRange(column + first + ":" + column + last);
  for (const [status, fill] of Object.entries({
    ...RESULT_FILLS, "All Pass": RESULT_FILLS.Pass, Partial: RESULT_FILLS.Skip, Review: RESULT_FILLS.Skip,
  })) {
    range.conditionalFormats.addCustom('$' + column + first + '="' + status + '"', {
      fill, font: { bold: true, color: DARK },
    });
  }
}

function body(sheet, first, count, width) {
  const range = sheet.getRangeByIndexes(first - 1, 0, count, width);
  range.format = {
    font: { name: "Arial", size: 10, color: DARK },
    verticalAlignment: "top", wrapText: true,
  };
}

function detailSheet(workbook, name, rows) {
  const sheet = workbook.worksheets.add(name);
  sheet.showGridLines = false;
  sheet.freezePanes.freezeRows(2);
  const last = rows.length + 2;
  setWidths(sheet, DETAIL_WIDTHS, last);
  banner(sheet, "A1:O1", name + " — Detailed Results", BLUE, 13);
  sheet.getRange("A1:O1").format.rowHeight = 27;
  const headers = name === "Digital farm videos" ? DETAIL_HEADERS.map((label, index) =>
    index === 7 ? "Video Status" : index === 8 ? "Video Evidence / Failure" : label
  ) : DETAIL_HEADERS;
  header(sheet, 2, headers);
  const entries = rows.map(row => [
    text(row.test_case_id), text(row.language), text(row.location), text(row.title),
    text(row.question), text(row.response), text(row.status), text(row.service_status),
    evidence(row), Number.isFinite(row.response_sec) ? row.response_sec : null,
    text(row.tts_status || "N/A"), text(row.tts_evidence),
    text(row.ai_verdict || "Not Evaluated"), text(row.ai_reason), text(row.ai_model),
  ]);
  sheet.getRangeByIndexes(2, 0, rows.length, DETAIL_HEADERS.length).values = entries;
  body(sheet, 3, rows.length, DETAIL_HEADERS.length);
  sheet.getRange("J3:J" + last).setNumberFormat('0.0" s"');
  ["B", "G", "H", "K", "M"].forEach(col => {
    sheet.getRange(col + "3:" + col + last).format.horizontalAlignment = "center";
  });
  entries.forEach((entry, index) => {
    const range = sheet.getRangeByIndexes(index + 2, 0, 1, DETAIL_HEADERS.length);
    if (index % 2 === 1) range.format.fill = ROW_BLUE;
    const lines = Math.max(...entry.map((value, col) => typeof value === "string" ?
      value.split("\n").reduce((sum, line) => sum + Math.max(1, Math.ceil(line.length / (DETAIL_WIDTHS[col] * 1.07))), 0)
      : 1));
    range.format.rowHeight = Math.min(405, Math.max(24, lines * 15 + 6));
  });
  resultColors(sheet, "G", 3, last);
  resultColors(sheet, "K", 3, last);
  resultColors(sheet, "M", 3, last);
  return { name, last };
}

function metric(sheet, pair, label, color) {
  const left = pair[0];
  const right = pair[1];
  const title = sheet.getRange(left + "4:" + right + "4");
  const value = sheet.getRange(left + "5:" + right + "6");
  title.merge();
  value.merge();
  textCell(sheet, left + "4", label);
  title.format = {
    fill: color, font: { name: "Arial", size: 10, bold: true, color: DARK },
    horizontalAlignment: "center", verticalAlignment: "center", rowHeight: 20,
  };
  value.format = {
    fill: color, font: { name: "Arial", size: 19, bold: true, color: DARK },
    horizontalAlignment: "center", verticalAlignment: "center", rowHeight: 23,
  };
}

function reference(group, column) {
  return "'" + group.name.replaceAll("'", "''") + "'!" + column + "3:" + column + group.last;
}

function count(range, value) {
  return 'COUNTIF(' + range + ',"' + value + '")';
}

function percentile95(rows) {
  const seconds = rows.map(row => row.response_sec).filter(Number.isFinite).sort((a, b) => a - b);
  if (seconds.length === 0) return null;
  const position = (seconds.length - 1) * 0.95;
  const lower = Math.floor(position);
  return seconds[lower] + (seconds[Math.ceil(position)] - seconds[lower]) * (position - lower);
}

const cases = JSON.parse(await fs.readFile(inputPath, "utf8"));
if (!Array.isArray(cases) || cases.length === 0) throw new Error("No test results to report.");

const grouped = new Map();
for (const row of cases) {
  if (!grouped.has(row.suite)) grouped.set(row.suite, []);
  grouped.get(row.suite).push(row);
}
const workbook = Workbook.create();
const overview = workbook.worksheets.add("Overview");
overview.showGridLines = false;
overview.tabColor = BLUE;
const groups = Array.from(grouped, ([name, rows]) => detailSheet(workbook, name.trim(), rows));
const finalRow = groups.length + 10;
setWidths(overview, SUMMARY_WIDTHS, finalRow + 2);
banner(overview, "A1:K1", "MahaVistaar — Daily Testing Report", BLUE, 16);
overview.getRange("A1:K1").format.rowHeight = 33;
banner(overview, "A2:K2", "Run started " + startedAt + "   |   " + groups.length + " use cases", MID_BLUE, 10);
overview.getRange("A2:K2").format.rowHeight = 21;
metric(overview, "AB", "Total Tests", "#E5EEF6");
metric(overview, "CD", "Passed", "#DEF1E3");
metric(overview, "EF", "Failed", "#FCE4E3");
metric(overview, "GH", "Pass Rate", "#E5EEF6");
metric(overview, "IK", "P95 Response Time", "#FFF2CC");
banner(overview, "A9:K9", "Use Case Results", BLUE, 12);
overview.getRange("A9:K9").format.rowHeight = 25;
header(overview, 10, ["#", "Use Case", "Status", "EN", "HI", "MR", "Pass Rate", "Avg Response", "TTS", "Cases", "AI Judge"]);
body(overview, 11, groups.length, 11);
overview.getRange("A11:K" + finalRow).format.rowHeight = 23;
overview.getRange("C11:K" + finalRow).format.horizontalAlignment = "center";

groups.forEach((group, index) => {
  const row = index + 11;
  const statuses = reference(group, "G");
  const languages = reference(group, "B");
  const durations = reference(group, "J");
  const tts = reference(group, "K");
  const ai = reference(group, "M");
  const passed = count(statuses, "Pass");
  const failed = count(statuses, "Fail") + "+" + count(statuses, "Error");
  if (index % 2 === 1) overview.getRange("A" + row + ":K" + row).format.fill = ROW_BLUE;
  textCell(overview, "A" + row, index + 1);
  textCell(overview, "B" + row, group.name);
  formulaCell(overview, "C" + row, '=IF(' + passed + '=J' + row + ',"All Pass",IF(' + passed + '>0,"Partial",IF(' + failed + '>0,"Fail","Skipped")))');
  ["EN", "HI", "MR"].forEach((lang, i) => {
    const total = count(languages, lang);
    const selectedPasses = 'COUNTIFS(' + languages + ',"' + lang + '",' + statuses + ',"Pass")';
    formulaCell(overview, "DEF"[i] + row, '=IF(' + total + '=0,"—",' + selectedPasses + '&"/"&' + total + ')');
  });
  formulaCell(overview, "G" + row, "=" + passed + "/J" + row);
  formulaCell(overview, "H" + row, '=IF(COUNT(' + durations + ')=0,"—",AVERAGE(' + durations + "))");
  const audioPass = count(tts, "Pass");
  const audioTotal = audioPass + "+" + count(tts, "Fail");
  formulaCell(overview, "I" + row, '=IF(' + audioTotal + '=0,"—",' + audioPass + '&"/"&(' + audioTotal + '))');
  formulaCell(overview, "J" + row, "=COUNTA(" + reference(group, "A") + ")");
  const aiPass = count(ai, "Pass");
  const aiTotal = [aiPass, count(ai, "Fail"), count(ai, "Review")].join("+");
  formulaCell(overview, "K" + row, '=IF(' + aiTotal + '=0,"—",' + aiPass + '&"/"&(' + aiTotal + '))');
});

formulaCell(overview, "A5", "=SUM(J11:J" + finalRow + ")");
formulaCell(overview, "C5", "=" + groups.map(group => count(reference(group, "G"), "Pass")).join("+"));
formulaCell(overview, "E5", "=" + groups.flatMap(group => ["Fail", "Error"].map(status => count(reference(group, "G"), status))).join("+"));
formulaCell(overview, "G5", "=C5/A5");
textCell(overview, "I5", percentile95(cases) ?? "—");
overview.getRange("G5").setNumberFormat("0.0%");
overview.getRange("I5").setNumberFormat('0.0" s"');
overview.getRange("G11:G" + finalRow).setNumberFormat("0.0%");
overview.getRange("H11:H" + finalRow).setNumberFormat('0.0" s"');
resultColors(overview, "C", 11, finalRow);

const footnote = overview.getRange("A" + (finalRow + 2) + ":K" + (finalRow + 2));
footnote.merge();
textCell(overview, "A" + (finalRow + 2), "Language, TTS and AI Judge totals show passed / evaluated. Response time excludes judging and audio playback.");
footnote.format = {
  fill: "#E5EEF6", font: { name: "Arial", size: 9, color: DARK },
  verticalAlignment: "center", horizontalAlignment: "center", rowHeight: 24,
};
const judgeNote = overview.getRange("A" + (finalRow + 3) + ":K" + (finalRow + 3));
judgeNote.merge();
textCell(overview, "A" + (finalRow + 3), "An AI Fail fails the test case. FAQ answers and every visible suggestion card require an AI Pass.");
judgeNote.format = {
  font: { name: "Arial", size: 9, color: DARK },
  verticalAlignment: "center", horizontalAlignment: "center", rowHeight: 22,
};

workbook.recalculate();
const pass = cases.filter(row => row.status === "Pass").length;
const fail = cases.filter(row => row.status === "Fail" || row.status === "Error").length;
for (const [cell, value] of [["A5", cases.length], ["C5", pass], ["E5", fail]]) {
  if (overview.getRange(cell).values[0][0] !== value) throw new Error("Workbook totals disagree at " + cell);
}
await (await SpreadsheetFile.exportXlsx(workbook)).save(outputPath);
console.log("Dashboard saved for " + cases.length + " cases.");

if (process.env.MH_REPORT_PREVIEW_DIR) {
  const previewDir = process.env.MH_REPORT_PREVIEW_DIR;
  await fs.mkdir(previewDir, { recursive: true });
  for (const [name, range] of [["Overview", "A1:K" + (finalRow + 3)], ...groups.map(group => [group.name, "A1:O" + Math.min(4, group.last)])]) {
    const rendered = await workbook.render({ sheetName: name, range, scale: 1, format: "png" });
    await fs.writeFile(path.join(previewDir, name + ".png"), new Uint8Array(await rendered.arrayBuffer()));
  }
}
