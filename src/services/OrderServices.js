const Order = require("../models/Order");
const Product = require("../models/Product");
const CartService = require("./CartService");
const CouponService = require("./CouponServices");

/**
 * Giữ (trừ) kho cho các sản phẩm trong đơn hàng — ATOMIC
 * Dùng findOneAndUpdate với điều kiện stock >= qty để tránh race condition.
 * Nếu bất kỳ sản phẩm nào không đủ stock, rollback toàn bộ sản phẩm đã trừ.
 */
const reserveStockForOrder = async (order) => {
  const reserved = []; // Theo dõi để rollback nếu cần

  for (const item of order.items) {
    const result = await Product.findOneAndUpdate(
      { _id: item.productId, stock: { $gte: item.qty } },
      { $inc: { stock: -item.qty } },
      { new: true }
    );

    if (!result) {
      // Rollback các sản phẩm đã trừ trước đó
      for (const prev of reserved) {
        await Product.findByIdAndUpdate(prev.productId, {
          $inc: { stock: prev.qty },
        });
      }

      const product = await Product.findById(item.productId);
      const name = product?.name || item.productId;
      const remaining = product?.stock ?? 0;
      throw new Error(
        `Sản phẩm "${name}" không đủ số lượng. Còn lại: ${remaining}`
      );
    }

    reserved.push({ productId: item.productId, qty: item.qty });
  }
};

/**
 * Hoàn lại kho cho các sản phẩm trong đơn hàng
 */
const restoreStockForOrder = async (order) => {
  for (const item of order.items) {
    await Product.findByIdAndUpdate(item.productId, {
      $inc: { stock: item.qty },
    });
  }
};

/**
 * Tạo đơn hàng mới
 * - Server tự tính total từ database price (KHÔNG dùng total từ frontend)
 * - Tự động tính phí ship (ngưỡng 2.000.000đ)
 * - Kiểm tra và áp dụng coupon nếu có
 * - Luôn giữ kho ngay khi tạo đơn (kể cả VNPay) để tránh bán vượt tồn kho
 */
const createOrder = async (data) => {
  const { userId, items, shippingAddress, paymentMethod, couponCode } = data;

  if (!userId || !items || items.length === 0) {
    throw new Error("Thiếu thông tin đơn hàng hoặc danh sách sản phẩm.");
  }

  // Server tự tính subtotal — KHÔNG tin giá trị total/subtotal từ frontend
  let subtotal = 0;
  const orderItems = [];
  const productIds = [];
  const categoryIds = [];

  for (const item of items) {
    const product = await Product.findById(item.productId);
    if (!product) {
      throw new Error(`Không tìm thấy sản phẩm ID: ${item.productId}`);
    }

    // Tính giá (ưu tiên salePrice nếu có)
    const price = product.salePrice || product.price;
    subtotal += price * item.qty;

    orderItems.push({
      productId: item.productId,
      qty: item.qty,
      price: price,
    });

    productIds.push(product._id);
    if (product.categories && product.categories.length > 0) {
      product.categories.forEach((catId) => {
        categoryIds.push(catId._id || catId);
      });
    }
  }

  // Phí vận chuyển: ngưỡng miễn phí vận chuyển 2.000.000đ, mặc định là 30.000đ
  const shippingFee = subtotal >= 2000000 ? 0 : 30000;

  // Tính giảm giá coupon
  let discountAmount = 0;
  let appliedCouponCode = null;

  if (couponCode) {
    try {
      const discountResult = await CouponService.calculateDiscount(
        couponCode,
        subtotal,
        productIds,
        categoryIds
      );
      discountAmount = discountResult.discountAmount;
      appliedCouponCode = discountResult.couponCode;
    } catch (couponError) {
      throw new Error(`Áp dụng coupon thất bại: ${couponError.message}`);
    }
  }

  const total = Math.max(0, subtotal - discountAmount + shippingFee);

  // Tạo đơn hàng
  const order = await Order.create({
    userId,
    items: orderItems,
    shippingAddress,
    paymentMethod: paymentMethod || "COD",
    subtotal,
    shippingFee,
    couponCode: appliedCouponCode,
    discountAmount,
    couponIncremented: false,
    total,
    status: "Pending",
  });

  // Luôn giữ hàng ngay khi tạo đơn (kể cả VNPay) để tránh bán vượt tồn kho
  try {
    await reserveStockForOrder(order);
    order.stockReserved = true;
    await order.save();
  } catch (stockError) {
    // Nếu không giữ được kho → xóa đơn hàng vừa tạo
    await Order.findByIdAndDelete(order._id);
    throw stockError;
  }

  return order;
};

