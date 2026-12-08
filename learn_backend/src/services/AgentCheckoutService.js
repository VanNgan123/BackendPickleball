const crypto = require("crypto");
const AgentCheckoutPreview = require("../models/AgentCheckoutPreview");
const Order = require("../models/Order");
const CartService = require("./CartService");
const { assertCartLineSize } = require("./ProductSizeService");
const CouponService = require("./CouponServices");
const OrderService = require("./OrderServices");
const {
  FREE_SHIPPING_THRESHOLD,
  calculateShippingFee,
} = require("./CheckoutPricingService");

const PREVIEW_TTL_MS = 5 * 60 * 1000;
const PROCESSING_RECOVERY_MS = 30 * 1000;

const hashToken = (token) =>
  crypto.createHash("sha256").update(String(token)).digest("hex");

const createCartFingerprint = (items) => {
  // Phai gom ca size: cung mot san pham o hai size la hai dong khac nhau.
  // Sort theo productId + size vi productId khong con duy nhat trong gio hang.
  const canonical = items
    .map((item) => ({
      productId: item.product_id,
      size: item.size || "",
      qty: item.quantity,
      unitPrice: item.unit_price,
    }))
    .sort((a, b) =>
      `${a.productId}:${a.size}`.localeCompare(`${b.productId}:${b.size}`)
    );
  return hashToken(JSON.stringify(canonical));
};

const getCartQuote = async (userId, couponCode = null, selection = []) => {
  const cart = await CartService.getCartByUser(userId);
  if (!cart || !Array.isArray(cart.items) || cart.items.length === 0) {
    throw new Error("Giỏ hàng trống.");
  }
  // "Mua ngay": chi tinh cac dong da chon; rong = ca gio hang
  const cartLines = CartService.pickCartLines(cart.items, selection);

  let subtotal = 0;
  const productIds = [];
  const categoryIds = [];
  const items = [];

  for (const cartItem of cartLines) {
    const product = cartItem.productId;
    if (!product) {
      throw new Error("Có sản phẩm không còn tồn tại trong giỏ hàng.");
    }
    // Dong gio cu co the chua co size du san pham bat buoc chon size
    const lineSize = assertCartLineSize(product, cartItem.size);

    const quantity = Number(cartItem.qty);
    if (!Number.isInteger(quantity) || quantity <= 0) {
      throw new Error(`Số lượng của sản phẩm "${product.name}" không hợp lệ.`);
    }
    if (Number(product.stock) < quantity) {
      throw new Error(
        `Sản phẩm "${product.name}" không đủ số lượng. Còn lại: ${product.stock || 0}`
      );
    }

    const unitPrice = Number(product.salePrice || product.price || 0);
    const lineTotal = unitPrice * quantity;
    subtotal += lineTotal;
    productIds.push(product._id);

    for (const categoryId of product.categories || []) {
      categoryIds.push(categoryId?._id || categoryId);
    }

    items.push({
      product_id: product._id.toString(),
      name: product.name,
      size: lineSize,
      quantity,
      unit_price: unitPrice,
      line_total: lineTotal,
      stock: Number(product.stock || 0),
    });
  }

  const normalizedCoupon = couponCode
    ? String(couponCode).trim().toUpperCase()
    : null;
  let discountAmount = 0;
  let coupon = null;

  if (normalizedCoupon) {
    const discount = await CouponService.calculateDiscount(
      normalizedCoupon,
      subtotal,
      productIds,
      categoryIds,
      userId
    );
    discountAmount = Number(discount.discountAmount || 0);
    coupon = {
      code: discount.couponCode,
      valid: true,
      discount_amount: discountAmount,
    };
  }

  const shippingFee = calculateShippingFee(subtotal);
  const total = Math.max(0, subtotal - discountAmount + shippingFee);

  return {
    items,
    item_count: items.reduce((sum, item) => sum + item.quantity, 0),
    subtotal,
    shipping_fee: shippingFee,
    free_shipping_threshold: FREE_SHIPPING_THRESHOLD,
    discount_amount: discountAmount,
    total,
    coupon,
    cart_fingerprint: createCartFingerprint(items),
  };
};

