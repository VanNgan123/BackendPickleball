require("dotenv").config({ quiet: true });
const fs = require("fs");
const path = require("path");
const mongoose = require("mongoose");
const Category = require("./src/models/Category");
const Product = require("./src/models/Product");
const Order = require("./src/models/Order");
const productsData = require("./data/catalog-products.json");

const categories = [
  { name: "Vợt Pickleball", slug: "vot-pickleball" },
  { name: "Bóng Pickleball", slug: "bong-pickleball" },
  { name: "Giày Pickleball", slug: "giay-pickleball" },
  { name: "Phụ kiện Pickleball", slug: "phu-kien-pickleball" },
  { name: "Trang phục Pickleball", slug: "trang-phuc-pickleball" },
];

const args = new Set(process.argv.slice(2));
const dryRun = args.has("--dry-run");
const replaceCatalog = args.has("--replace");
const forceReplace = args.has("--force");

function validateCatalog() {
  const errors = [];
  const categorySlugs = new Set(categories.map((category) => category.slug));
  const slugs = new Set();

  productsData.forEach((product, index) => {
    const label = `Sản phẩm #${index + 1} (${product.slug || "không có slug"})`;
    if (!product.name || product.name.length < 2) errors.push(`${label}: thiếu tên`);
    if (!product.slug || slugs.has(product.slug)) errors.push(`${label}: slug thiếu hoặc trùng`);
    if (!Number.isFinite(product.price) || product.price <= 0) errors.push(`${label}: giá không hợp lệ`);
    if (product.salePrice && product.salePrice >= product.price) errors.push(`${label}: giá giảm không hợp lệ`);
    if (!product.description || product.description.length < 20) errors.push(`${label}: mô tả quá ngắn`);
    if (!categorySlugs.has(product.catSlug)) errors.push(`${label}: category không hợp lệ`);
    if (!Array.isArray(product.image) || product.image.length === 0) errors.push(`${label}: thiếu ảnh`);
    if (product.image?.some((url) => !/^https:\/\//i.test(url))) errors.push(`${label}: URL ảnh không hợp lệ`);
    if (!Number.isInteger(product.stock) || product.stock < 0) errors.push(`${label}: tồn kho không hợp lệ`);
    slugs.add(product.slug);
  });

  if (productsData.length !== 300) errors.push(`Cần đúng 300 sản phẩm, hiện có ${productsData.length}`);
  for (const category of categories) {
    if (!productsData.some((product) => product.catSlug === category.slug)) {
      errors.push(`Category ${category.slug} không có sản phẩm`);
    }
  }

  if (errors.length) {
    throw new Error(`Catalog không hợp lệ:\n- ${errors.join("\n- ")}`);
  }
}

async function backupCatalog() {
  const [products, existingCategories] = await Promise.all([
    Product.find().lean(),
    Category.find().lean(),
  ]);
  const backupDir = path.resolve(__dirname, ".catalog-backups");
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-");
  const backupFile = path.join(backupDir, `catalog-${timestamp}.json`);
  fs.mkdirSync(backupDir, { recursive: true });
  fs.writeFileSync(
    backupFile,
    `${JSON.stringify({ categories: existingCategories, products }, null, 2)}\n`,
    "utf8"
  );
  return backupFile;
}

async function seed() {
  validateCatalog();
  console.log(`✓ Đã kiểm tra ${productsData.length} sản phẩm trong file catalog`);

  if (dryRun) {
    console.log("✓ Dry-run hoàn tất, chưa thay đổi MongoDB");
    return;
  }
  if (!process.env.MONGO_DB) throw new Error("Thiếu biến môi trường MONGO_DB");

  await mongoose.connect(process.env.MONGO_DB);
  console.log("✓ Đã kết nối MongoDB");

  if (replaceCatalog) {
    const orderCount = await Order.countDocuments();
    if (orderCount > 0 && !forceReplace) {
      throw new Error(
        `Không thể --replace vì đang có ${orderCount} đơn hàng. `
        + "Dùng chế độ đồng bộ mặc định để giữ liên kết lịch sử; chỉ thêm --force khi đã chấp nhận rủi ro."
      );
    }
    const backupFile = await backupCatalog();
    await Product.deleteMany({});
    console.log(`✓ Đã sao lưu catalog cũ tại ${backupFile}`);
  }

  await Category.bulkWrite(
    categories.map((category) => ({
      updateOne: {
        filter: { slug: category.slug },
        update: { $set: category },
        upsert: true,
      },
    }))
  );
  const savedCategories = await Category.find({
    slug: { $in: categories.map((category) => category.slug) },
  }).lean();
  const categoryIds = Object.fromEntries(savedCategories.map((category) => [category.slug, category._id]));

  const result = await Product.bulkWrite(
    productsData.map((product) => ({
      updateOne: {
        filter: { slug: product.slug },
        update: {
          $set: {
            name: product.name,
            slug: product.slug,
            description: product.description,
            price: product.price,
            salePrice: product.salePrice ?? null,
            brand: product.brand,
            categories: [categoryIds[product.catSlug]],
            image: product.image,
            stock: product.stock,
            specs: product.specs || {},
          },
        },
        upsert: true,
      },
    })),
    { ordered: false }
  );

  console.log(`✓ Tạo mới: ${result.upsertedCount}; cập nhật/đối chiếu: ${result.matchedCount}`);
  console.log(`✓ Catalog nguồn hiện có: ${await Product.countDocuments({ "specs.Nguồn dữ liệu": /^https:\/\/thegioipickleball\.com\// })}`);
}

seed()
  .catch((error) => {
    console.error(`✗ Seed thất bại: ${error.message}`);
    process.exitCode = 1;
  })
  .finally(async () => {
    await mongoose.disconnect();
  });
