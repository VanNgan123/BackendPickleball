/**
 * Xoa cac khoa RAC trong `specs` cua san pham (sinh ra tu qua trinh cao du lieu).
 *
 *   node scripts/clean-product-specs.js --dry-run   # chi xem, khong ghi
 *   node scripts/clean-product-specs.js             # ghi vao database
 *
 * Vi sao phai xoa:
 *   - "Nguon du lieu" / "Nguon anh" : lo link website doi thu ra trang san pham
 *   - "Tinh trang kho"              : gia tri cu ("Con hang"), mau thuan voi stock that
 *   - "GIA BAN"                     : gia cu bang yen Nhat, sai hoan toan
 *   - "Danh muc nguon" / "Ghi chu anh" : ghi chu noi bo luc cao, khach khong can
 *
 * Gia va ton kho LUON lay tu API, khong bao gio tu specs.
 */

require("dotenv").config();
const mongoose = require("mongoose");
const Product = require("../src/models/Product");

const DRY_RUN = process.argv.includes("--dry-run");

/** Khoa bi xoa, so khop khong phan biet hoa thuong va dau tieng Viet. */
const JUNK_KEYS = [
  "Nguồn dữ liệu",
  "Nguồn ảnh",
  "Danh mục nguồn",
  "Ghi chú ảnh",
  "Tình trạng kho",
  "GIÁ BÁN",
];

const flatten = (value) =>
  String(value ?? "")
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .trim();

const JUNK_FLAT = new Set(JUNK_KEYS.map(flatten));
const isJunkKey = (key) => JUNK_FLAT.has(flatten(key));

(async () => {
  if (!process.env.MONGO_DB) {
    console.error("Thieu bien moi truong MONGO_DB.");
    process.exit(1);
  }
  await mongoose.connect(process.env.MONGO_DB);
  console.log(DRY_RUN ? ">>> CHE DO THU (khong ghi database)\n" : ">>> GHI VAO DATABASE\n");

  const products = await Product.find({}).select("name specs").lean();
  const plan = [];
  const removedCount = {};

  for (const product of products) {
    const specs = product.specs || {};
    const junk = Object.keys(specs).filter(isJunkKey);
    if (junk.length === 0) continue;

    const cleaned = {};
    for (const [key, value] of Object.entries(specs)) {
      if (!isJunkKey(key)) cleaned[key] = value;
    }
    junk.forEach((k) => {
      removedCount[k] = (removedCount[k] || 0) + 1;
    });
    plan.push({ id: product._id, name: product.name, junk, cleaned });
  }

  console.log(`Tong san pham          : ${products.length}`);
  console.log(`San pham can don       : ${plan.length}`);
  console.log("");
  console.log("=== So lan xuat hien cua tung khoa rac ===");
  Object.entries(removedCount)
    .sort((a, b) => b[1] - a[1])
    .forEach(([k, v]) => console.log(`   ${String(v).padStart(4)}  ${k}`));
  console.log("");
  console.log("=== 5 vi du ===");
  for (const row of plan.slice(0, 5)) {
    console.log(`   ${row.name.slice(0, 50)}`);
    console.log(`        xoa : ${row.junk.join(", ")}`);
    console.log(`        con : ${Object.keys(row.cleaned).join(", ") || "(khong con thong so nao)"}`);
  }
  console.log("");

  if (DRY_RUN) {
    console.log("Che do thu: khong ghi gi. Bo --dry-run de ghi that.");
    await mongoose.disconnect();
    return;
  }
  if (plan.length === 0) {
    console.log("Khong co gi de don.");
    await mongoose.disconnect();
    return;
  }

  const result = await Product.bulkWrite(
    plan.map((row) => ({
      updateOne: { filter: { _id: row.id }, update: { $set: { specs: row.cleaned } } },
    }))
  );
  console.log(`Da cap nhat: ${result.modifiedCount} san pham`);

  const conSot = await Product.countDocuments({
    $or: JUNK_KEYS.map((k) => ({ [`specs.${k}`]: { $exists: true } })),
  });
  console.log(`San pham con khoa rac: ${conSot}`);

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
