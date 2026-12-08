const Cart = require("../models/Cart");
const Product = require("../models/Product");
const { resolveSize, isSameLine } = require("./ProductSizeService");

const CART_POPULATE = "name price salePrice image stock categories sizes";

const addToCart = async (userId, productId, qty = 1, size = "") => {
  const product = await Product.findById(productId);
  if (!product) throw new Error("Không tìm thấy sản phẩm.");

  // Nem loi ro rang neu san pham co size ma khach chua chon
  const resolvedSize = resolveSize(product, size);

  let cart = await Cart.findOne({ userId });

  if (!cart) {
    cart = await Cart.create({
      userId,
      items: [{ productId, qty, size: resolvedSize }],
    });
  } else {
    const existingItem = cart.items.find((item) =>
      isSameLine(item.productId, item.size, productId, resolvedSize)
    );

    if (existingItem) {
      existingItem.qty += qty;
    } else {
      cart.items.push({ productId, qty, size: resolvedSize });
    }

    await cart.save();
  }

  return await cart.populate("items.productId", CART_POPULATE);
};

const getCartByUser = async (userId) => {
  const cart = await Cart.findOne({ userId }).populate(
    "items.productId",
    CART_POPULATE
  );
  if (!cart) return { userId, items: [] };

  // Lọc bỏ các sản phẩm đã bị xóa khỏi Database (productId == null)
  const hasNullItems = cart.items.some((item) => !item.productId);
  if (hasNullItems) {
    cart.items = cart.items.filter((item) => item.productId != null);
    await cart.save();
  }

  return cart;
};

/**
 * Cap nhat so luong mot dong gio hang.
 * `size` khong truyen (undefined) = tuong thich nguoc: tim dong dau tien cua san pham do.
 */
const updateCartItem = async (userId, productId, qty, size) => {
  const cart = await Cart.findOne({ userId });
  if (!cart) throw new Error("Không tìm thấy giỏ hàng.");

  const matchesLine = (i) =>
    size === undefined
      ? String(i.productId) === String(productId)
      : isSameLine(i.productId, i.size, productId, size);

  const item = cart.items.find(matchesLine);
  if (!item) throw new Error("Sản phẩm không tồn tại trong giỏ.");

  if (qty <= 0) {
    // Chi xoa dung dong dang sua, khong xoa cac size khac cua cung san pham
    cart.items = cart.items.filter((i) => i !== item);
  } else {
    item.qty = qty;
  }

  await cart.save();
  return await cart.populate("items.productId", CART_POPULATE);
};

/**
 * Xoa khoi gio hang.
 * `size` khong truyen = xoa moi size cua san pham do (hanh vi cu).
 */
const removeFromCart = async (userId, productId, size) => {
  const cart = await Cart.findOne({ userId });
  if (!cart) throw new Error("Không tìm thấy giỏ hàng.");

  cart.items = cart.items.filter((item) =>
    size === undefined
      ? String(item.productId) !== String(productId)
      : !isSameLine(item.productId, item.size, productId, size)
  );

  await cart.save();
  return await cart.populate("items.productId", CART_POPULATE);
};

const clearCart = async (userId, session = null) => {
  const opts = session ? { session } : {};
  const cart = await Cart.findOneAndDelete({ userId }, opts);
  return cart;
};

const removeItemsFromCart = async (userId, productIds = [], session = null) => {
  if (!Array.isArray(productIds) || productIds.length === 0) {
    return getCartByUser(userId);
  }

  const opts = session ? { new: true, session } : { new: true };

  const cart = await Cart.findOneAndUpdate(
    { userId },
    {
      $pull: {
        items: {
          productId: { $in: productIds },
        },
      },
    },
    opts
  );

  if (!cart) {
    return { userId, items: [] };
  }

  return cart.populate("items.productId", CART_POPULATE);
};

/**
 * Loc cac dong gio hang theo danh sach chon [{ productId, size }].
 * selection rong -> tra ve ca gio. Nem loi neu mot dong da chon khong con trong gio.
 */
const pickCartLines = (cartItems = [], selection = []) => {
  if (!Array.isArray(selection) || selection.length === 0) return cartItems;
  return selection.map((pick) => {
    const line = cartItems.find((item) =>
      isSameLine(item.productId?._id || item.productId, item.size, pick.productId, pick.size)
    );
    if (!line) {
      throw new Error(
        "Sản phẩm bạn chọn không còn trong giỏ hàng (hoặc đã đổi size). Vui lòng thêm lại rồi đặt hàng."
      );
    }
    return line;
  });
};

/**
 * Xoa dung cac dong gio hang (productId + size) da duoc dat qua "Mua ngay".
 * Cac san pham/size khac van giu nguyen trong gio.
 */
const removeCartLines = async (userId, lines = [], session = null) => {
  if (!Array.isArray(lines) || lines.length === 0) return null;
  const conditions = lines.map((line) => {
    const size = String(line.size || "").trim();
    return size
      ? { productId: line.productId, size }
      : { productId: line.productId, $or: [{ size: "" }, { size: null }, { size: { $exists: false } }] };
  });
  const opts = session ? { new: true, session } : { new: true };
  return Cart.findOneAndUpdate(
    { userId },
    { $pull: { items: { $or: conditions } } },
    opts
  );
};

module.exports = {
  addToCart,
  getCartByUser,
  updateCartItem,
  removeFromCart,
  clearCart,
  removeItemsFromCart,
  removeCartLines,
  pickCartLines,
};
