import { solve, evaluateManual, catalog } from "./index.mjs";
const allowed = new Set(catalog.map(o => o.name));
self.onmessage = (ev) => {
  const msg = ev.data || {};
  try {
    const input = msg.input ? { ...msg.input, operators: (msg.input.operators || []).filter(o => allowed.has(o.name)) } : msg.input;
    if (!input || !input.operators || !input.operators.length) throw new Error("名单中没有可用于排班的终末地干员");
    if (msg.action === "manual") {
      const result = evaluateManual(input, msg.assignments);
      self.postMessage({ id: msg.id, ok: true, result });
    } else {
      const result = solve(input);
      self.postMessage({ id: msg.id, ok: true, result });
    }
  } catch (err) {
    self.postMessage({ id: msg.id, ok: false, error: (err && err.message) || String(err) });
  }
};
