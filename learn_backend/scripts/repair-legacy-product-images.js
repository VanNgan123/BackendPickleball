/* eslint-disable no-console */
require("dotenv").config({ quiet: true });
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");
const axios = require("axios");
const mongoose = require("mongoose");
const Product = require("../src/models/Product");

const repairs = {
  "bong-franklin-x40": {
    source: "https://thegioipickleball.com/bong-pickleball-franklin-x40-outdoor/",
    images: [
      "https://thegioipickleball.com/wp-content/uploads/2025/05/20260122_2a4fTNVDnG.jpeg",
    ],
  },
  "bong-passion-indoor-6": {
    source: "https://pickleball.vn/bong-pickleball/bong-pickleball-passion-4-qua.html",
    note: "Nguồn hiện hành xác nhận model Passion indoor 26 lỗ; quy cách hiện bán là 4 quả.",
    images: [
      "https://pickleball.vn/images/977/thumbs/img-3620-1200x1200.jpg",
      "https://pickleball.vn/images/978/thumbs/img-3618-700x700xcrop.webp",
      "https://pickleball.vn/images/979/thumbs/img-3622-700x700xcrop.webp",
    ],
  },
  "chai-xit-haso-pro-100ml": {
    source: "https://thegioipickleball.com/chai-xit-ve-sinh-mat-vot-pickleball-haso/",
    images: [
      "https://thegioipickleball.com/wp-content/uploads/2026/04/Chai-xit-ve-sinh-vot-Pickleball-Haso-Pro.png",
      "https://thegioipickleball.com/wp-content/uploads/2026/04/31f2f39f-b9c5-4e8f-bfe8-6f8969effb33.jpg",
      "https://thegioipickleball.com/wp-content/uploads/2026/04/89aeaab9-f0e5-43ae-9135-d12a339c45b4.jpg",
      "https://thegioipickleball.com/wp-content/uploads/2026/04/094aa98f-81b0-4ff6-8756-1d53e37f031b.jpg",
    ],
  },
  "cuon-can-kamito-pro": {
    source: "https://votpickleballvn.com/product/cuon-can-vot-pickleball-kamito-chinh-hang/",
    images: [
      "https://votpickleballvn.com/wp-content/uploads/2025/10/CUON-CAN-VOT-PICKLEBALL-KAMITO-PU-110-LOAI-0.6-.jpg",
    ],
  },
  "luoi-pickleball-zocker": {
    source: "https://thethaokhoinguyen.com/s/bo-tru-luoi-pickleball-zocker/",
    images: [
      "https://thethaokhoinguyen.com/wp-content/uploads/2024/09/bo-tru-luoi-pickleball-zockerj6lCI.webp",
      "https://thethaokhoinguyen.com/wp-content/uploads/2024/09/chi-tiet-tru-luoi-pickleball-zocker-gia-re3cZnJ.webp",
      "https://thethaokhoinguyen.com/wp-content/uploads/2024/09/chi-tiet-tru-luoi-zockerMUgIu.webp",
      "https://thethaokhoinguyen.com/wp-content/uploads/2024/09/diem-cang-luoi-bo-tru-pickleball-zockerYY3K5.webp",
      "https://thethaokhoinguyen.com/wp-content/uploads/2024/09/tru-luoi-pickleball-zocker-gia-reulXV6.webp",
    ],
  },
  "mu-nike-dri-fit": {
    source: "https://maxxsport.com.vn/mu-luoi-trai-nike-unisex-fb5371-011",
    images: [
      "https://bizweb.dktcdn.net/100/340/361/products/u-plus-nk-plus-df-plus-club-plus-cap-plus-s-plus-cb-plus-mtfut-plus-l.png?v=1790991595090",
      "https://bizweb.dktcdn.net/thumb/1024x1024/100/340/361/products/u-plus-nk-plus-df-plus-club-plus-cap-plus-s-plus-cb-plus-mtfut-plus-l-c99faa0a-29d3-4c13-abd3-8b08c90ca9cd.png?v=1790991595090",
    ],
  },
  "quan-short-adidas-ergo": {
    source: "https://www.adidas.ae/en/tennis-climacool-ergo-shorts/KB9662.html",
    images: [
      "https://assets.adidas.com/images/w_1880,f_auto,q_auto/154baf7cf7ee49e1bdd8628dab21344b_9366/KB9662_21_model.jpg",
      "https://assets.adidas.com/images/w_1880,f_auto,q_auto/08365d0d87164151a1448346624dd4fa_9366/KB9662_25_model.jpg",
    ],
  },
  "ao-polo-kamito-nam-2026": {
    source: "https://kamito.vn/products/ao-polo-pickleball-kamito-v4",
    note: "Tên cũ không có mã SKU; dùng mẫu polo pickleball nam Kamito V4 hiện hành.",
    images: [
      "https://cdn.hstatic.net/products/1000341630/variant_xanh-bich_1_dc85b381043c41ca890df25388d47baf_master.jpg",
      "https://cdn.hstatic.net/products/1000341630/variant_xanh-bich_2_027c723db433445d8cec1a4939e16e32_master.jpg",
      "https://cdn.hstatic.net/products/1000341630/variant_trang_1_1c9cf4151c4341b8995f59d17996331f_master.jpg",
      "https://cdn.hstatic.net/products/1000341630/variant_trang_2_ab534003253c49d58f2c608694dffc53_master.jpg",
      "https://cdn.hstatic.net/products/1000341630/variant_xanh-la_1_454c50e5565949d7ba833a457c9a28ff_master.jpg",
    ],
  },
  "vot-joola-hyperion-pro-iv-asia": {
    source: "https://shopvnb.com/vot-pickleball-joola-hyperion-pro-iv-asia-colorway.html",
    images: [
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-14mm-asia-colorway-chinh-hang_1758678009.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-14mm-asia-colorway-chinh-hang-1_1758678014.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-14mm-asia-colorway-chinh-hang-2_1758678024.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-14mm-asia-colorway-chinh-hang-3_1758678098.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-14mm-asia-colorway-chinh-hang-4_1758678120.webp",
    ],
  },
  "vot-joola-hyperion-pro-iv-vn": {
    source: "https://shopvnb.com/vot-pickleball-joola-hyperion-pro-iv-vietnam-colorway.html?cn=90",
    images: [
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-16mm-vietnam-colorway-chinh-hang_1758674254.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-16mm-vietnam-colorway-chinh-hang-1_1758674260.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-16mm-vietnam-colorway-chinh-hang-2_1758674266.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-16mm-vietnam-colorway-chinh-hang-3_1758674273.webp",
      "https://cdn.shopvnb.com/uploads/gallery/vot-pickleball-joola-hyperion-pro-iv-16mm-vietnam-colorway-chinh-hang-4_1758674277.webp",
    ],
  },
};

