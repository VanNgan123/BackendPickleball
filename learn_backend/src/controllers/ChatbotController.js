const ChatbotSettingService = require("../services/ChatbotSettingService");

const getChatbotConfig = async (req, res) => {
  try {
    const data = await ChatbotSettingService.getConfig();
    res.json({ status: "OK", data });
  } catch (error) {
    res.status(500).json({ status: "ERR", message: error.message });
  }
};

const getPublicChatbotConfig = async (req, res) => {
  try {
    const data = await ChatbotSettingService.getConfig();
    res.json({
      status: "OK",
      data: {
        enabled: data.enabled,
        mode: data.mode,
        offlineMessage: data.offlineMessage,
        staffReplyMessage: data.staffReplyMessage,
      },
    });
  } catch (error) {
    res.status(500).json({ status: "ERR", message: error.message });
  }
};

const updateChatbotConfig = async (req, res) => {
  try {
    const data = await ChatbotSettingService.updateConfig(
      req.body || {},
      req.user?._id || null
    );
    res.json({ status: "OK", message: "Đã cập nhật cấu hình chatbot.", data });
  } catch (error) {
    res.status(400).json({ status: "ERR", message: error.message });
  }
};

module.exports = {
  getChatbotConfig,
  getPublicChatbotConfig,
  updateChatbotConfig,
};
