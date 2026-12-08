/**
 * Gan danh sach size cho cac san pham that su can size.
 *
 *   node scripts/assign-product-sizes.js --dry-run   # chi xem, khong ghi
 *   node scripts/assign-product-sizes.js             # ghi vao database
 *   node scripts/assign-product-sizes.js --reset     # xoa sizes cua san pham khong can
 *
 * Quy tac:
 *   - Danh muc "Giay"        -> size so. Uu tien doc dai tu specs.size ("39-44"),
 *                               khong co thi dung mac dinh 36-45.
 *   - Ao / quan / vay        -> S, M, L, XL, XXL
 *   - Tat / vo chan          -> S, M, L
 *   - Bang / bo / dai bao ve -> S, M, L, XL
 *   - Con lai (vot, bong, mu, balo, tui, bao vot, phu kien) -> KHONG co size
 *
 * Ton kho dung chung cho moi size (xem ProductSizeService).
 */

require("dotenv").config();
const mongoose = require("mongoose");
const Product = require("../src/models/Product");
const Category = require("../src/models/Category");

const DRY_RUN = process.argv.includes("--dry-run");
const RESET = process.argv.includes("--reset");

const flatten = (value) =>
  String(value ?? "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase();

const DEFAULT_SHOE_SIZES = ["36", "37", "38", "39", "40", "41", "42", "43", "44", "45"];
const APPAREL_SIZES = ["S", "M", "L", "XL", "XXL"];
const SOCK_SIZES = ["S", "M", "L"];
const BRACE_SIZES = ["S", "M", "L", "XL"];

/** "39-44" -> ["39","40",...,"44"]; tra ve null neu khong doc duoc */
const sizesFromRange = (raw) => {
  const match = String(raw ?? "").match(/(\d{2})\s*[-–—]\s*(\d{2})/);
  if (!match) return null;
  const from = Number(match[1]);
  const to = Number(match[2]);
  if (!Number.isFinite(from) || !Number.isFinite(to)) return null;
  if (from < 30 || to > 50 || to < from || to - from > 15) return null;
  const out = [];
  for (let s = from; s <= to; s += 1) out.push(String(s));
  return out;
};

/** Tra ve mang size cho san pham, hoac [] neu san pham khong can size. */
const decideSizes = (product, categoryNames) => {
  const name = flatten(product.name);
  const cats = flatten(categoryNames.join(" "));

  // Nhung thu chac chan khong co size, chan truoc vi ten de khop nham
  const NO_SIZE = /^(mu |non |balo|tui |bao vot|bao dung|banh |bong |vot |cuon|can |luoi|binh |khan |day |tay |tui bao)/;
  if (NO_SIZE.test(name)) return [];
  if (/\b(vot|bong|banh)\b/.test(name) && !/giay/.test(name)) return [];

  // Giay: theo danh muc hoac ten
  if (cats.includes("giay") || /^giay/.test(name)) {
    return sizesFromRange(product.specs?.size) || DEFAULT_SHOE_SIZES;
  }

  if (/^(tat|vo chan)/.test(name)) return SOCK_SIZES;
  if (/(bang bao ve|bo dau goi|dai bao ve|bo bap|bang co tay|bang khuyu)/.test(name)) {
    return BRACE_SIZES;
  }
  if (/^(ao|quan|vay|bo do)/.test(name)) return APPAREL_SIZES;

  return [];
};

(async () => {
  if (!process.env.MONGO_DB) {
    console.error("Thieu bien moi truong MONGO_DB.");
    process.exit(1);
  }
  await mongoose.connect(process.env.MONGO_DB);
  console.log(DRY_RUN ? ">>> CHE DO THU (khong ghi database)\n" : ">>> GHI VAO DATABASE\n");

  const categories = await Category.find({}).lean();
  const catNameById = new Map(categories.map((c) => [String(c._id), c.name]));
  const products = await Product.find({}).lean();

  const plan = [];
  for (const product of products) {
    const catNames = (product.categories || []).map(
      (id) => catNameById.get(String(id)) || ""
    );
    const wanted = decideSizes(product, catNames);
    const current = Array.isArray(product.sizes) ? product.sizes : [];
    const same =
      wanted.length === current.length && wanted.every((s, i) => s === current[i]);
    if (same) continue;
    if (wanted.length === 0 && !RESET) continue;
    plan.push({ product, wanted, current });
  }

  const added = plan.filter((p) => p.wanted.length > 0);
  const cleared = plan.filter((p) => p.wanted.length === 0);

  console.log(`Tong san pham          : ${products.length}`);
  console.log(`Se gan size            : ${added.length}`);
  console.log(`Se xoa size (--reset)  : ${cleared.length}`);
  console.log("");

  const grouped = new Map();
  for (const row of added) {
    const key = row.wanted.join(",");
    grouped.set(key, (grouped.get(key) || 0) + 1);
  }
  console.log("=== Nhom size se gan ===");
  for (const [key, count] of grouped) {
    console.log(`   [${key}]  -> ${count} san pham`);
  }
  console.log("");
  console.log("=== 10 vi du ===");
  for (const row of added.slice(0, 10)) {
    console.log(`   ${row.product.name.slice(0, 58)}`);
    console.log(`        ${row.wanted.join(", ")}`);
  }
  console.log("");

  if (DRY_RUN) {
    console.log("Che do thu: khong ghi gi. Bo --dry-run de ghi that.");
    await mongoose.disconnect();
    return;
  }

  const ops = plan.map((row) => ({
    updateOne: {
      filter: { _id: row.product._id },
      update: { $set: { sizes: row.wanted } },
    },
  }));
  if (ops.length === 0) {
    console.log("Khong co gi de cap nhat.");
    await mongoose.disconnect();
    return;
  }
  const result = await Product.bulkWrite(ops);
  console.log(`Da cap nhat: ${result.modifiedCount} san pham`);

  const withSizes = await Product.countDocuments({ "sizes.0": { $exists: true } });
  console.log(`Tong san pham dang co size: ${withSizes}/${products.length}`);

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
