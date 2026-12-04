// scripts/export.js —— 被 lceda CLI `invoke` 调用：从打开的工程导出生产包、
// Protel2 网表与焊盘级真值（pad-truth）。
//
// 由 export-production.sh 组装调用：
//   lceda invoke --session <id> --ext-uuid eda --code-file export.js \
//     --args '{"dir":"<输出目录>/"}'
//
// 与原型 verify/export.js 的区别：
//   - 去掉 BLINK_NET / BLINK_BOM / BLINK_GERBER 等 blink 专用命名；
//   - 网表 / BOM / Gerber 基础名从工程信息推导，取不到回退默认名；
//   - 任一关键产物缺失显式 throw，不允许静默产出空文件；
//   - pad-truth 由本脚本直接落盘，坐标单位声明 mil（客户端焊盘 API 给 mil）。

const DIR = String((__CLI__.args && __CLI__.args.dir) || '');
if (!DIR.endsWith('/')) {
  throw new Error('args.dir 必须以 / 结尾（否则 saveFileToFileSystem 会把 uri 当成完整文件名）: ' + DIR);
}

async function saveText(name, text, mime) {
  const ok = await eda.sys_FileSystem.saveFileToFileSystem(
    DIR, new Blob([text], { type: mime || 'text/plain' }), name);
  if (!ok) throw new Error('saveFileToFileSystem 落盘失败: ' + name);
}

// 兼容 getter 与字段两种读法：先试 getState_*() 方法，再回退裸字段。
function readState(obj, getter, field) {
  if (obj == null) return undefined;
  if (typeof obj[getter] === 'function') {
    try { return obj[getter](); } catch (e) { return undefined; }
  }
  return obj[field];
}

// ---------- 工程信息 ----------
// 工程树异步加载：先等就绪屏障，再轮询工程信息直到非空（直读可能拿到 undefined）。
let projRaw = null;
try { await eda.dmt_Project.waitForReady(undefined, 30000); } catch (e) { /* 屏障不可用时按就绪处理 */ }
for (let i = 0; i < 20; i++) {
  projRaw = await eda.dmt_Project.getCurrentProjectInfo();
  const arr = Array.isArray(projRaw && projRaw.data) ? projRaw.data
    : (Array.isArray(projRaw) ? projRaw : []);
  if (arr.length) break;
  await new Promise((r) => setTimeout(r, 500));
}
if (!projRaw) throw new Error('getCurrentProjectInfo 返回空，工程未就绪');
const projArr = Array.isArray(projRaw.data) ? projRaw.data
  : (Array.isArray(projRaw) ? projRaw : []);
if (projArr.length === 0) throw new Error('工程信息为空，无法定位原理图 / PCB');
const d = projArr[0];

const schem = d.schematic || {};
const pages = schem.page || schem.pages || [];
if (pages.length === 0) throw new Error('工程内未找到原理图页面');
const pageUuid = pages[0].uuid;
const pcbUuid = d.pcb ? d.pcb.uuid : null;

const netBase = d.friendlyName || d.name || d.uuid || 'PCB';

const out = { dir: DIR, files: {} };

// ---------- 原理图：等待一致后导出网表 ----------
const schTab = await eda.dmt_EditorControl.openDocument(pageUuid);
await eda.dmt_EditorControl.waitForDocumentReady(schTab);
await eda.sch_Document.waitForAllDocsConsistent({ timeoutMs: 60000 });

const net = await eda.sch_ManufactureData.getNetlistFile(netBase + '_NET', 'Protel2');
if (!net) throw new Error('getNetlistFile 返回空（Protel2 网表未导出）');
const netTxt = await net.text();
if (!netTxt || !netTxt.trim()) throw new Error('Protel2 网表文本为空');
await saveText('netlist.net', netTxt, 'text/plain');
out.files['netlist.net'] = netTxt.length;

