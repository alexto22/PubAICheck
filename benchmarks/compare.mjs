// Maintenance test only. Nothing from this script is loaded by the skill.
// Input contains synthetic examples and eight hash-pinned TypeScript modules.
import { stripTypeScriptTypes } from "node:module";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
const { code, texts, workbook, curves, models } = JSON.parse(readFileSync(0, "utf8"));
const pin = JSON.parse(readFileSync(new URL("./pin.json", import.meta.url)));
function link(file, mapping = {}) {
  const value = code[file];
  if (createHash("sha256").update(value).digest("hex") !== pin.files[file])
    throw Error("Upstream module did not match the reviewed snapshot.");
  let src = stripTypeScriptTypes(value);
  for (const [key, location] of Object.entries(mapping))
    src = src.replace(JSON.stringify(key), JSON.stringify(location));
  return "data:text/javascript;base64," + Buffer.from(src).toString("base64");
}
const stat = link("forensics/statcheck.ts");
const proof = link("proof.ts", {"./forensics/statcheck": stat});
const advanced = await import(link("forensics/advanced.ts", {"../proof":proof, "./statcheck":stat}));
const arithmetic = await import(link("forensics/numbers.ts", {"../proof":proof}));
const grim = await import(link("forensics/grim.ts"));
const stats = await import(stat);
const xray = await import(link("forensics/xray-sheet.ts"));
const spectra = await import(link("forensics/spectra.ts"));
const audit = await import(link("forensics/code-audit.ts"));
const start = performance.now();
const traces = models.map((content,i)=>audit.auditMlCodeFiles(
  [{ name: "model"+i+".py",content }],"synthetic").findings.map(x=>x.rule));
const text = texts.map(t => ({
  stat: stats.runStatCheck(t).length,
  arithmetic: arithmetic.scanNumbers(t).length,
  grim: grim.runGrimScan(t).length,
  eta: advanced.scanAnovaEta(t).length,
  ratio: advanced.scanRegressionCi(t).length,
  ml: advanced.scanMlMetrics(t).length,
  baseline: advanced.scanCarlisleBaseline(t).length,
  cues: advanced.scanContextGuardrails(t).map(c=>c.kind)
}));
const data = Uint8Array.from(Buffer.from(workbook,"base64")).buffer;
const report = await xray.analyzeXlsxBuffer(data,"test.xlsx");
const hits = report.anomalies.map(a => ({kind:a.kind,location:a.location,sheet:a.sheet,cells:a.cells}));
const series = curves.map((points,i)=>({id:String(i),label:String(i),source:"test",points}));
const sweep = spectra.sweepSpectraPairs(series);
console.log(JSON.stringify({text, traces, hits, parsed:report.summary, sweep, elapsed_ms:performance.now()-start}));