/**
 * Tạo đơn hàng từ giỏ hàng
 * - Server tự tính total từ database price (KHÔNG dùng total từ frontend)
 * - Tự động tính phí ship (ngưỡng 2.000.000đ)
 * - Kiểm tra và áp dụng coupon nếu có
 * - Luôn giữ kho ngay khi tạo đơn
 */
const createOrderFromCart = async (userId, shippingAddress, paymentMethod = "COD", couponCode = null) => {
  const cart = await CartService.getCartByUser(userId);
  if (!cart || cart.items.length === 0) {
    throw new Error("Giỏ hàng trống.");
  }

  // Server tự tính subtotal — KHÔNG tin giá trị total/subtotal từ frontend
  let subtotal = 0;
  const orderItems = [];
  const productIds = [];
  const categoryIds = [];

  for (const item of cart.items) {
    const product = item.productId;
    if (!product) {
      throw new Error("Không tìm thấy sản phẩm");
    }

    const price = product.salePrice || product.price;
    subtotal += price * item.qty;

    orderItems.push({
      productId: product._id,
      qty: item.qty,
      price: price,
    });

    productIds.push(product._id);
    if (product.categories && product.categories.length > 0) {
      product.categories.forEach((catId) => {
        categoryIds.push(catId._id || catId);
      });
    }
  }

  // Phí vận chuyển: ngưỡng miễn phí vận chuyển 2.000.000đ, mặc định là 30.000đ
  const shippingFee = subtotal >= 2000000 ? 0 : 30000;

  // Tính giảm giá coupon
  let discountAmount = 0;
  let appliedCouponCode = null;

  if (couponCode) {
    try {
      const discountResult = await CouponService.calculateDiscount(
        couponCode,
        subtotal,
        productIds,
        categoryIds
      );
      discountAmount = discountResult.discountAmount;
      appliedCouponCode = discountResult.couponCode;
    } catch (couponError) {
      throw new Error(`Áp dụng coupon thất bại: ${couponError.message}`);
    }
  }

  const total = Math.max(0, subtotal - discountAmount + shippingFee);

  // Tạo đơn hàng
  const order = await Order.create({
    userId,
    items: orderItems,
    shippingAddress,
    paymentMethod,
    subtotal,
    shippingFee,
    couponCode: appliedCouponCode,
    discountAmount,
    couponIncremented: false,
    total,
    status: "Pending",
  });

  // Luôn giữ hàng ngay khi tạo đơn (kể cả VNPay)
  try {
    await reserveStockForOrder(order);
    order.stockReserved = true;
    await order.save();
  } catch (stockError) {
    // Nếu không giữ được kho → xóa đơn hàng vừa tạo
    await Order.findByIdAndDelete(order._id);
    throw stockError;
  }

  // Xóa giỏ hàng
  await CartService.clearCart(userId);

  return order;
};

/**
 * Đánh dấu đơn hàng đã thanh toán (VNPay IPN callback)
 * - KHÔNG trừ kho ở đây (đã trừ lúc tạo đơn)
 * - Dùng findOneAndUpdate atomic để đảm bảo idempotent
 * - Chỉ 1 request thắng khi nhiều callback đến đồng thời
 */