const http = axios.create({
  timeout: 20000,
  headers: { "User-Agent": "PickleballCatalogImageVerifier/1.0" },
  validateStatus: () => true,
});

async function verifyRemoteImage(url) {
  let response = await http.head(url);
  if (response.status === 403 || response.status === 405 || !response.headers["content-type"]) {
    response = await http.get(url, {
      headers: { Range: "bytes=0-1023" },
      responseType: "arraybuffer",
    });
  }
  const contentType = String(response.headers["content-type"] || "").toLowerCase();
  if (response.status < 200 || response.status >= 400 || !contentType.startsWith("image/")) {
    throw new Error(`Ảnh không truy cập được (${response.status}, ${contentType || "no content-type"}): ${url}`);
  }
}

function localImagePath(image) {
  if (!image?.startsWith("/uploads/")) return null;
  return path.resolve(__dirname, "../uploads", image.slice("/uploads/".length));
}

function hashFile(filePath) {
  return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex");
}

async function auditLegacyImages(products) {
  const errors = [];
  const localHashes = new Map();

  for (const product of products) {
    if (!Array.isArray(product.image) || product.image.length === 0) {
      errors.push(`${product.slug}: thiếu ảnh`);
      continue;
    }
    for (const image of product.image) {
      const localPath = localImagePath(image);
      if (localPath) {
        if (!fs.existsSync(localPath) || !fs.statSync(localPath).isFile() || fs.statSync(localPath).size === 0) {
          errors.push(`${product.slug}: file ảnh không tồn tại ${image}`);
          continue;
        }
        const hash = hashFile(localPath);
        if (!localHashes.has(hash)) localHashes.set(hash, new Set());
        localHashes.get(hash).add(product.slug);
      } else if (/^https:\/\//i.test(image)) {
        try {
          await verifyRemoteImage(image);
        } catch (error) {
          errors.push(`${product.slug}: ${error.message}`);
        }
      } else {
        errors.push(`${product.slug}: đường dẫn ảnh không hợp lệ ${image}`);
      }
    }
  }

  for (const [hash, slugs] of localHashes) {
    if (slugs.size > 1) errors.push(`Ảnh local trùng giữa nhiều sản phẩm (${hash.slice(0, 12)}): ${[...slugs].join(", ")}`);
  }
  return errors;
}