// 原理图 BOM（可选；缺失不阻塞核验主路径）
try {
  const bom = await eda.sch_ManufactureData.getBomFile(netBase + '_BOM', 'csv');
  if (bom) {
    const bomTxt = await bom.text();
    await saveText('bom.csv', bomTxt, 'text/csv');
    out.files['bom.csv'] = bomTxt.length;
  }
} catch (e) {
  out.bomErr = String(e);
}

// ---------- PCB：Gerber 包 + 坐标文件 + 焊盘真值 ----------
if (!pcbUuid) throw new Error('工程内未找到 PCB 文档（pcbUuid 为空）');

const pcbTab = await eda.dmt_EditorControl.openDocument(pcbUuid);
await eda.dmt_EditorControl.waitForDocumentReady(pcbTab);

const gerber = await eda.pcb_ManufactureData.getGerberFile(netBase + '_GERBER');
if (!gerber) throw new Error('getGerberFile 返回空（Gerber 整包未导出）');
const gerberOk = await eda.sys_FileSystem.saveFileToFileSystem(DIR, gerber, 'gerber.zip');
if (!gerberOk) throw new Error('gerber.zip 落盘失败');
out.files['gerber.zip'] = gerber.size || gerber.byteLength || 0;

try {
  const pnp = await eda.pcb_ManufactureData.getPickAndPlaceFile(netBase + '_PNP', 'csv');
  if (pnp) {
    const pnpTxt = await pnp.text();
    await saveText('pnp.csv', pnpTxt, 'text/csv');
    out.files['pnp.csv'] = pnpTxt.length;
  }
} catch (e) {
  out.pnpErr = String(e);
}

// 焊盘真值：先取全部焊盘，再经器件反查补位号 ref。
const allPads = await eda.pcb_PrimitivePad.getAll();
if (!allPads || allPads.length === 0) {
  throw new Error('PCB 焊盘列表为空，pad-truth 不可用（不产出空真值文件）');
}

const padDesignator = {};
try {
  const comps = await eda.pcb_PrimitiveComponent.getAll();
  for (const comp of (comps || [])) {
    const cid = readState(comp, 'getState_PrimitiveId', 'primitiveId') || '';
    const des = readState(comp, 'getState_Designator', 'designator')
      || comp.ref || '';
    let pins = [];
    try {
      pins = await eda.pcb_PrimitiveComponent.getAllPinsByPrimitiveId(cid);
    } catch (e) {
      pins = [];
    }
    for (const pin of pins) {
      const pid = readState(pin, 'getState_PrimitiveId', 'primitiveId') || '';
      if (pid) padDesignator[pid] = des;
    }
  }
} catch (e) {
  out.compMapErr = String(e);
}

const pads = allPads.map((pad) => {
  const pid = readState(pad, 'getState_PrimitiveId', 'primitiveId') || '';
  const entry = {
    num: String(readState(pad, 'getState_PadNumber', 'padNumber') ?? ''),
    net: readState(pad, 'getState_Net', 'net') || '',
    layer: readState(pad, 'getState_Layer', 'layer'),
    x: readState(pad, 'getState_X', 'x'),
    y: readState(pad, 'getState_Y', 'y'),
    rot: readState(pad, 'getState_Rotation', 'rotation') ?? 0,
    ref: padDesignator[pid] || pad.designator || pad.ref || '',
  };
  const shape = readState(pad, 'getState_Shape', 'shape');
  const width = readState(pad, 'getState_Width', 'width');
  const height = readState(pad, 'getState_Height', 'height');
  if (shape != null) entry.shape = shape;
  if (width != null) entry.width = width;
  if (height != null) entry.height = height;
  return entry;
});

const truth = { lengthUnit: 'mil', padCount: pads.length, pads };
await saveText('pad-truth.json', JSON.stringify(truth, null, 2), 'application/json');
out.files['pad-truth.json'] = pads.length;
out.padCount = pads.length;

return out;
