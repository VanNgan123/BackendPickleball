const mongoose = require("mongoose");
const Order = require("../models/Order");
const Product = require("../models/Product");
const CartService = require("./CartService");
const CouponService = require("./CouponServices");
const NotificationService = require("./NotificationService");
const { calculateShippingFee } = require("./CheckoutPricingService");
const { resolveSize, assertCartLineSize } = require("./ProductSizeService");
const logger = require("../config/logger");

/**
 * Allowed status transitions (State Machine)
 * Đảm bảo đơn hàng chỉ chuyển trạng thái theo luồng hợp lệ.
 */
const ALLOWED_TRANSITIONS = {
  Pending: ["Confirmed", "Cancelled"],
  Confirmed: ["Shipping", "Cancelled"],
  Shipping: ["Completed", "Cancelled"],
  Completed: [],
  Cancelled: [],
};

const PAYMENT_STATUSES = ["Unpaid", "Paid", "Failed", "Refunded"];

/**
 * Giữ (trừ) kho cho các sản phẩm trong đơn hàng — ATOMIC
 * Dùng findOneAndUpdate với điều kiện stock >= qty để tránh race condition.
 * Nếu bất kỳ sản phẩm nào không đủ stock, rollback toàn bộ sản phẩm đã trừ.
 */
const reserveStockForOrder = async (order, session = null) => {
  const reserved = []; // Theo dõi để rollback nếu cần (khi không dùng transaction)
  const opts = session ? { new: true, session } : { new: true };

  for (const item of order.items) {
    const result = await Product.findOneAndUpdate(
      { _id: item.productId, stock: { $gte: item.qty } },
      { $inc: { stock: -item.qty } },
      opts
    );

    if (!result) {
      // Nếu không có session (transaction), rollback thủ công
      if (!session) {
        for (const prev of reserved) {
          await Product.findByIdAndUpdate(prev.productId, {
            $inc: { stock: prev.qty },
          });
        }
      }
      // Nếu có session, transaction abort sẽ tự rollback

      const product = await Product.findById(item.productId).session(session);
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
const restoreStockForOrder = async (order, session = null) => {
  const opts = session ? { session } : {};
  for (const item of order.items) {
    await Product.findByIdAndUpdate(item.productId, {
      $inc: { stock: item.qty },
    }, opts);
  }
};

/**
 * Tạo đơn hàng mới
 * - Server tự tính total từ database price (KHÔNG dùng total từ frontend)
 * - Tự động tính phí ship (ngưỡng 2.000.000đ)
 * - Kiểm tra và áp dụng coupon nếu có
 * - Luôn giữ kho ngay khi tạo đơn (kể cả ZaloPay) để tránh bán vượt tồn kho
 */
const createOrder = async (data) => {
  const { userId, items, shippingAddress, paymentMethod, couponCode } = data;

  if (!userId || !items || items.length === 0) {
    throw new Error("Thiếu thông tin đơn hàng hoặc danh sách sản phẩm.");
  }

  // ── Chống tạo đơn trùng lặp (Duplicate Submission Guard) ──
  // Kiểm tra xem user đã có đơn Pending với cùng sản phẩm trong 60s gần nhất
  const sixtySecondsAgo = new Date(Date.now() - 60 * 1000);
  // Dau van tay phai gom ca size: mua cung mot doi giay o size 40 roi size 42
  // la HAI don khac nhau, khong duoc coi la trung lap.
  const lineKey = (i) =>
    `${i.productId.toString()}:${String(i.size || "").trim().toLowerCase()}`;
  const sortedProductIds = items.map(lineKey).sort().join(",");

  const recentOrders = await Order.find({
    userId,
    status: "Pending",
    createdAt: { $gte: sixtySecondsAgo },
  }).lean();

  const duplicateOrder = recentOrders.find((order) => {
    const orderProductIds = order.items.map(lineKey).sort().join(",");
    return orderProductIds === sortedProductIds;
  });

  if (duplicateOrder) {
    return duplicateOrder;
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
      // Nem loi neu san pham co size ma client khong gui size hop le
      size: resolveSize(product, item.size),
    });

    productIds.push(product._id);
    if (product.categories && product.categories.length > 0) {
      product.categories.forEach((catId) => {
        categoryIds.push(catId._id || catId);
      });
    }
  }

  // Phí vận chuyển: ngưỡng miễn phí vận chuyển 2.000.000đ, mặc định là 30.000đ
  const shippingFee = calculateShippingFee(subtotal);

  // Tính giảm giá coupon
  let discountAmount = 0;
  let appliedCouponCode = null;

  if (couponCode) {
    try {
      const discountResult = await CouponService.calculateDiscount(
        couponCode,
        subtotal,
        productIds,
        categoryIds,
        userId
      );
      discountAmount = discountResult.discountAmount;
      appliedCouponCode = discountResult.couponCode;
    } catch (couponError) {
      throw new Error(`Áp dụng coupon thất bại: ${couponError.message}`);
    }
  }

  const total = Math.max(0, subtotal - discountAmount + shippingFee);

  const method = paymentMethod || "COD";

  // ── Thực hiện trong Transaction ──
  const session = await mongoose.startSession();
  try {
    let createdOrder;
    await session.withTransaction(async () => {
      // Tạo đơn hàng
      const [order] = await Order.create(
        [
          {
            userId,
            items: orderItems,
            shippingAddress,
            paymentMethod: method,
            paymentStatus: "Unpaid",
            subtotal,
            shippingFee,
            couponCode: appliedCouponCode,
            discountAmount,
            couponIncremented: false,
            total,
            status: "Pending",
            paymentExpiresAt:
              method === "ZaloPay"
                ? new Date(Date.now() + 15 * 60 * 1000)
                : null,
          },
        ],
        { session }
      );

      // Giữ kho
      await reserveStockForOrder(order, session);
      order.stockReserved = true;

      // Chiếm slot coupon ngay khi khởi tạo đơn thành công (cho cả COD và Online Payment)
      if (appliedCouponCode) {
        await CouponService.claimCouponUsage(appliedCouponCode, userId, session);
        order.couponIncremented = true;
      }

      await order.save({ session });

      // Xóa sản phẩm đã đặt khỏi cart
      await CartService.removeItemsFromCart(
        userId,
        orderItems.map((item) => item.productId),
        session
      );

      createdOrder = order;
    });

    // Thông báo Admin/Manager có đơn hàng mới (fire-and-forget)
    NotificationService.createNewOrderNotification(createdOrder).catch((err) =>
      logger.error({ err, orderId: createdOrder._id }, "Failed to send new-order notification")
    );

    return createdOrder;
  } finally {
    await session.endSession();
  }
};

/**
 * Tạo đơn hàng từ giỏ hàng
 * - Server tự tính total từ database price (KHÔNG dùng total từ frontend)
 * - Tự động tính phí ship (ngưỡng 2.000.000đ)
 * - Kiểm tra và áp dụng coupon nếu có
 * - Luôn giữ kho ngay khi tạo đơn
 */
const createOrderFromCart = async (
  userId,
  shippingAddress,
  paymentMethod = "COD",
  couponCode = null,
  { agentPreviewId = null, selection = [] } = {}
) => {
  if (agentPreviewId) {
    const existingOrder = await Order.findOne({ userId, agentPreviewId });
    if (existingOrder) return existingOrder;
  }

  const cart = await CartService.getCartByUser(userId);
  if (!cart || cart.items.length === 0) {
    throw new Error("Giỏ hàng trống.");
  }

  // Server tự tính subtotal — KHÔNG tin giá trị total/subtotal từ frontend
  let subtotal = 0;
  const orderItems = [];
  const productIds = [];
  const categoryIds = [];

  // "Mua ngay" tu chatbot: chi dat cac dong da chon; rong = ca gio hang
  const isPartial = Array.isArray(selection) && selection.length > 0;
  const cartLines = CartService.pickCartLines(cart.items, selection);

  for (const item of cartLines) {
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
      // Kiem tra lai: dong gio cu co the chua co size du san pham bat buoc chon size
      size: assertCartLineSize(product, item.size),
    });

    productIds.push(product._id);
    if (product.categories && product.categories.length > 0) {
      product.categories.forEach((catId) => {
        categoryIds.push(catId._id || catId);
      });
    }
  }

  // Phí vận chuyển: ngưỡng miễn phí vận chuyển 2.000.000đ, mặc định là 30.000đ
  const shippingFee = calculateShippingFee(subtotal);

  // Tính giảm giá coupon
  let discountAmount = 0;
  let appliedCouponCode = null;

  if (couponCode) {
    try {
      const discountResult = await CouponService.calculateDiscount(
        couponCode,
        subtotal,
        productIds,
        categoryIds,
        userId
      );
      discountAmount = discountResult.discountAmount;
      appliedCouponCode = discountResult.couponCode;
    } catch (couponError) {
      throw new Error(`Áp dụng coupon thất bại: ${couponError.message}`);
    }
  }

  const total = Math.max(0, subtotal - discountAmount + shippingFee);

  const method = paymentMethod || "COD";

  // ── Thực hiện trong Transaction ──
  const session = await mongoose.startSession();
  try {
    let createdOrder;
    await session.withTransaction(async () => {
      // Tạo đơn hàng
      const [order] = await Order.create(
        [
          {
            userId,
            ...(agentPreviewId ? { agentPreviewId } : {}),
            items: orderItems,
            shippingAddress,
            paymentMethod: method,
            paymentStatus: "Unpaid",
            subtotal,
            shippingFee,
            couponCode: appliedCouponCode,
            discountAmount,
            couponIncremented: false,
            total,
            status: "Pending",
            paymentExpiresAt:
              method === "ZaloPay"
                ? new Date(Date.now() + 15 * 60 * 1000)
                : null,
          },
        ],
        { session }
      );

      // Giữ kho
      await reserveStockForOrder(order, session);
      order.stockReserved = true;

      // Chiếm slot coupon ngay khi khởi tạo đơn thành công (cho cả COD và Online Payment)
      if (appliedCouponCode) {
        await CouponService.claimCouponUsage(appliedCouponCode, userId, session);
        order.couponIncremented = true;
      }

      await order.save({ session });

      // Xóa giỏ hàng: "Mua ngay" chi xoa dung cac dong da dat, cac mon khac van giu
      if (isPartial) {
        await CartService.removeCartLines(
          userId,
          orderItems.map((line) => ({ productId: line.productId, size: line.size })),
          session
        );
      } else {
        await CartService.clearCart(userId, session);
      }

      createdOrder = order;
    });

    // Thông báo Admin/Manager có đơn hàng mới (fire-and-forget)
    NotificationService.createNewOrderNotification(createdOrder).catch((err) =>
      logger.error({ err, orderId: createdOrder._id }, "Failed to send new-order notification")
    );

    return createdOrder;
  } catch (error) {
    if (agentPreviewId && error?.code === 11000) {
      const existingOrder = await Order.findOne({ userId, agentPreviewId });
      if (existingOrder) return existingOrder;
    }
    throw error;
  } finally {
    await session.endSession();
  }
};

