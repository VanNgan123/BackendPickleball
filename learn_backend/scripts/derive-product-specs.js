/**
 * Sinh bang "Thong so ky thuat" cho GIAY va VOT tu chinh TEN SAN PHAM.
 *
 *   node scripts/derive-product-specs.js --dry-run   # chi xem, khong ghi
 *   node scripts/derive-product-specs.js             # ghi vao database
 *   node scripts/derive-product-specs.js --force     # ghi de ca san pham da co specs
 *
 * NGUYEN TAC: KHONG BIA. Moi gia tri deu phai doc duoc tu ten san pham,
 * truong `brand` hoac danh muc - tuc la khach doi chieu lai duoc ngay tren trang.
 * Khong tim thay thi BO TRONG, khong doan.
 *
 * Mac dinh chi dien cho san pham dang KHONG co thong so nao, de khong de len
 * du lieu that da co san.
 */

require("dotenv").config();
const mongoose = require("mongoose");
const Product = require("../src/models/Product");
const Category = require("../src/models/Category");

const DRY_RUN = process.argv.includes("--dry-run");
const FORCE = process.argv.includes("--force");

const flatten = (v) =>
  String(v ?? "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();

/* ─── Ma san pham ────────────────────────────────────────────────────────
   Nike/Asics: FV5552-104, 1042A279-700, DR6966-005
   Adidas:     IH9936, IF0465, JP7313
   Babolat:    30F22629-1005                                              */
const extractCode = (name) => {
  const withDash = name.match(/\b([A-Z0-9]{4,10}-\d{3,4})\b/);
  if (withDash) return withDash[1];
  const adidas = name.match(/\b([A-Z]{2}\d{4,5})\b/);
  if (adidas) return adidas[1];
  return null;
};

/* ─── Mau sac ───────────────────────────────────────────────────────────
   Uu tien doan trong ngoac kep, neu khong thi lay chuoi tu mau lien tiep. */
const COLOR_WORDS = new Set(
  (
    "white black red blue green pink grey gray rose cream cobalt emerald silver gold " +
    "orange purple yellow navy smoke ash pearl lucid bright radiant dark light " +
    "multicolor estate flamingo ivory beige teal mint coral crimson scarlet " +
    "charcoal sand bone obsidian volt lime aqua sky royal rush"
  ).split(" ")
);

const extractColor = (name) => {
  const quoted = name.match(/[”“"']([^”“"']{3,40})[”“"']/);
  if (quoted) return quoted[1].trim();

  // Chuoi tu mau lien tiep dai nhat (vd "White Radiant Emerald")
  const tokens = name.replace(/[–—-]/g, " ").split(/\s+/);
  let best = [];
  let cur = [];
  for (const tk of tokens) {
    const word = tk.replace(/[^A-Za-z/]/g, "");
    const parts = word.split("/").filter(Boolean);
    const isColor = parts.length > 0 && parts.every((p) => COLOR_WORDS.has(p.toLowerCase()));
    if (isColor) {
      cur.push(word);
    } else {
      if (cur.length > best.length) best = cur;
      cur = [];
    }
  }
  if (cur.length > best.length) best = cur;
  if (!best.length) return null;
  // Chuan hoa chu hoa dau tu
  return best
    .map((w) =>
      w
        .split("/")
        .map((p) => p.charAt(0).toUpperCase() + p.slice(1).toLowerCase())
        .join(" / ")
    )
    .join(" ");
};

/* ─── Mat san (giay) ─────────────────────────────────────────────────── */
const extractSurface = (name) => {
  const f = flatten(name);
  if (/\ball court\b/.test(f)) return "Mọi mặt sân (All Court)";
  if (/\bhc\b/.test(f) || /hard court/.test(f)) return "Sân cứng (Hard Court)";
  if (/\bag\b/.test(f)) return "Sân cỏ nhân tạo (Artificial Grass)";
  if (/\bclay\b/.test(f)) return "Sân đất nện (Clay)";
  return null;
};

/* ─── Do day loi (vot) ───────────────────────────────────────────────── */
const extractCoreThickness = (name) => {
  const m = name.match(/\b(\d{2})\s*mm\b/i);
  return m ? `${m[1]}mm` : null;
};

/* ─── Chat lieu mat vot ──────────────────────────────────────────────── */
const extractFace = (name) => {
  const f = flatten(name);
  if (/\bt700\b/.test(f)) return "Sợi carbon T700";
  if (/carbon fiber|carbon fibre|\bcarbon\b/.test(f)) return "Sợi carbon";
  if (/fiberglass|fibreglass/.test(f)) return "Sợi thủy tinh (Fiberglass)";
  if (/\bgraphite\b/.test(f)) return "Graphite";
  return null;
};

/* ─── Phien ban dac biet ─────────────────────────────────────────────── */
const extractEdition = (name) => {
  const f = flatten(name);
  if (/limited edition/.test(f)) return "Phiên bản giới hạn (Limited Edition)";
  if (/ban hop/.test(f)) return "Bản hộp";
  return null;
};

/* ─── Dong san pham ──────────────────────────────────────────────────────
   Bo tien to danh muc, ten hang, ma san pham va cac cum marketing,
   phan con lai chinh la ten dong (vd "Perseus 3S Dual", "Jet Mach 3").   */
const MARKETING = [
  /chinh hang/gi, /hang chinh hang/gi, /ban hop/gi, /limited edition/gi,
  /\bchính hãng\b/gi, /\bHàng Chính hãng\b/gi, /\bBản Hộp\b/gi,
];

/**
 * Loc theo TUNG TU, so khop tren ban da bo dau.
 * Khong dung \b hay so sanh truc tiep voi chu tieng Viet: "Vợt" co the o dang
 * NFC hoac NFD tuy nguon du lieu, regex se truot mot cach im lang.
 */
const DROP_WORDS = new Set(
  (
    "giay vot pickleball tennis chinh hang ban hop limited edition " +
    "cua the thao nam nu moi"
  ).split(" ")
);

const extractModelLine = (name, brand) => {
  let s = name;
  // Bo mau trong ngoac va ma san pham truoc khi tach tu
  s = s.replace(/[”“"'][^”“"']*[”“"']/g, " ");
  const code = extractCode(name);
  if (code) s = s.split(code).join(" ");

  // Chi lay phan truoc dau gach dau tien (phan sau thuong la mau / marketing)
  const dashed = s.split(/[–—]|\s-\s/)[0];
  const brandFlat = flatten(brand || "");

  const kept = dashed
    .split(/\s+/)
    .map((w) => w.trim())
    .filter(Boolean)
    .filter((w) => {
      const f = flatten(w).replace(/[^a-z0-9]/g, "");
      if (!f) return false;
      if (DROP_WORDS.has(f)) return false;
      if (brandFlat && f === brandFlat) return false;
      if (/^\d{2}mm$/.test(f)) return false;
      if (COLOR_WORDS.has(f)) return false;
      return true;
    });

  const line = kept.join(" ").replace(/\s{2,}/g, " ").trim();
  if (line.length < 2 || line.length > 48) return null;
  if (!/[A-Za-z]/.test(line)) return null;
  return line;
};

/** Dung bang thong so cho mot san pham. Tra ve {} neu khong doc duoc gi. */
const buildSpecs = (product, kind) => {
  const name = product.name || "";
  const specs = {};

  if (product.brand) specs["Thương hiệu"] = product.brand;
  specs["Loại sản phẩm"] = kind === "giay" ? "Giày Pickleball" : "Vợt Pickleball";

  const line = extractModelLine(name, product.brand);
  if (line) specs["Dòng sản phẩm"] = line;

  const code = extractCode(name);
  if (code) specs["Mã sản phẩm"] = code;

  if (kind === "giay") {
    const surface = extractSurface(name);
    if (surface) specs["Mặt sân phù hợp"] = surface;
    const color = extractColor(name);
    if (color) specs["Màu sắc"] = color;
  } else {
    const core = extractCoreThickness(name);
    if (core) specs["Độ dày lõi"] = core;
    const face = extractFace(name);
    if (face) specs["Chất liệu mặt vợt"] = face;
    const color = extractColor(name);
    if (color) specs["Màu sắc"] = color;
    const edition = extractEdition(name);
    if (edition) specs["Phiên bản"] = edition;
  }

  return specs;
};

(async () => {
  if (!process.env.MONGO_DB) {
    console.error("Thieu bien moi truong MONGO_DB.");
    process.exit(1);
  }
  await mongoose.connect(process.env.MONGO_DB);
  console.log(DRY_RUN ? ">>> CHE DO THU (khong ghi database)\n" : ">>> GHI VAO DATABASE\n");

  const cats = await Category.find({}).lean();
  const catName = (id) => cats.find((c) => String(c._id) === String(id))?.name || "";

  const products = await Product.find({}).select("name brand categories specs").lean();
  const plan = [];

  for (const p of products) {
    const catText = flatten((p.categories || []).map(catName).join(" "));
    const kind = catText.includes("giay") ? "giay" : catText.includes("vot") ? "vot" : null;
    if (!kind) continue;

    const current = Object.keys(p.specs || {}).length;
    if (current > 0 && !FORCE) continue;

    const specs = buildSpecs(p, kind);
    if (Object.keys(specs).length <= 1) continue; // chi co "Loai san pham" thi bo qua
    plan.push({ id: p._id, name: p.name, kind, specs });
  }

  const giay = plan.filter((r) => r.kind === "giay");
  const vot = plan.filter((r) => r.kind === "vot");
  const avg = (rows) =>
    rows.length ? (rows.reduce((s, r) => s + Object.keys(r.specs).length, 0) / rows.length).toFixed(1) : "0";

  console.log(`Giày sẽ điền : ${giay.length} sản phẩm (trung bình ${avg(giay)} thông số)`);
  console.log(`Vợt sẽ điền  : ${vot.length} sản phẩm (trung bình ${avg(vot)} thông số)`);
  console.log("");
  console.log("=== 4 ví dụ GIÀY ===");
  giay.slice(0, 4).forEach((r) => {
    console.log("  " + r.name.slice(0, 68));
    Object.entries(r.specs).forEach(([k, v]) => console.log(`       ${k}: ${v}`));
  });
  console.log("=== 4 ví dụ VỢT ===");
  vot.slice(0, 4).forEach((r) => {
    console.log("  " + r.name.slice(0, 68));
    Object.entries(r.specs).forEach(([k, v]) => console.log(`       ${k}: ${v}`));
  });
  console.log("");

  if (DRY_RUN) {
    console.log("Che do thu: khong ghi gi. Bo --dry-run de ghi that.");
    await mongoose.disconnect();
    return;
  }
  if (!plan.length) {
    console.log("Khong co gi de cap nhat.");
    await mongoose.disconnect();
    return;
  }

  const result = await Product.bulkWrite(
    plan.map((r) => ({
      updateOne: {
        filter: { _id: r.id },
        update: { $set: { specs: { ...r.specs } } },
      },
    }))
  );
  console.log(`Da cap nhat: ${result.modifiedCount} san pham`);

  await mongoose.disconnect();
})().catch(async (err) => {
  console.error("LOI:", err.message);
  try {
    await mongoose.disconnect();
  } catch {
    /* bo qua */
  }
  process.exit(1);
});
