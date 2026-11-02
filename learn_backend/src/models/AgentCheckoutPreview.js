const mongoose = require("mongoose");

const previewItemSchema = new mongoose.Schema(
  {
    productId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Product",
      required: true,
    },
    name: { type: String, required: true },
    qty: { type: Number, required: true },
    unitPrice: { type: Number, required: true },
    lineTotal: { type: Number, required: true },
  },
  { _id: false }
);

const agentCheckoutPreviewSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
      index: true,
    },
    tokenHash: { type: String, required: true, unique: true },
    status: {
      type: String,
      enum: ["Pending", "Processing", "Consumed", "Expired"],
      default: "Pending",
      index: true,
    },
    shippingAddress: {
      fullName: String,
      phone: String,
      address: String,
      city: String,
      district: String,
      ward: String,
    },
    paymentMethod: {
      type: String,
      enum: ["COD", "ZaloPay"],
      required: true,
    },
    couponCode: { type: String, default: null },
    cartFingerprint: { type: String, required: true },
    quote: {
      items: [previewItemSchema],
      itemCount: { type: Number, required: true },
      subtotal: { type: Number, required: true },
      shippingFee: { type: Number, required: true },
      discountAmount: { type: Number, required: true },
      total: { type: Number, required: true },
    },
    orderId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Order",
      default: null,
    },
    processingAt: { type: Date, default: null },
    expiresAt: { type: Date, required: true },
  },
  { timestamps: true }
);

agentCheckoutPreviewSchema.index({ expiresAt: 1 }, { expireAfterSeconds: 0 });

module.exports = mongoose.model("AgentCheckoutPreview", agentCheckoutPreviewSchema);
