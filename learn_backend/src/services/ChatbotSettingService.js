const ChatbotSetting = require("../models/ChatbotSetting");

const DEFAULT_SETTINGS = {
  enabled: true,
  mode: "ai",
  offlineMessage:
    "Hiện chatbot đang tạm ngưng. Nhân viên hỗ trợ sẽ phản hồi bạn sớm nhất.",
  staffReplyMessage:
    "Live chat với nhân viên chưa khả dụng. Vui lòng mở Trung tâm trợ giúp để chọn kênh liên hệ phù hợp.",
};

const getConfig = async () => {
  const setting = await ChatbotSetting.findOne().lean();

  if (!setting) {
    const created = await ChatbotSetting.create(DEFAULT_SETTINGS);
    return { ...DEFAULT_SETTINGS, ...created.toObject() };
  }

  return { ...DEFAULT_SETTINGS, ...setting };
};

const updateConfig = async (payload = {}, userId = null) => {
  const current = await ChatbotSetting.findOne();

  const nextPayload = {
    ...DEFAULT_SETTINGS,
    ...(current ? current.toObject() : {}),
    ...payload,
  };

  if (nextPayload.mode && !["ai", "staff", "offline"].includes(nextPayload.mode)) {
    throw new Error("Mode chatbot không hợp lệ.");
  }

  if (typeof nextPayload.enabled !== "boolean") {
    nextPayload.enabled = DEFAULT_SETTINGS.enabled;
  }

  if (typeof nextPayload.offlineMessage !== "string") {
    nextPayload.offlineMessage = DEFAULT_SETTINGS.offlineMessage;
  }

  if (typeof nextPayload.staffReplyMessage !== "string") {
    nextPayload.staffReplyMessage = DEFAULT_SETTINGS.staffReplyMessage;
  }

  const setting = current
    ? await ChatbotSetting.findByIdAndUpdate(
        current._id,
        {
          ...nextPayload,
          updatedBy: userId,
        },
        { new: true, runValidators: true }
      )
    : await ChatbotSetting.create({
        ...nextPayload,
        updatedBy: userId,
      });

  return { ...DEFAULT_SETTINGS, ...setting.toObject() };
};

module.exports = {
  DEFAULT_SETTINGS,
  getConfig,
  updateConfig,
};
