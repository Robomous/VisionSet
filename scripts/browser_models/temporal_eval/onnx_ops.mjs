const reader = (buf) => {
  let pos = 0;
  const varint = () => {
    let result = 0;
    let shift = 0;
    for (;;) {
      const byte = buf[pos++];
      result += (byte & 0x7f) * 2 ** shift;
      if (byte < 0x80) return result;
      shift += 7;
    }
  };
  return {
    done: () => pos >= buf.length,
    field() {
      const tag = varint();
      const wire = tag & 7;
      const number = Math.floor(tag / 8);
      if (wire === 0) return { number, wire, value: varint() };
      if (wire === 2) {
        const length = varint();
        const value = buf.subarray(pos, pos + length);
        pos += length;
        return { number, wire, value };
      }
      if (wire === 1) {
        pos += 8;
        return { number, wire };
      }
      if (wire === 5) {
        pos += 4;
        return { number, wire };
      }
      throw new Error(`unsupported protobuf wire type ${wire}`);
    },
  };
};

const walk = (buf, visit) => {
  const r = reader(buf);
  while (!r.done()) visit(r.field());
};

const countGraph = (buf, counts) => {
  walk(buf, (f) => {
    if (f.number !== 1 || f.wire !== 2) return;
    let domain = "";
    let opType = "";
    const subgraphs = [];
    walk(f.value, (n) => {
      if (n.wire !== 2) return;
      if (n.number === 4) opType = n.value.toString("utf8");
      else if (n.number === 7) domain = n.value.toString("utf8");
      else if (n.number === 5) {
        walk(n.value, (a) => {
          if ((a.number === 6 || a.number === 11) && a.wire === 2) subgraphs.push(a.value);
        });
      }
    });
    const key = `${domain || "ai.onnx"}::${opType}`;
    counts.set(key, (counts.get(key) ?? 0) + 1);
    for (const sub of subgraphs) countGraph(sub, counts);
  });
};

export const analyzeModel = (buf) => {
  const counts = new Map();
  const opsets = {};
  walk(buf, (f) => {
    if (f.wire !== 2) return;
    if (f.number === 7) countGraph(f.value, counts);
    else if (f.number === 8) {
      let domain = "";
      let version = 0;
      walk(f.value, (o) => {
        if (o.number === 1) domain = o.value.toString("utf8");
        else if (o.number === 2) version = o.value;
      });
      opsets[domain || "ai.onnx"] = version;
    }
  });
  let nodes = 0;
  for (const n of counts.values()) nodes += n;
  return { opsets, nodes, histogram: Object.fromEntries([...counts].sort()) };
};

const firstCell = (line) => line.split("|")[1]?.trim() ?? "";

export const parseWebgpuOperators = (markdown) => {
  const ops = new Set();
  for (const line of markdown.split("\n")) {
    if (!line.startsWith("|")) continue;
    const cell = firstCell(line).replace(/^\[([^\]]+)\].*$/, "$1");
    if (/^[A-Za-z][A-Za-z0-9_]*$/.test(cell) && cell !== "Operator") ops.add(cell);
  }
  return ops;
};

export const parseCpuOperators = (markdown) => {
  const ops = new Set();
  let inSection = false;
  let domain = "";
  for (const line of markdown.split("\n")) {
    if (line.startsWith("## ")) {
      inSection = line.trim() === "## Operators implemented by CPUExecutionProvider";
      domain = "";
      continue;
    }
    if (!inSection || !line.startsWith("|")) continue;
    const domainMatch = line.match(/\*\*Operator Domain:\*\*\s*\*([^*]+)\*/);
    if (domainMatch) {
      domain = domainMatch[1];
      continue;
    }
    const cell = firstCell(line);
    if (domain && /^[A-Za-z][A-Za-z0-9_]*$/.test(cell)) ops.add(`${domain}::${cell}`);
  }
  return ops;
};
