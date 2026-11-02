const express = require("express");
const router = express.Router();
const ChatbotController = require("../controllers/ChatbotController");
const { authMiddleware, Staff } = require("../middleware/authMiddleware");

router.get("/public-config", ChatbotController.getPublicChatbotConfig);
router.get("/config", authMiddleware, Staff, ChatbotController.getChatbotConfig);
router.put("/config", authMiddleware, Staff, ChatbotController.updateChatbotConfig);

module.exports = router;
