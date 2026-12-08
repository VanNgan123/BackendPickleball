const cron = require("node-cron");
const Order = require("../models/Order");
const OrderService = require("../services/OrderServices");
const logger = require("../config/logger");

const PaymentAttempt = require("../models/PaymentAttempt");
const ZaloPayService = require("../services/ZaloPayService");

// Giao dich moi tao chua can hoi ngay (khach dang quet ma)
const RECONCILE_MIN_AGE_MS = 20 * 1000;
// Van hoi lai link da qua han them mot chut: giao dich dang xu ly co the hoan tat tre
const RECONCILE_GRACE_MS = 5 * 60 * 1000;
const RECONCILE_BATCH = 20;

/**
 * Ghi nhan mot ket qua "ZaloPay xac nhan da thanh toan" (tu API query co ky MAC).
 * Chi danh dau Paid khi so tien khop voi giao dich VA don hang.
 * Tra ve true neu giao dich da duoc xu ly xong (Paid / da tra sau khi huy).
 */
const applyConfirmedPayment = async (order, attempt, queryRes) => {
  const paidAmount = Number(queryRes.amount);
  if (paidAmount !== attempt.amount || paidAmount !== order.total) {
    logger.error(
      { orderId: order._id, paidAmount, attemptAmount: attempt.amount, orderTotal: order.total },
      "Reconciliation: ZaloPay amount mismatch, not marking as Paid"
    );
    return false;
  }

  const attemptUpdate = {
    status: "Paid",
    transactionNo: String(queryRes.zp_trans_id || ""),
    responseCode: "1",
    paidAt: new Date(),
    rawData: queryRes,
  };

  if (order.status === "Cancelled") {
    // Khach tra tien sau khi don da huy: ghi nhan de hoan tien thu cong, khong mo lai don
    await PaymentAttempt.findOneAndUpdate(
      { _id: attempt._id, status: { $ne: "Paid" } },
      { $set: { ...attemptUpdate, transactionStatus: "PaidAfterCancel" } }
    );
    logger.error(
      { orderId: order._id, txnRef: attempt.txnRef },
      "Reconciliation: payment received for CANCELLED order - manual refund required"
    );
    return true;
  }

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

  await PaymentAttempt.findOneAndUpdate(
    { _id: attempt._id, status: { $ne: "Paid" } },
    { $set: { ...attemptUpdate, transactionStatus: "Success" } }
  );

  logger.info(
    { orderId: order._id, txnRef: attempt.txnRef },
    "Reconciliation: ZaloPay payment confirmed and marked as Paid"
  );
  return true;
};

/**
 * Doi soat cac giao dich ZaloPay dang cho, moi phut.
 *
 * ZaloPay khuyen nghi merchant chu dong hoi trang thai moi phut cho den khi nhan
 * callback hoac het han thanh toan. Khi chay local, callback khong ve duoc localhost
 * nen buoc nay la cach duy nhat ghi nhan thanh toan truoc khi don het han.
 *  - return_code 1 (thanh cong) + so tien khop -> Paid
 *  - return_code 2 (that bai)                   -> Failed
 *  - qua han link va khong con xu ly            -> Expired
 */
const reconcilePendingZaloPayAttempts = async () => {
  const now = Date.now();
  const attempts = await PaymentAttempt.find({
    provider: "ZaloPay",
    status: "Pending",
    createdAt: { $lte: new Date(now - RECONCILE_MIN_AGE_MS) },
    expiresAt: { $gt: new Date(now - RECONCILE_GRACE_MS) },
  })
    .sort({ createdAt: 1 })
    .limit(RECONCILE_BATCH);

  for (const attempt of attempts) {
    try {
      const order = await Order.findById(attempt.orderId).select(
        "_id total paymentStatus status"
      );
      if (!order || order.paymentStatus === "Paid") {
        await PaymentAttempt.updateOne(
          { _id: attempt._id, status: "Pending" },
          { $set: { status: "Expired" } }
        );
        continue;
      }

      const queryRes = await ZaloPayService.checkOrderStatus(attempt.txnRef);
      const returnCode = Number(queryRes?.return_code);

      if (returnCode === 1) {
        await applyConfirmedPayment(order, attempt, queryRes);
        continue;
      }

      if (returnCode === 2) {
        await PaymentAttempt.updateOne(
          { _id: attempt._id, status: "Pending" },
          { $set: { status: "Failed", responseCode: String(queryRes.sub_return_code ?? "2"), rawData: queryRes } }
        );
        continue;
      }

      const stillProcessing = returnCode === 3 && queryRes?.is_processing === true;
      if (attempt.expiresAt.getTime() <= now && !stillProcessing) {
        await PaymentAttempt.updateOne(
          { _id: attempt._id, status: "Pending" },
          { $set: { status: "Expired", rawData: queryRes } }
        );
      }
    } catch (error) {
      logger.warn(
        { err: error.message, attemptId: attempt._id },
        "Failed to reconcile pending ZaloPay attempt"
      );
    }
  }
};

/**
 * Huy don ZaloPay qua han thanh toan, SAU KHI hoi lai ZaloPay moi link cua don
 * (phong truong hop khach da tra nhung callback bi rot / chua kip doi soat).
 */
const expireOnlinePaymentOrders = async () => {
  const expiredOrders = await Order.find({
    paymentMethod: "ZaloPay",
    paymentStatus: "Unpaid",
    status: "Pending",
    stockReserved: true,
    paymentExpiresAt: { $lte: new Date() },
  }).select("_id paymentMethod total status paymentStatus");

  for (const order of expiredOrders) {
    try {
      const attempts = await PaymentAttempt.find({
        orderId: order._id,
        provider: "ZaloPay",
        status: { $in: ["Pending", "Expired"] },
      })
        .sort({ createdAt: -1 })
        .limit(5);

      let paid = false;
      for (const attempt of attempts) {
        try {
          const queryRes = await ZaloPayService.checkOrderStatus(attempt.txnRef);
          if (Number(queryRes?.return_code) === 1) {
            paid = await applyConfirmedPayment(order, attempt, queryRes);
            if (paid) break;
          }
        } catch (queryErr) {
          logger.warn(
            { err: queryErr.message, orderId: order._id },
            "Failed to query ZaloPay order status during expiry reconciliation"
          );
        }
      }
      if (paid) continue;

      await OrderService.updateOrderStatus(order._id, "Cancelled", {
        skipTransitionCheck: true,
      });
      await PaymentAttempt.updateMany(
        { orderId: order._id, status: "Pending" },
        { $set: { status: "Expired" } }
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

const runPaymentJob = async () => {
  try {
    await reconcilePendingZaloPayAttempts();
  } catch (error) {
    logger.error({ err: error }, "Pending ZaloPay reconciliation failed");
  }
  await expireOnlinePaymentOrders();
};

const startPaymentExpiryJob = () => {
  // Mỗi phút kiểm tra một lần (giữ nguyên lịch): đối soát giao dịch đang chờ rồi hủy đơn quá hạn.
  cron.schedule("* * * * *", runPaymentJob);

  logger.info("Payment expiry job started");
};

module.exports = {
  startPaymentExpiryJob,
  expireOnlinePaymentOrders,
  reconcilePendingZaloPayAttempts,
  expireZaloPayOrders: expireOnlinePaymentOrders,
};