/**
 * Đánh dấu đơn hàng đã thanh toán (ZaloPay callback)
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
      await CouponService.claimCouponUsage(order.couponCode, order.userId);
      order.couponIncremented = true;
      await order.save();
    } catch (err) {
      logger.error({ err, orderId: order._id }, "Failed to claim coupon usage");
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
 * Cập nhật trạng thái đơn hàng (Admin)
 * - Kiểm tra transition hợp lệ theo state machine
 * - Hoàn lại stock nếu hủy đơn VÀ stock đã được giữ (stockReserved)
 */
const updateOrderStatus = async (
  orderId,
  status,
  { skipTransitionCheck = false, paymentStatus } = {}
) => {
  const order = await Order.findById(orderId);
  if (!order) throw new Error("Không tìm thấy đơn hàng.");

  const oldStatus = order.status;
  const oldPaymentStatus = order.paymentStatus;

  if (!status && !paymentStatus) {
    throw new Error("Cần truyền trạng thái đơn hàng hoặc trạng thái thanh toán.");
  }

  // Kiểm tra transition hợp lệ (có thể skip khi gọi nội bộ từ IPN)
  if (status && status !== oldStatus && !skipTransitionCheck) {
    const allowed = ALLOWED_TRANSITIONS[oldStatus] || [];
    if (!allowed.includes(status)) {
      throw new Error(
        `Không thể chuyển đơn hàng từ "${oldStatus}" sang "${status}".`
      );
    }
  }

  // Nếu hủy đơn và trước đó chưa hủy → hoàn lại stock và rollback coupon
  if (status === "Cancelled" && oldStatus !== "Cancelled") {
    if (order.stockReserved) {
      await restoreStockForOrder(order);
      order.stockReserved = false;
    }
    if (order.couponCode && order.couponIncremented) {
      try {
        await CouponService.releaseCouponUsage(order.couponCode, order.userId);
        order.couponIncremented = false;
      } catch (err) {
        logger.error({ err, orderId }, "Failed to release coupon usage");
      }
    }
  }

  // Tăng lượt sử dụng coupon nếu chuyển trạng thái sang Confirmed/Shipping/Completed và chưa tăng coupon
  if (
    status &&
    ["Confirmed", "Shipping", "Completed"].includes(status) &&
    order.couponCode &&
    !order.couponIncremented
  ) {
    try {
      await CouponService.claimCouponUsage(order.couponCode, order.userId);
      order.couponIncremented = true;
    } catch (err) {
      logger.error({ err, orderId }, "Failed to claim coupon usage");
    }
  }

  if (status) {
    order.status = status;
  }

  if (paymentStatus && paymentStatus !== oldPaymentStatus) {
    if (!PAYMENT_STATUSES.includes(paymentStatus)) {
      throw new Error("Trạng thái thanh toán không hợp lệ.");
    }

    order.paymentStatus = paymentStatus;
    if (paymentStatus === "Paid" && !order.paidAt) {
      order.paidAt = new Date();
    }
    if (["Unpaid", "Failed"].includes(paymentStatus)) {
      order.paidAt = null;
    }
  }
  await order.save();

  await order.populate([
    { path: "userId", select: "name email" },
    { path: "items.productId", select: "name price image" },
  ]);

  // Thông báo cho User khi trạng thái đơn hàng thay đổi (fire-and-forget)
  if (status && status !== oldStatus) {
    NotificationService.createOrderStatusNotification(order, status).catch((err) =>
      logger.error({ err, orderId: order._id }, "Failed to send order status notification")
    );
  }

  return order;
};

