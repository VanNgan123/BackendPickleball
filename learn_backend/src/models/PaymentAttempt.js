const mongoose = require("mongoose");

const paymentAttemptSchema = new mongoose.Schema(
  {
    orderId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "Order",
      required: true,
      index: true,
    },
    userId: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      required: true,
      index: true,
    },
    provider: {
      type: String,
      enum: ["ZaloPay"],
      default: "ZaloPay",
      required: true,
    },
    txnRef: {
      type: String,
      required: true,
      unique: true,
      index: true,
    },
    amount: {
      type: Number,
      required: true,
      min: 0,
    },
    status: {
      type: String,
      enum: ["Pending", "Paid", "Failed", "Expired"],
      default: "Pending",
      index: true,
    },
    transactionNo: String,
    responseCode: String,
    transactionStatus: String,
    bankCode: String,
    cardType: String,
    rawData: {
      type: Object,
      default: null,
    },
    expiresAt: {
      type: Date,
      required: true,
      index: true,
    },
    paidAt: {
      type: Date,
      default: null,
    },
  },
  { timestamps: true }
);

paymentAttemptSchema.index({
  orderId: 1,
  createdAt: -1,
});

module.exports = mongoose.model("PaymentAttempt", paymentAttemptSchema);
