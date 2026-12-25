import axios from "axios";
import { setAuthTokenProvider } from "./api";

jest.mock("./clerk", () => ({ isClerkConfigured: true }));
jest.mock("axios", () => {
  const client = jest.fn();
  client.interceptors = {
    request: { use: jest.fn() },
    response: { use: jest.fn() },
  };
  return { create: jest.fn(() => client), CanceledError: Error };
});

const client = axios.create.mock.results[0].value;
const attachToken = client.interceptors.request.use.mock.calls[0][0];
const rejectResponse = client.interceptors.response.use.mock.calls[0][1];
const unauthorized = (config) => Object.assign(new Error("Unauthorized"), {
  config,
  response: { status: 401 },
});

test("retries a 401 once with the fresh token and preserves the deep link on terminal 401", async () => {
  window.history.replaceState(null, "", "/history?profile=demo#generation-example");
  const signOut = jest.fn(async ({ redirectUrl }) => window.history.replaceState(null, "", redirectUrl));
  window.Clerk = { signOut };
  const getToken = jest.fn(async (options) => options?.skipCache ? "fresh" : "expired");
  setAuthTokenProvider(getToken, "demo-owner");
  const config = await attachToken({ headers: {} });
  const attempts = [];
  client.mockImplementation(async (retryConfig) => {
    attempts.push((await attachToken(retryConfig)).headers.Authorization);
    return rejectResponse(unauthorized(retryConfig));
  });
  try {
    await expect(rejectResponse(unauthorized(config))).rejects.toThrow("Unauthorized");
    expect(attempts).toEqual(["Bearer fresh"]);
    expect(getToken.mock.calls).toEqual([[undefined], [{ skipCache: true }]]);
    expect(signOut).toHaveBeenCalledTimes(1);
    expect(new URLSearchParams(window.location.search).get("redirect")).toBe("/history?profile=demo#generation-example");
  } finally {
    delete window.Clerk;
    setAuthTokenProvider(null);
    window.history.replaceState(null, "", "/");
  }
});
