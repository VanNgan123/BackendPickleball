const slugify = require("slugify");
const Product = require("../models/Product");
const Category = require("../models/Category");
const { deleteImageFile, getImageUrls } = require("../middleware/uploadMiddleware");
const logger = require("../config/logger");

const escapeRegex = (value) => value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

const buildTextSearchQuery = (search, mode = "all", scope = "all") => {
  const terms = String(search || "")
    .trim()
    .split(/\s+/u)
    .filter(Boolean)
    .slice(0, 8)
    .map(escapeRegex);

  if (terms.length === 0) return null;

  const fieldsByScope = {
    all: ["name", "brand", "description"],
    catalog: ["name", "brand"],
  };
  const fields = fieldsByScope[scope] || fieldsByScope.all;
  const termQueries = terms.map((term) => ({
    $or: fields.map((field) => ({ [field]: { $regex: term, $options: "i" } })),
  }));

  return mode === "any" ? { $or: termQueries } : { $and: termQueries };
};

const parseCategories = (categories) => {
  if (!categories) return [];

  if (Array.isArray(categories)) {
    return categories.filter(Boolean);
  }

  if (typeof categories === "string") {
    const trimmedCategories = categories.trim();
    if (!trimmedCategories) return [];

    try {
      const parsedCategories = JSON.parse(trimmedCategories);
      return Array.isArray(parsedCategories)
        ? parsedCategories.filter(Boolean)
        : [parsedCategories];
    } catch {
      return [trimmedCategories];
    }
  }

  return [categories];
};

/**
 * Chuan hoa danh sach size.
 * Chap nhan mang, chuoi JSON '["39","40"]', hoac chuoi ngan cach bang dau phay "39, 40, 41".
 * Tra ve mang chuoi da trim, bo rong va bo trung (giu thu tu nhap).
 */
const parseSizes = (sizes) => {
  if (!sizes) return [];

  let list = sizes;
  if (typeof sizes === "string") {
    const trimmed = sizes.trim();
    if (!trimmed) return [];
    try {
      const parsed = JSON.parse(trimmed);
      list = Array.isArray(parsed) ? parsed : [parsed];
    } catch {
      list = trimmed.split(",");
    }
  }
  if (!Array.isArray(list)) list = [list];

  const cleaned = list.map((value) => String(value ?? "").trim()).filter(Boolean);
  return [...new Set(cleaned)];
};

const parseSpecs = (specs) => {
  if (!specs) return {};

  if (typeof specs === "object") {
    return specs;
  }

  if (typeof specs === "string") {
    const trimmedSpecs = specs.trim();
    if (!trimmedSpecs) return {};

    try {
      const parsedSpecs = JSON.parse(trimmedSpecs);
      if (parsedSpecs && typeof parsedSpecs === "object" && !Array.isArray(parsedSpecs)) {
        return parsedSpecs;
      }

      throw new Error("Specs must be a JSON object");
    } catch (error) {
      if (error.message === "Specs must be a JSON object") {
        throw error;
      }

      throw new Error("Specs phải là JSON hợp lệ");
    }
  }

  throw new Error("Specs phải là JSON hợp lệ");
};

const createProduct = async (data, imageUrls) => {
  const { name, price, categories, specs, stock, salePrice, brand, sizes } = data;

  if (!name || !price) throw new Error("Name or price is required");

  const slug = slugify(name, { lower: true, strict: true });

  const checkProduct = await Product.findOne({ slug });
  if (checkProduct) throw new Error("Product already exists");

  const parsedCategories = parseCategories(categories);

  if (parsedCategories.length > 0) {
    const found = await Category.find({ _id: { $in: parsedCategories } });
    if (found.length !== parsedCategories.length)
      throw new Error("Some category IDs do not exist");
  }

  const product = await Product.create({
    name,
    slug,
    price,
    salePrice: salePrice || null,
    brand: brand || null,
    categories: parsedCategories,
    specs: parseSpecs(specs),
    sizes: parseSizes(sizes),
    stock: stock || 0,
    image: imageUrls || [],
  });

  return product;
};

const getAllProduct = async (query = {}) => {
  try {
    const { page = 1 } = query;
    const pageNumber = Math.max(Number(page) || 1, 1);
    const parsedLimit = query.limit === undefined ? 12 : Number(query.limit);
    const limitNumber = Number.isFinite(parsedLimit) ? parsedLimit : 12;

    // limit=0 nghĩa là lấy tất cả (dùng cho Admin)
    if (limitNumber <= 0) {
      const products = await Product.find().populate("categories", "name slug").lean();
      return {
        products,
        pagination: {
          total: products.length,
          page: 1,
          limit: products.length,
          pages: 1,
        },
      };
    }

    const skip = (pageNumber - 1) * limitNumber;

    const [products, total] = await Promise.all([
      Product.find()
        .populate("categories", "name slug")
        .sort({ createdAt: -1 })
        .skip(skip)
        .limit(limitNumber)
        .lean(),
      Product.countDocuments(),
    ]);

    return {
      products,
      pagination: {
        total,
        page: pageNumber,
        limit: limitNumber,
        pages: Math.ceil(total / limitNumber),
      },
    };
  } catch (error) {
    logger.error({ err: error }, "Failed to get all products");
    throw error;
  }
};

