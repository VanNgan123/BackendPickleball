const Cart = require("../models/Cart");
const Product = require("../models/Product");

const addToCart = async (userId, productId, qty = 1) => {
  const product = await Product.findById(productId);
  if (!product) throw new Error("Không tìm thấy sản phẩm.");
  let cart = await Cart.findOne({ userId });

  if (!cart) {
    cart = await Cart.create({
      userId,
      items: [{ productId, qty }],
    });
  } else {
    const existingItem = cart.items.find(
      (item) => item.productId.toString() === productId.toString()
    );

    if (existingItem) {
      existingItem.qty += qty;
    } else {
      cart.items.push({ productId, qty });
    }

    await cart.save();
  }

  return await cart.populate("items.productId", "name price salePrice image stock categories");
};

const getCartByUser = async (userId) => {
  const cart = await Cart.findOne({ userId }).populate(
    "items.productId",
    "name price salePrice image stock categories"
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

const updateCartItem = async (userId, productId, qty) => {
  const cart = await Cart.findOne({ userId });
  if (!cart) throw new Error("Không tìm thấy giỏ hàng.");

  const item = cart.items.find(
    (i) => i.productId.toString() === productId.toString()
  );
  if (!item) throw new Error("Sản phẩm không tồn tại trong giỏ.");

  if (qty <= 0) {
    cart.items = cart.items.filter(
      (i) => i.productId.toString() !== productId.toString()
    );
  } else {
    item.qty = qty;
  }

  await cart.save();
  return await cart.populate("items.productId", "name price salePrice image stock categories");
};

const removeFromCart = async (userId, productId) => {
  const cart = await Cart.findOne({ userId });
  if (!cart) throw new Error("Không tìm thấy giỏ hàng.");

  cart.items = cart.items.filter(
    (item) => item.productId.toString() !== productId.toString()
  );

  await cart.save();
  return await cart.populate("items.productId", "name price salePrice image stock categories");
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

  return cart.populate(
    "items.productId",
    "name price salePrice image stock categories"
  );
};

module.exports = {
  addToCart,
  getCartByUser,
  updateCartItem,
  removeFromCart,
  clearCart,
  removeItemsFromCart,
};
