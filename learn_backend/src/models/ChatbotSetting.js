const mongoose = require("mongoose");

const chatbotSettingSchema = new mongoose.Schema(
  {
    enabled: {
      type: Boolean,
      default: true,
    },
    mode: {
      type: String,
      enum: ["ai", "staff", "offline"],
      default: "ai",
    },
    offlineMessage: {
      type: String,
      default:
        "Hiện chatbot đang tạm ngưng. Nhân viên hỗ trợ sẽ phản hồi bạn sớm nhất.",
    },
    staffReplyMessage: {
      type: String,
      default:
        "Live chat với nhân viên chưa khả dụng. Vui lòng mở Trung tâm trợ giúp để chọn kênh liên hệ phù hợp.",
    },
    updatedBy: {
      type: mongoose.Schema.Types.ObjectId,
      ref: "User",
      default: null,
    },
  },
  { timestamps: true }
);

module.exports = mongoose.model("ChatbotSetting", chatbotSettingSchema);
