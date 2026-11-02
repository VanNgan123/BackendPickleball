const request = require("supertest");
const app = require("../src/app");
const RefreshSession = require("../src/models/RefreshSession");
const { createUser } = require("./helpers");

describe("Auth", () => {
  test("login succeeds with valid credentials", async () => {
    const { user, password } = await createUser({
      email: "valid-login@example.com",
    });

    const response = await request(app).post("/api/users/login").send({
      email: user.email,
      password,
    });

    expect(response.status).toBe(200);
    expect(response.body.status).toBe("OK");
    expect(response.body.accessToken).toBeTruthy();
    expect(response.body.user.email).toBe(user.email);
    expect(response.headers["set-cookie"]?.join(";")).toContain("refreshToken=");
  });

  test("login fails with invalid credentials", async () => {
    const { user } = await createUser({
      email: "invalid-login@example.com",
    });

    const response = await request(app).post("/api/users/login").send({
      email: user.email,
      password: "wrong-password",
    });

    expect(response.status).toBe(401);
    expect(response.body.status).toBe("ERR");
    expect(response.body.accessToken).toBeUndefined();
  });

  test("inactive user cannot login", async () => {
    const { user, password } = await createUser({
      email: "inactive@example.com",
      isActive: false,
    });

    const response = await request(app).post("/api/users/login").send({
      email: user.email,
      password,
    });

    expect(response.status).toBe(401);
    expect(response.body.status).toBe("ERR");
  });

  test("refresh rotates refresh token and rejects the old token", async () => {
    const { user, password } = await createUser({
      email: "rotation@example.com",
    });

    const loginResponse = await request(app).post("/api/users/login").send({
      email: user.email,
      password,
    });

    const oldCookie = loginResponse.headers["set-cookie"];

    const refreshResponse = await request(app)
      .post("/api/users/refresh-token")
      .set("Cookie", oldCookie)
      .send();

    expect(refreshResponse.status).toBe(200);
    expect(refreshResponse.body.accessToken).toBeTruthy();
    expect(refreshResponse.headers["set-cookie"]?.join(";")).toContain(
      "refreshToken="
    );

    const reusedOldTokenResponse = await request(app)
      .post("/api/users/refresh-token")
      .set("Cookie", oldCookie)
      .send();

    expect(reusedOldTokenResponse.status).toBe(401);
  });

  test("logout revokes refresh session", async () => {
    const { user, password } = await createUser({
      email: "logout@example.com",
    });

    const loginResponse = await request(app).post("/api/users/login").send({
      email: user.email,
      password,
    });

    const cookie = loginResponse.headers["set-cookie"];

    const logoutResponse = await request(app)
      .post("/api/users/logout")
      .set("Cookie", cookie)
      .send();

    expect(logoutResponse.status).toBe(200);

    const sessions = await RefreshSession.find({ userId: user._id });
    expect(sessions).toHaveLength(1);
    expect(sessions[0].revokedAt).toBeTruthy();

    const refreshResponse = await request(app)
      .post("/api/users/refresh-token")
      .set("Cookie", cookie)
      .send();

    expect(refreshResponse.status).toBe(401);
  });
});
