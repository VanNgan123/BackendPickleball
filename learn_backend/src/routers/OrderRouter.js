const express = require("express");
const router = express.Router();
const orderController = require("../controllers/OrderController");
const { authMiddleware, AdminOnly, Staff } = require("../middleware/authMiddleware");
const { validateBody, validateParams } = require("../middleware/validateMiddleware");
const {
    createOrderSchema,
    createOrderFromCartSchema,
    agentCartQuoteSchema,
    agentCheckoutPreviewSchema,
    agentCheckoutConfirmSchema,
    updateOrderStatusSchema,
} = require("../validators/orderValidator");
const { mongoIdSchema, userIdSchema } = require("../validators/commonValidator");

// User routes
router.post(
    "/agent/quote",
    authMiddleware,
    validateBody(agentCartQuoteSchema),
    orderController.getAgentCartQuote
);

router.post(
    "/agent/preview",
    authMiddleware,
    validateBody(agentCheckoutPreviewSchema),
    orderController.createAgentCheckoutPreview
);

router.post(
    "/agent/confirm",
    authMiddleware,
    validateBody(agentCheckoutConfirmSchema),
    orderController.confirmAgentCheckout
);

router.post(
    "/",
    authMiddleware,
    validateBody(createOrderSchema),
    orderController.createOrder
);

router.post(
    "/from-cart",
    authMiddleware,
    validateBody(createOrderFromCartSchema),
    orderController.createOrderFromCart
);

router.get("/my-orders", authMiddleware, orderController.getMyOrders);

router.put(
    "/my-orders/:id/cancel",
    authMiddleware,
    validateParams(mongoIdSchema),
    orderController.cancelMyOrder
);

router.get(
    "/:id",
    authMiddleware,
    validateParams(mongoIdSchema),
    orderController.getOrderById
);

router.get(
    "/user/:userId",
    authMiddleware,
    Staff,
    validateParams(userIdSchema),
    orderController.getOrdersByUser
);

// Staff routes (Admin, Manager, Support)
router.get("/", authMiddleware, Staff, orderController.getAllOrders);

router.put(
    "/:id",
    authMiddleware,
    Staff,
    validateBody(updateOrderStatusSchema),
    validateParams(mongoIdSchema),
    orderController.updateOrderStatus
);

// Admin Only route
router.delete(
    "/:id",
    authMiddleware,
    AdminOnly,
    validateParams(mongoIdSchema),
    orderController.deleteOrder
);

module.exports = router;