/**
 * User tự hủy đơn hàng
 * - Chỉ cho phép khi đơn ở trạng thái Pending
 * - Kiểm tra đơn thuộc sở hữu của user
 */
const cancelOrderByUser = async (orderId, userId) => {
  const order = await Order.findById(orderId);
  if (!order) throw new Error("Không tìm thấy đơn hàng.");

  if (order.userId.toString() !== userId.toString()) {
    throw new Error("Bạn không có quyền hủy đơn hàng này.");
  }

  if (order.status !== "Pending") {
    throw new Error(
      `Chỉ có thể hủy đơn hàng ở trạng thái "Pending". Đơn hiện tại: "${order.status}".`
    );
  }

  // Hoàn kho nếu đã giữ
  if (order.stockReserved) {
    await restoreStockForOrder(order);
    order.stockReserved = false;
  }

  // Rollback coupon nếu đã tính lượt dùng
  if (order.couponCode && order.couponIncremented) {
    try {
      await CouponService.releaseCouponUsage(order.couponCode, order.userId);
      order.couponIncremented = false;
    } catch (err) {
      logger.error({ err, orderId }, "Failed to release coupon usage");
    }
  }

  order.status = "Cancelled";
  await order.save();

  // Thông báo User đơn hàng bị hủy (fire-and-forget)
  NotificationService.createOrderStatusNotification(order, "Cancelled").catch((err) =>
    logger.error({ err, orderId: order._id }, "Failed to send cancellation notification")
  );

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

  // Rollback coupon nếu đã tính lượt dùng
  if (order.couponCode && order.couponIncremented) {
    try {
      await CouponService.releaseCouponUsage(order.couponCode, order.userId);
    } catch (err) {
      logger.error({ err, orderId }, "Failed to release coupon usage");
    }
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
  cancelOrderByUser,
};
