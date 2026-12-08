/**
 * Tai ve va luu noi bo nhung anh san pham dang HONG tren trinh duyet.
 *
 *   node scripts/localize-broken-images.js --dry-run
 *   node scripts/localize-broken-images.js
 *   node scripts/localize-broken-images.js --ids 6ae8...,6ae8...
 *
 * Boi canh: 10 san pham co anh tro sang thegioipickleball.com / media.tgcl.vn.
 * Trinh duyet CHAN cac anh nay (ERR_BLOCKED_BY_ORB) nen khach thay o trong.
 * Tai ve phia may chu thi khong bi chan, luu vao /uploads roi tro lai cho noi bo.
 *
 * Anh duoc chuyen sang WebP giong het pipeline upload hien co (uploadMiddleware).
 */

require("dotenv").config();
const fs = require("fs");
const path = require("path");
const crypto = require("crypto");
const mongoose = require("mongoose");
const axios = require("axios");
const sharp = require("sharp");
const Product = require("../src/models/Product");

const DRY_RUN = process.argv.includes("--dry-run");
const idsArg = process.argv.indexOf("--ids");
const ONLY_IDS =
  idsArg > -1 && process.argv[idsArg + 1]
    ? process.argv[idsArg + 1].split(",").map((s) => s.trim()).filter(Boolean)
    : null;

const UPLOADS = path.join(__dirname, "..", "uploads");
// User-Agent chung chung, khong kem bat ky thong tin ca nhan nao
const UA = "Mozilla/5.0 (compatible; CatalogImageFetcher/1.0)";

/** Danh sach san pham can xu ly: doc tu file do trinh duyet sinh ra, hoac --ids */
const BROKEN_FILE = path.join(__dirname, "..", "data", "broken-images.json");

const taiMot = async (url) => {
  const res = await axios.get(url, {
    responseType: "arraybuffer",
    timeout: 20000,
    maxContentLength: 12 * 1024 * 1024,
    headers: { "User-Agent": UA, Accept: "image/*" },
  });
  return Buffer.from(res.data);
};

const luuWebp = async (buffer, goiY) => {
  const ten = `${Date.now()}-${crypto.randomBytes(5).toString("hex")}-${goiY}.webp`;
  const dich = path.join(UPLOADS, ten);
  await sharp(buffer)
    .rotate()
    .resize(1200, 1200, { fit: "inside", withoutEnlargement: true })
    .webp({ quality: 82 })
    .toFile(dich);
  return `/uploads/${ten}`;
};

(async () => {
  if (!process.env.MONGO_DB) {
    console.error("Thieu bien moi truong MONGO_DB.");
    process.exit(1);
  }
  if (!fs.existsSync(UPLOADS)) fs.mkdirSync(UPLOADS, { recursive: true });

  await mongoose.connect(process.env.MONGO_DB);
  console.log(DRY_RUN ? ">>> CHE DO THU (khong tai, khong ghi)\n" : ">>> TAI ANH VA GHI DATABASE\n");

  let ids = ONLY_IDS;
  if (!ids) {
    if (!fs.existsSync(BROKEN_FILE)) {
      console.error(`Khong tim thay ${BROKEN_FILE}. Dung --ids hoac tao file nay truoc.`);
      await mongoose.disconnect();
      process.exit(1);
    }
    ids = JSON.parse(fs.readFileSync(BROKEN_FILE, "utf8")).map((x) => x.id);
  }

  const products = await Product.find({ _id: { $in: ids } }).select("name image");
  console.log(`San pham can xu ly: ${products.length}\n`);

  let tongTai = 0;
  let tongLoi = 0;

  for (const p of products) {
    const ngoai = (p.image || []).filter((u) => /^https?:\/\//i.test(u));
    const noiBo = (p.image || []).filter((u) => !/^https?:\/\//i.test(u));
    console.log(`• ${p.name.slice(0, 56)}`);
    console.log(`    ${ngoai.length} ảnh ngoài, ${noiBo.length} ảnh nội bộ`);

    if (DRY_RUN) {
      ngoai.slice(0, 3).forEach((u) => console.log(`      sẽ tải: ${u.slice(0, 78)}`));
      continue;
    }

    const moi = [...noiBo];
    for (const url of ngoai) {
      try {
        const buf = await taiMot(url);
        const duong = await luuWebp(buf, "sp");
        moi.push(duong);
        tongTai += 1;
        console.log(`      OK  -> ${duong}`);
      } catch (err) {
        tongLoi += 1;
        console.log(`      LỖI (${err.message.slice(0, 48)}) -> bỏ qua: ${url.slice(0, 60)}`);
      }
    }

    if (moi.length === 0) {
      console.log("      !! Không tải được ảnh nào, GIỮ NGUYÊN ảnh cũ để không mất dữ liệu");
      continue;
    }
    p.image = moi;
    await p.save();
    console.log(`      đã cập nhật: ${moi.length} ảnh nội bộ`);
  }

  console.log("");
  console.log(DRY_RUN ? "Che do thu: khong tai gi." : `Tai thanh cong: ${tongTai} anh | that bai: ${tongLoi}`);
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
