const cron = require("node-cron");
const Order = require("../models/Order");
const OrderService = require("../services/OrderServices");
const logger = require("../config/logger");

const expireVNPayOrders = async () => {
  const expiredOrders = await Order.find({
    paymentMethod: "VNPay",
    paymentStatus: "Unpaid",
    status: "Pending",
    stockReserved: true,
    paymentExpiresAt: { $lte: new Date() },
  }).select("_id");

  for (const order of expiredOrders) {
    try {
      await OrderService.updateOrderStatus(
        order._id,
        "Cancelled",
        { skipTransitionCheck: true }
      );

      logger.info({ orderId: order._id }, "Cancelled expired VNPay order");
    } catch (error) {
      logger.error(
        { err: error, orderId: order._id },
        "Failed to cancel expired VNPay order"
      );
    }
  }
};

const startPaymentExpiryJob = () => {
  // Mỗi phút kiểm tra một lần.
  cron.schedule("* * * * *", expireVNPayOrders);

  logger.info("Payment expiry job started");
};

module.exports = {
  startPaymentExpiryJob,
  expireVNPayOrders,
};
