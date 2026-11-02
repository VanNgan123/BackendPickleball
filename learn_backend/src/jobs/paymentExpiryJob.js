const cron = require("node-cron");
const Order = require("../models/Order");
const OrderService = require("../services/OrderServices");
const logger = require("../config/logger");

const PaymentAttempt = require("../models/PaymentAttempt");
const ZaloPayService = require("../services/ZaloPayService");

const expireOnlinePaymentOrders = async () => {
  const expiredOrders = await Order.find({
    paymentMethod: "ZaloPay",
    paymentStatus: "Unpaid",
    status: "Pending",
    stockReserved: true,
    paymentExpiresAt: { $lte: new Date() },
  }).select("_id paymentMethod total");

  for (const order of expiredOrders) {
    try {
      // Chủ động đối soát với ZaloPay trước khi hủy:
      // Phòng trường hợp khách đã thanh toán nhưng Webhook IPN bị rớt mạng hoặc delay
      if (order.paymentMethod === "ZaloPay") {
        const attempt = await PaymentAttempt.findOne({
          orderId: order._id,
          provider: "ZaloPay",
        }).sort({ createdAt: -1 });

        if (attempt && attempt.txnRef) {
          try {
            const queryRes = await ZaloPayService.checkOrderStatus(
              attempt.txnRef
            );
            // return_code === 1: ZaloPay xác nhận giao dịch đã thành công
            if (queryRes && queryRes.return_code === 1) {
              logger.info(
                { orderId: order._id, txnRef: attempt.txnRef },
                "Reconciliation: Order was paid on ZaloPay, rescuing and marking as Paid"
              );

              await OrderService.markOrderAsPaid(order._id, {
                provider: "ZaloPay",
                transactionId: String(queryRes.zp_trans_id || attempt.txnRef),
                bankCode: "",
                cardType: "ZaloPay",
                responseCode: "1",
                transactionStatus: "Success",
                payDate: String(queryRes.server_time || Date.now()),
                rawData: queryRes,
              });

              await PaymentAttempt.findByIdAndUpdate(attempt._id, {
                $set: {
                  status: "Paid",
                  transactionNo: String(queryRes.zp_trans_id || ""),
                  paidAt: new Date(),
                  rawData: queryRes,
                },
              });

              // Bỏ qua hủy đơn vì đơn đã thanh toán thành công
              continue;
            }
          } catch (queryErr) {
            logger.warn(
              { err: queryErr.message, orderId: order._id },
              "Failed to query ZaloPay order status during expiry reconciliation"
            );
          }
        }
      }

      await OrderService.updateOrderStatus(
        order._id,
        "Cancelled",
        { skipTransitionCheck: true }
      );

      logger.info(
        { orderId: order._id, paymentMethod: order.paymentMethod },
        "Cancelled expired online payment order"
      );
    } catch (error) {
      logger.error(
        { err: error, orderId: order._id },
        "Failed to cancel expired online payment order"
      );
    }
  }
};

const startPaymentExpiryJob = () => {
  // Mỗi phút kiểm tra một lần.
  cron.schedule("* * * * *", expireOnlinePaymentOrders);

  logger.info("Payment expiry job started");
};

module.exports = {
  startPaymentExpiryJob,
  expireOnlinePaymentOrders,
  expireZaloPayOrders: expireOnlinePaymentOrders,
};
