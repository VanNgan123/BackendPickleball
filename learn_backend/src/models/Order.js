const mongoose = require("mongoose");

const orderSchema = new mongoose.Schema(
  {
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
    },
    agentPreviewId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "AgentCheckoutPreview",
    },
    items: [
      {
        productId: {
          type: mongoose.Schema.Types.ObjectId,
          ref: "Product",
          required: true,
        },
        qty: { type: Number, required: true },
        price: { type: Number, required: true },
        // Size khach da chon luc dat; rong neu san pham khong co size.
        size: { type: String, default: "" },
      },
    ],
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
      default: "COD",
    },
    paymentStatus: {
      type: String,
      enum: ["Unpaid", "Paid", "Failed", "Refunded"],
      default: "Unpaid",
    },
    paymentInfo: {
      provider: String,
      transactionId: String,
      bankCode: String,
      cardType: String,
      responseCode: String,
      transactionStatus: String,
      payDate: String,
      rawData: Object,
    },
    paidAt: {
      type: Date,
      default: null,
    },
    paymentExpiresAt: {
      type: Date,
      default: null,
      index: true,
    },
    stockReserved: {
      type: Boolean,
      default: false,
    },
    subtotal: {
      type: Number,
      default: 0,
    },
    shippingFee: {
      type: Number,
      default: 0,
    },
    couponCode: {
      type: String,
      default: null,
    },
    discountAmount: {
      type: Number,
      default: 0,
    },
    couponIncremented: {
      type: Boolean,
      default: false,
    },
    total: { type: Number, required: true },
    status: {
      type: String,
      enum: ["Pending", "Confirmed", "Shipping", "Completed", "Cancelled"],
      default: "Pending",
    },
  },
  { timestamps: true }
);

orderSchema.index({ userId: 1 });
orderSchema.index({ status: 1 });
orderSchema.index({ createdAt: -1 });
orderSchema.index(
  { agentPreviewId: 1 },
  {
    unique: true,
    partialFilterExpression: { agentPreviewId: { $type: "objectId" } },
  }
);

module.exports = mongoose.model("Order", orderSchema);
