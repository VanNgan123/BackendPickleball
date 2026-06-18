const express = require("express");
const router = express.Router();
const orderController = require("../controllers/OrderController");
const { authMiddleware, Admin } = require("../middleware/authMiddleware");
const { validateBody, validateParams } = require("../middleware/validateMiddleware");
const {
    createOrderSchema,
    createOrderFromCartSchema,
    updateOrderStatusSchema,
} = require("../validators/orderValidator");
const { mongoIdSchema, userIdSchema } = require("../validators/commonValidator");

// User routes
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
    Admin,
    validateParams(userIdSchema),
    orderController.getOrdersByUser
);

// Admin routes
router.get("/", authMiddleware, Admin, orderController.getAllOrders);

router.put(
    "/:id",
    authMiddleware,
    Admin,
    validateBody(updateOrderStatusSchema),
    validateParams(mongoIdSchema),
    orderController.updateOrderStatus
);

router.delete(
    "/:id",
    authMiddleware,
    Admin,
    validateParams(mongoIdSchema),
    orderController.deleteOrder
);

module.exports = router;