const markOrderAsPaid = async (orderId, paymentInfo) => {
  // Atomic update: chỉ cập nhật nếu đơn đang Unpaid và chưa bị hủy
  const order = await Order.findOneAndUpdate(
    {
      _id: orderId,
      paymentStatus: "Unpaid",
      status: { $ne: "Cancelled" },
    },
    {
      $set: {
        paymentStatus: "Paid",
        status: "Confirmed",
        paidAt: new Date(),
        paymentInfo: paymentInfo,
      },
    },
    { new: true }
  );

  if (!order) {
    // Kiểm tra lý do thất bại để trả về response phù hợp
    const existing = await Order.findById(orderId);
    if (!existing) throw new Error("Không tìm thấy đơn hàng.");
    if (existing.paymentStatus === "Paid") return existing; // Đã xử lý rồi — idempotent
    if (existing.status === "Cancelled") throw new Error("Đơn hàng đã bị hủy.");
    throw new Error("Không thể cập nhật trạng thái đơn hàng.");
  }

  // Tăng lượt sử dụng coupon nếu có coupon và chưa được tăng
  if (order.couponCode && !order.couponIncremented) {
    try {
      await CouponService.incrementCouponUsage(order.couponCode);
      order.couponIncremented = true;
      await order.save();
    } catch (err) {
      console.error("Lỗi khi tăng lượt sử dụng coupon: ", err.message);
    }
  }

  return order;
};

/**
 * Lấy tất cả đơn hàng (Admin)
 */
const getAllOrders = async () => {
  const orders = await Order.find()
    .populate("userId", "name email")
    .populate("items.productId", "name price image")
    .sort({ createdAt: -1 });
  return orders;
};

/**
 * Lấy đơn hàng theo user
 */
const getOrdersByUser = async (userId) => {
  const orders = await Order.find({ userId })
    .populate("items.productId", "name price image")
    .sort({ createdAt: -1 });
  return orders;
};

/**
 * Lấy đơn hàng theo ID
 */
const getOrderById = async (orderId) => {
  const order = await Order.findById(orderId)
    .populate("userId", "name email")
    .populate("items.productId", "name price salePrice image");
  if (!order) throw new Error("Không tìm thấy đơn hàng.");
  return order;
};

/**
 * Cập nhật trạng thái đơn hàng
 * - Hoàn lại stock nếu hủy đơn VÀ stock đã được giữ (stockReserved)
 */
const updateOrderStatus = async (orderId, status) => {
  const order = await Order.findById(orderId);
  if (!order) throw new Error("Không tìm thấy đơn hàng.");

  const oldStatus = order.status;

  // Nếu hủy đơn và trước đó chưa hủy và stock đã được giữ → hoàn lại stock
  if (status === "Cancelled" && oldStatus !== "Cancelled" && order.stockReserved) {
    await restoreStockForOrder(order);
    order.stockReserved = false;
  }

  // Tăng lượt sử dụng coupon nếu chuyển trạng thái sang Confirmed/Shipping/Completed và chưa tăng coupon
  if (
    ["Confirmed", "Shipping", "Completed"].includes(status) &&
    order.couponCode &&
    !order.couponIncremented
  ) {
    try {
      await CouponService.incrementCouponUsage(order.couponCode);
      order.couponIncremented = true;
    } catch (err) {
      console.error("Lỗi khi tăng lượt sử dụng coupon: ", err.message);
    }
  }

  order.status = status;
  await order.save();
  return order;
};

/**
 * Xóa đơn hàng
 * - Hoàn lại stock nếu đã giữ kho (stockReserved)
 */
const deleteOrder = async (orderId) => {
  const order = await Order.findById(orderId);
  if (!order) throw new Error("Không tìm thấy đơn hàng để xóa.");

  // Chỉ hoàn kho nếu stock đã được giữ
  if (order.stockReserved) {
    await restoreStockForOrder(order);
  }

  await Order.findByIdAndDelete(orderId);
  return { message: "Đã xóa đơn hàng thành công" };
};

module.exports = {
  createOrder,
  getAllOrders,
  getOrdersByUser,
  getOrderById,
  updateOrderStatus,
  deleteOrder,
  createOrderFromCart,
  markOrderAsPaid,
};
