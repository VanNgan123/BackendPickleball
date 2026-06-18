const bcrypt = require("bcrypt");
const crypto = require("crypto");
const qs = require("qs");
const User = require("../src/models/User");
const Product = require("../src/models/Product");

const createUser = async (overrides = {}) => {
  const password = overrides.password || "Password123";
  const user = await User.create({
    name: overrides.name || "Test User",
    email: overrides.email || `user-${Date.now()}-${Math.random()}@example.com`,
    password: await bcrypt.hash(password, 10),
    phone: overrides.phone || "0912345678",
    role: overrides.role || "customer",
    isActive: overrides.isActive ?? true,
  });

  return { user, password };
};

const createProduct = async (overrides = {}) => {
  const suffix = `${Date.now()}-${Math.random().toString(16).slice(2)}`;

  return Product.create({
    name: overrides.name || `Paddle ${suffix}`,
    slug: overrides.slug || `paddle-${suffix}`,
    price: overrides.price ?? 100000,
    salePrice: overrides.salePrice,
    stock: overrides.stock ?? 10,
    image: overrides.image || [],
    categories: overrides.categories || [],
    description: overrides.description || "Test product",
    brand: overrides.brand || "Test Brand",
  });
};

const loginAgent = async (request, app, overrides = {}) => {
  const { user, password } = await createUser(overrides);
  const rawAgent = request.agent(app);

  const response = await rawAgent.post("/api/users/login").send({
    email: user.email,
    password,
  });
  const accessToken = response.body.accessToken;
  const withAuth = (method) => (path) =>
    rawAgent[method](path).set("Authorization", `Bearer ${accessToken}`);

  return {
    agent: {
      get: withAuth("get"),
      post: withAuth("post"),
      put: withAuth("put"),
      delete: withAuth("delete"),
      raw: rawAgent,
    },
    user,
    password,
    response,
    accessToken,
    cookie: response.headers["set-cookie"],
  };
};

const shippingAddress = {
  fullName: "Nguyen Van A",
  phone: "0912345678",
  address: "123 Test Street",
  city: "Da Nang",
  district: "Hai Chau",
  ward: "Hoa Thuan Tay",
};

const sortObject = (obj) => {
  const sorted = {};
  const keys = Object.keys(obj)
    .filter((key) => obj[key] !== undefined && obj[key] !== null && obj[key] !== "")
    .sort();

  for (const key of keys) {
    sorted[encodeURIComponent(key)] = encodeURIComponent(String(obj[key])).replace(
      /%20/g,
      "+"
    );
  }

  return sorted;
};

const signVNPayQuery = (params) => {
  const sortedParams = sortObject(params);
  const signData = qs.stringify(sortedParams, { encode: false });
  const signed = crypto
    .createHmac("sha512", process.env.VNPAY_HASH_SECRET)
    .update(Buffer.from(signData, "utf-8"))
    .digest("hex");

  return { ...params, vnp_SecureHash: signed };
};

module.exports = {
  createUser,
  createProduct,
  loginAgent,
  shippingAddress,
  signVNPayQuery,
};