async function main() {
  if (!process.env.MONGO_DB) throw new Error("Thiếu biến môi trường MONGO_DB");

  const imageUrls = [...new Set(Object.values(repairs).flatMap((repair) => repair.images))];
  console.log(`Đang kiểm tra ${imageUrls.length} URL ảnh thay thế...`);
  for (const [index, url] of imageUrls.entries()) {
    await verifyRemoteImage(url);
    console.log(`✓ ${index + 1}/${imageUrls.length}`);
  }

  await mongoose.connect(process.env.MONGO_DB);
  const slugs = Object.keys(repairs);
  const products = await Product.find({ slug: { $in: slugs } }).lean();
  const foundSlugs = new Set(products.map((product) => product.slug));
  const missing = slugs.filter((slug) => !foundSlugs.has(slug));
  if (missing.length) throw new Error(`Không tìm thấy sản phẩm: ${missing.join(", ")}`);

  const backupDir = path.resolve(__dirname, "../.catalog-backups");
  fs.mkdirSync(backupDir, { recursive: true });
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-");
  const backupFile = path.join(backupDir, `legacy-images-${timestamp}.json`);
  fs.writeFileSync(
    backupFile,
    `${JSON.stringify(products.map(({ _id, name, slug, image, specs }) => ({ _id, name, slug, image, specs })), null, 2)}\n`,
    "utf8"
  );

  await Product.bulkWrite(
    Object.entries(repairs).map(([slug, repair]) => ({
      updateOne: {
        filter: { slug },
        update: {
          $set: {
            image: repair.images,
            "specs.Nguồn ảnh": repair.source,
            ...(repair.note ? { "specs.Ghi chú ảnh": repair.note } : {}),
          },
        },
      },
    }))
  );

  const allLegacy = await Product.find({
    slug: { $nin: require("../data/catalog-products.json").map((product) => product.slug) },
  }).select("name slug image").lean();
  const errors = await auditLegacyImages(allLegacy);
  if (errors.length) throw new Error(`Kiểm tra sau cập nhật thất bại:\n- ${errors.join("\n- ")}`);

  console.log(`✓ Đã cập nhật ảnh cho ${slugs.length} sản phẩm`);
  console.log(`✓ Đã kiểm tra đủ ${allLegacy.length} sản phẩm cũ; không thiếu ảnh, file/URL đều hợp lệ`);
  console.log(`✓ Bản sao trước cập nhật: ${backupFile}`);
}

main()
  .catch((error) => {
    console.error(`✗ ${error.message}`);
    process.exitCode = 1;
  })
  .finally(async () => {
    await mongoose.disconnect();
  });