const createOrderPreview = async ({
  userId,
  shippingAddress,
  paymentMethod = "COD",
  couponCode = null,
  selection = [],
}) => {
  const quote = await getCartQuote(userId, couponCode, selection);
  const chosenLines =
    Array.isArray(selection) && selection.length > 0
      ? quote.items.map((item) => ({ productId: item.product_id, size: item.size || "" }))
      : [];
  const confirmationToken = crypto.randomBytes(32).toString("hex");
  const expiresAt = new Date(Date.now() + PREVIEW_TTL_MS);

  const preview = await AgentCheckoutPreview.create({
    userId,
    tokenHash: hashToken(confirmationToken),
    shippingAddress,
    paymentMethod,
    couponCode: quote.coupon?.code || null,
    selection: chosenLines,
    cartFingerprint: quote.cart_fingerprint,
    quote: {
      items: quote.items.map((item) => ({
        productId: item.product_id,
        name: item.name,
        size: item.size || "",
        qty: item.quantity,
        unitPrice: item.unit_price,
        lineTotal: item.line_total,
      })),
      itemCount: quote.item_count,
      subtotal: quote.subtotal,
      shippingFee: quote.shipping_fee,
      discountAmount: quote.discount_amount,
      total: quote.total,
    },
    expiresAt,
  });

  return {
    preview_id: preview._id.toString(),
    confirmation_token: confirmationToken,
    expires_at: expiresAt.toISOString(),
    payment_method: paymentMethod,
    shipping_address: shippingAddress,
    scope: chosenLines.length > 0 ? "selected" : "cart",
    ...quote,
  };
};

const confirmOrderPreview = async ({ userId, confirmationToken }) => {
  const tokenHash = hashToken(confirmationToken);
  const now = new Date();

  let preview = await AgentCheckoutPreview.findOneAndUpdate(
    {
      tokenHash,
      userId,
      status: "Pending",
      expiresAt: { $gt: now },
    },
    {
      $set: {
        status: "Processing",
        processingAt: now,
      },
    },
    { new: true }
  );

  if (!preview) {
    const existing = await AgentCheckoutPreview.findOne({ tokenHash, userId });
    if (!existing) {
      throw new Error("Mã xác nhận không hợp lệ.");
    }
    if (existing.status === "Consumed" && existing.orderId) {
      const order = await Order.findById(existing.orderId);
      if (order) return { order, replayed: true };
    }
    if (existing.status === "Processing") {
      const createdOrder = await Order.findOne({
        userId,
        agentPreviewId: existing._id,
      });
      if (createdOrder) {
        await AgentCheckoutPreview.updateOne(
          { _id: existing._id, status: "Processing" },
          { $set: { status: "Consumed", orderId: createdOrder._id } }
        );
        return { order: createdOrder, replayed: true };
      }

      const processingAge = existing.processingAt
        ? now.getTime() - existing.processingAt.getTime()
        : 0;
      if (processingAge > PROCESSING_RECOVERY_MS) {
        const recovered = await AgentCheckoutPreview.findOneAndUpdate(
          {
            _id: existing._id,
            status: "Processing",
            processingAt: existing.processingAt,
          },
          {
            $set: { status: "Pending" },
            $unset: { processingAt: 1 },
          },
          { new: true }
        );
        if (recovered) {
          return confirmOrderPreview({ userId, confirmationToken });
        }
      }
    }
    if (existing.expiresAt <= now || existing.status === "Expired") {
      throw new Error("Bản xem trước đã hết hạn. Vui lòng tạo lại.");
    }
    throw new Error("Bản xem trước đang được xử lý. Vui lòng không xác nhận lại.");
  }

  try {
    const selection = (preview.selection || []).map((line) => ({
      productId: line.productId.toString(),
      size: line.size || "",
    }));
    const currentQuote = await getCartQuote(userId, preview.couponCode, selection);
    const quoteChanged =
      currentQuote.cart_fingerprint !== preview.cartFingerprint ||
      currentQuote.subtotal !== preview.quote.subtotal ||
      currentQuote.shipping_fee !== preview.quote.shippingFee ||
      currentQuote.discount_amount !== preview.quote.discountAmount ||
      currentQuote.total !== preview.quote.total;

    if (quoteChanged) {
      const staleError = new Error(
        "Giỏ hàng, giá, tồn kho, coupon hoặc phí ship đã thay đổi. Vui lòng xem trước lại đơn hàng."
      );
      staleError.code = "AGENT_PREVIEW_STALE";
      throw staleError;
    }

    const order = await OrderService.createOrderFromCart(
      userId,
      typeof preview.shippingAddress.toObject === "function"
        ? preview.shippingAddress.toObject()
        : preview.shippingAddress,
      preview.paymentMethod,
      preview.couponCode,
      { agentPreviewId: preview._id, selection }
    );

    await AgentCheckoutPreview.updateOne(
      { _id: preview._id, status: "Processing" },
      {
        $set: {
          status: "Consumed",
          orderId: order._id,
        },
      }
    );

    return { order, replayed: false };
  } catch (error) {
    if (error.code === "AGENT_PREVIEW_STALE") {
      await AgentCheckoutPreview.updateOne(
        { _id: preview._id },
        { $set: { status: "Expired" } }
      );
    } else {
      await AgentCheckoutPreview.updateOne(
        { _id: preview._id, status: "Processing" },
        {
          $set: { status: "Pending" },
          $unset: { processingAt: 1 },
        }
      );
    }
    throw error;
  }
};

module.exports = {
  PREVIEW_TTL_MS,
  PROCESSING_RECOVERY_MS,
  getCartQuote,
  createOrderPreview,
  confirmOrderPreview,
};
