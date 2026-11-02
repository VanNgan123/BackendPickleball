const request = require("supertest");
const app = require("../src/app");
const { loginAgent } = require("./helpers");

describe("Chatbot configuration", () => {
  test("admin can read and update chatbot mode", async () => {
    const { agent } = await loginAgent(request, app, { role: "admin" });

    const readResponse = await agent.get("/api/chatbot/config");
    expect(readResponse.status).toBe(200);
    expect(readResponse.body.status).toBe("OK");
    expect(readResponse.body.data.mode).toBe("ai");

    const updateResponse = await agent.put("/api/chatbot/config").send({
      enabled: false,
      mode: "offline",
      offlineMessage: "Chúng tôi đang offline, nhân viên sẽ hỗ trợ bạn sớm.",
    });

    expect(updateResponse.status).toBe(200);
    expect(updateResponse.body.status).toBe("OK");
    expect(updateResponse.body.data.enabled).toBe(false);
    expect(updateResponse.body.data.mode).toBe("offline");
  });
});