// Tìm kiếm & lọc sản phẩm
const searchAndFilterProducts = async (filters = {}) => {
  try {
    const {
      search = "",
      category,
      minPrice = 0,
      maxPrice = Number.MAX_VALUE,
      minRating = 0,
      brand,
      promo,
      searchMode = "all",
      searchScope = "all",
      sort = "newest",
      page = 1,
      limit = 12,
    } = filters;

    const pageNumber = Math.max(Number(page) || 1, 1);
    const limitNumber = Math.max(Number(limit) || 12, 1);
    const minParsed = Number(minPrice);
    const maxParsed = Number(maxPrice);
    const min = Number.isFinite(minParsed) ? minParsed : 0;
    const max = Number.isFinite(maxParsed) ? maxParsed : Number.MAX_VALUE;

    // Build query
    let query = {};

    // Tìm kiếm theo tên, brand, description
    const textSearchQuery = buildTextSearchQuery(search, searchMode, searchScope);
    if (textSearchQuery) Object.assign(query, textSearchQuery);

    // Lọc theo danh mục
    if (category) {
      query.categories = category;
    }

    // Lọc theo giá
    query.price = { $gte: min, $lte: max };

    // Lọc theo brand
    if (brand) {
      query.brand = brand;
    }

    if (String(promo).toLowerCase() === "true") {
      query.salePrice = { $gt: 0 };
    }

    // Xây dựng sort option
    let sortOptions = {};
    switch (sort) {
      case "price_asc":
        sortOptions = { price: 1 };
        break;
      case "price_desc":
        sortOptions = { price: -1 };
        break;
      case "newest":
        sortOptions = { createdAt: -1 };
        break;
      case "best_seller":
        sortOptions = { stock: -1 };
        break;
      default:
        sortOptions = { createdAt: -1 };
    }

    // Pagination
    const skip = (pageNumber - 1) * limitNumber;

    const products = await Product.find(query)
      .populate("categories", "name slug")
      .sort(sortOptions)
      .skip(skip)
      .limit(limitNumber)
      .lean();

    // Tính tổng số sản phẩm
    const total = await Product.countDocuments(query);

    return {
      products,
      pagination: {
        total,
        page: pageNumber,
        limit: limitNumber,
        pages: Math.ceil(total / limitNumber),
      },
    };
  } catch (error) {
    logger.error({ err: error }, "Failed to search and filter products");
    throw error;
  }
};

const getProductById = async (id) => {
  try {
    const product = await Product.findById(id).populate("categories", "name slug").lean();
    if (!product) return null;

    const Order = require("../models/Order");
    const sold = await Order.aggregate([
      { $match: { status: "Completed", "items.productId": product._id } },
      { $unwind: "$items" },
      { $match: { "items.productId": product._id } },
      { $group: { _id: null, total: { $sum: "$items.qty" } } },
    ]);

    return { ...product, soldCount: sold[0]?.total || 0 };
  } catch (error) {
    logger.error({ err: error }, "Failed to get product by id");
    throw error;
  }
};

const updateProduct = async (id, data, files) => {
  const product = await Product.findById(id);
  if (!product) throw new Error("Product not found");
  if (files && files.length > 0) {
    const newImages = getImageUrls(files);
    product.image.push(...newImages);
  }
  if (data.name) {
    product.name = data.name;
    product.slug = slugify(data.name, { lower: true, strict: true });
  }
  if (data.price !== undefined) product.price = data.price;
  if (data.salePrice !== undefined) product.salePrice = data.salePrice;
  if (data.description !== undefined) product.description = data.description;
  if (data.brand !== undefined) product.brand = data.brand;
  if (data.stock !== undefined) product.stock = data.stock;
  if (data.categories !== undefined) {
    product.categories = parseCategories(data.categories);
  }
  if (data.specs !== undefined) {
    product.specs = parseSpecs(data.specs);
  }
  if (data.sizes !== undefined) {
    product.sizes = parseSizes(data.sizes);
  }

  return await product.save();
};

const deleteProductImage = async (id, index) => {
  const product = await Product.findById(id);
  if (!product) throw new Error("Product not found");

  const img = product.image[index];
  if (!img) throw new Error("Image not found");

  deleteImageFile(img);

  product.image.splice(index, 1);

  return await product.save();
};

const deleteProduct = async (id) => {
  const product = await Product.findById(id);
  if (!product) throw new Error("Product not found");

  // Xoá tất cả file ảnh vật lý
  if (product.image && product.image.length > 0) {
    product.image.forEach((imgPath) => {
      deleteImageFile(imgPath);
    });
  }

  // Xoá product khỏi DB
  await Product.findByIdAndDelete(id);
  return { message: "Product deleted successfully" };
};

module.exports = {
  createProduct,
  getAllProduct,
  searchAndFilterProducts,
  getProductById,
  updateProduct,
  deleteProductImage,
  deleteProduct,
};
